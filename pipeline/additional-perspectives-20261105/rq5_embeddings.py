#!/usr/bin/env python3
"""Remote-only pinned question grouping and RQ5 calibration embeddings.

Question grouping uses question text only, never participant answers or agent
test responses. Calibration mode refuses incomplete or non-calibration banks.
No output text is printed. Embeddings and membership maps remain remote.
"""
from study_prompts import prompt as _prompt
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import time

MODEL_ID='sentence-transformers/all-mpnet-base-v2'
MAX_TOKENS=384
THRESHOLDS=(0.65,0.55,0.75)


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def object_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def read(path):return json.loads(path.read_text())


def write(path,value):
    with path.open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def validate_pin(pin):
    if pin.get('model_id')!=MODEL_ID or len(pin.get('revision',''))!=40:
        raise ValueError('A pinned all-mpnet-base-v2 Hub commit is required')
    if pin.get('max_wordpieces')!=MAX_TOKENS:
        raise ValueError('The predeclared 384-wordpiece limit changed')
    if pin.get('pooling')!='attention-mask mean pooling followed by L2 normalization':
        raise ValueError('Pooling rule changed')
    if pin.get('question_group_cosine_thresholds')!=list(THRESHOLDS):
        raise ValueError('Predeclared primary/sensitivity thresholds changed')


def components(ids,similarity,threshold,calibration):
    """Undirected cosine graph components; paths need not be all-pair similar."""
    if len(ids)!=len(set(ids)) or len(similarity)!=len(ids):
        raise ValueError('Question identity/embedding shape mismatch')
    parent=list(range(len(ids)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    edge_count=0
    for i in range(len(ids)):
        if len(similarity[i])!=len(ids):raise ValueError('Similarity must be square')
        for j in range(i):
            if similarity[i][j]>=threshold:
                a,b=find(i),find(j);parent[max(a,b)]=min(a,b);edge_count+=1
    grouped=defaultdict(list)
    for i,sid in enumerate(ids):grouped[find(i)].append(sid)
    groups=[]
    for members in sorted((sorted(v) for v in grouped.values()),key=lambda v:v[0]):
        cal=sorted(set(members)&set(calibration));test=sorted(set(members)-set(calibration))
        groups.append({'group_id':object_hash(members),'members':members,
                       'calibration_members':cal,'test_members':test,
                       'overlaps_calibration':bool(cal)})
    excluded=sorted(sid for g in groups if g['overlaps_calibration'] for sid in g['test_members'])
    return {'cosine_threshold':threshold,'edge_count':edge_count,'groups':groups,
            'test_issues_excluded_for_calibration_overlap':excluded,
            'test_issues_retained_after_overlap_exclusion':sorted(set(ids)-set(calibration)-set(excluded)),
            'interpretation':'Algorithmic similarity connected components, not human-validated topics or all-pair similarity clusters. No strict domain-unseen claim.'}


def calibration_identities(plan,db_paths):
    """Check complete request keys before loading any response payload."""
    if plan.get('split')!='calibration':raise ValueError('Only calibration responses may be embedded')
    specs={s['spec_id']:s for s in plan['specifications']}
    if len(specs)!=32 or len(plan['calibration_issues'])!=5 or len(plan['requests'])!=480:
        raise ValueError('Frozen 32-specification/5-issue/3-seed bank required')
    expected={object_hash(r):r for r in plan['requests']}
    if len(expected)!=480:raise ValueError('Duplicate planned calibration request')
    seen=set()
    for path in db_paths:
        conn=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True)
        keys={r[0] for r in conn.execute('SELECT request_key FROM events')};conn.close()
        if seen&keys:raise ValueError('Duplicate physical request across calibration databases')
        seen.update(keys)
    if seen!=set(expected):raise ValueError('All 480 calibration responses must complete before embedding; missing/extra requests found')
    return expected


def model_and_tokenizer(pin,encoder_path):
    """Download only pinned weights/config/tokenizer on the remote CPU node."""
    from huggingface_hub import snapshot_download
    import torch
    from transformers import AutoTokenizer,AutoModel
    started=time.monotonic()
    snapshot_download(repo_id=pin['model_id'],revision=pin['revision'],local_dir=str(encoder_path),
                      allow_patterns=pin['allowed_files'],max_workers=4)
    download_seconds=time.monotonic()-started
    started=time.monotonic()
    torch.set_num_threads(min(4,int(os.environ.get('SLURM_CPUS_PER_TASK','4'))))
    tokenizer=AutoTokenizer.from_pretrained(str(encoder_path),local_files_only=True,trust_remote_code=False)
    model=AutoModel.from_pretrained(str(encoder_path),local_files_only=True,trust_remote_code=False).to('cpu').eval()
    load_seconds=time.monotonic()-started
    files={str(p.relative_to(encoder_path)):digest(p) for p in encoder_path.rglob('*')
           if p.is_file() and '.cache' not in p.parts and p.name in {Path(x).name for x in pin['allowed_files']}}
    return tokenizer,model,{'download_seconds':download_seconds,'load_seconds':load_seconds,
                           'model_files_sha256':files,'torch_version':torch.__version__,
                           'device':'cpu','threads':torch.get_num_threads()}


def encode(texts,tokenizer,model):
    import numpy as np
    import torch
    vectors=[];raw_lengths=[];used_lengths=[];started=time.monotonic()
    with torch.inference_mode():
        for start in range(0,len(texts),8):
            batch=texts[start:start+8]
            raw=tokenizer(batch,padding=False,truncation=False,add_special_tokens=True)
            raw_lengths.extend(len(x) for x in raw['input_ids'])
            tokens=tokenizer(batch,padding=True,truncation=True,max_length=MAX_TOKENS,return_tensors='pt')
            used_lengths.extend(tokens['attention_mask'].sum(dim=1).tolist())
            hidden=model(**tokens)[0]
            mask=tokens['attention_mask'].unsqueeze(-1).expand(hidden.size()).float()
            pooled=(hidden*mask).sum(dim=1)/mask.sum(dim=1).clamp(min=1e-9)
            pooled=torch.nn.functional.normalize(pooled,p=2,dim=1)
            vectors.append(pooled.cpu().numpy())
    result=np.concatenate(vectors,axis=0).astype(np.float32)
    if not np.isfinite(result).all() or not np.allclose(np.linalg.norm(result,axis=1),1,atol=1e-5):
        raise ValueError('Nonfinite or non-normalized sentence embedding')
    return result,{'texts':len(texts),'embedding_dimension':int(result.shape[1]),
                   'max_wordpieces':MAX_TOKENS,'max_untruncated_wordpieces':max(raw_lengths,default=0),
                   'truncated_texts':sum(n>MAX_TOKENS for n in raw_lengths),
                   'untruncated_wordpieces':sum(raw_lengths),'encoded_wordpieces':sum(used_lengths),
                   'empty_texts':sum(not t.strip() for t in texts),'encoding_seconds':time.monotonic()-started,
                   'truncation_policy':'Right-truncate at 384 wordpieces including tokenizer special tokens; counts reported explicitly.'}


def run_questions(args,pin):
    import numpy as np
    split=read(args.split);rows=[json.loads(x) for x in args.questions.read_text().splitlines()]
    if any(set(r)!={'issue_sha256','question'} for r in rows):raise ValueError('Question-only inputs required')
    ids=sorted(r['issue_sha256'] for r in rows);byid={r['issue_sha256']:r['question'] for r in rows}
    if len(ids)!=60 or len(byid)!=60:raise ValueError('All sixty unique questions required')
    if any(hashlib.sha256(text.encode()).hexdigest()!=sid for sid,text in byid.items()):raise ValueError('Question identity hash mismatch')
    if set(ids)!=set(split['calibration_issues'])|set(split['test_issues']):raise ValueError('Question/split mismatch')
    if len(split['calibration_issues'])!=5 or len(split['test_issues'])!=55 or set(split['calibration_issues'])&set(split['test_issues']):
        raise ValueError('Expected disjoint 5/55 split')
    if split.get('question_catalogue_sha256')!=digest(args.questions):raise ValueError('Frozen catalogue hash changed')
    tokenizer,model,resources=model_and_tokenizer(pin,args.encoder_path)
    vectors,counts=encode([byid[sid] for sid in ids],tokenizer,model)
    args.output.mkdir(parents=True,exist_ok=False)
    matrix=np.clip(vectors@vectors.T,-1.,1.)
    np.savez_compressed(args.output/'question-embeddings.npz',issue_ids=np.array(ids),vectors=vectors)
    summaries=[];maps={}
    for threshold in THRESHOLDS:
        record=components(ids,matrix,threshold,split['calibration_issues'])
        filename=f'question-groups-cosine-{threshold:.2f}.json'
        record.update({'encoder_pin_sha256':digest(args.pin),'question_catalogue_sha256':digest(args.questions),
                       'split_sha256':digest(args.split),'role':'primary' if threshold==.65 else 'prespecified_sensitivity'})
        write(args.output/filename,record);maps[filename]=digest(args.output/filename)
        summaries.append({'cosine_threshold':threshold,'groups':len(record['groups']),
                          'edges':record['edge_count'],
                          'test_issues_overlapping_calibration':len(record['test_issues_excluded_for_calibration_overlap']),
                          'test_issues_retained':len(record['test_issues_retained_after_overlap_exclusion'])})
    summary={'mode':'question_grouping','frozen_utc':datetime.now(timezone.utc).isoformat(),
             'model_id':pin['model_id'],'revision':pin['revision'],'encoder_pin_sha256':digest(args.pin),
             'question_catalogue_sha256':digest(args.questions),'split_sha256':digest(args.split),
             'question_embeddings_sha256':digest(args.output/'question-embeddings.npz'),
             'group_maps_sha256':maps,'group_counts':summaries,'encoding':counts,'resources':resources,
             'code_sha256':digest(Path(__file__)),'participant_answers_read':False,'test_agent_outcomes_read':False,
             'human_validated_topics':False,'strict_domain_unseen_claim':False,'paid_inference_API_calls':0}
    write(args.output/'grouping-summary.json',summary)
    return {k:v for k,v in summary.items() if k not in ['resources']}


def run_calibration(args,pin):
    import numpy as np
    plan=read(args.plan);expected=calibration_identities(plan,args.databases)
    split=read(args.split)
    issues=split['calibration_issues']
    if set(issues)!=set(plan['calibration_issues']):raise ValueError('Calibration issue order/source mismatch')
    events={}
    for path in args.databases:
        conn=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True)
        recipe=json.loads(conn.execute('SELECT value FROM meta WHERE key="recipe"').fetchone()[0])
        if recipe['plan_sha256']!=digest(args.plan):raise ValueError('Response bank plan mismatch')
        for key,payload in conn.execute('SELECT request_key,payload FROM events'):
            e=json.loads(payload);identity={k:e[k] for k in ['issue','seed','spec_id','draw']}
            if identity!=expected[key] or e['issue'] not in issues or e['draw']!=0:raise ValueError('Non-calibration/invalid response encountered')
            events[key]=e
        conn.close()
    ordered=sorted(events);texts=[events[key]['text'] for key in ordered]
    tokenizer,model,resources=model_and_tokenizer(pin,args.encoder_path)
    vectors,counts=encode(texts,tokenizer,model)
    bycell={}
    for key,vector in zip(ordered,vectors):
        e=events[key];bycell[e['issue'],e['spec_id'],e['seed']]=vector
    specs=sorted(s['spec_id'] for s in plan['specifications']);seeds=[27,28,29];outputs={}
    for sid in specs:
        blocks=[]
        for issue in issues:
            pooled=np.mean([bycell[issue,sid,seed] for seed in seeds],axis=0)
            norm=np.linalg.norm(pooled)
            if norm<=1e-10:raise ValueError('Cannot normalize mean calibration embedding')
            blocks.append(pooled/norm)
        outputs[sid]=np.concatenate(blocks).tolist()
    args.output.mkdir(parents=True,exist_ok=False)
    record={'model_id':pin['model_id'],'revision':pin['revision'],'encoder_pin_sha256':digest(args.pin),
            'calibration_issue_order':issues,'specification_ids':specs,'generation_seeds':seeds,
            'vectors':outputs,'response_plan_sha256':digest(args.plan),
            'aggregation':'Normalize each sentence vector; mean the three seed vectors per issue/spec and normalize that mean; concatenate five issue blocks in frozen split order.',
            'test_agent_outcomes_read':False,'empty_response_policy':'Empty responses are encoded as the tokenizer empty sequence and included in the three-seed mean; counts remain explicit.'}
    write(args.output/'calibration-spec-vectors.json',record)
    summary={'mode':'calibration_responses','specifications':len(outputs),'responses':len(events),
             'specification_vector_dimension':len(next(iter(outputs.values()))),
             'vectors_sha256':digest(args.output/'calibration-spec-vectors.json'),
             'input_databases_sha256':{str(p):digest(p) for p in args.databases},
             'encoding':counts,'resources':resources,'code_sha256':digest(Path(__file__)),
             'test_agent_outcomes_read':False,'participant_answers_read':False,'paid_inference_API_calls':0}
    write(args.output/'calibration-embedding-summary.json',summary)
    return {k:v for k,v in summary.items() if k!='resources'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['questions','calibration'])
    for f in ['pin','split','encoder-path','output']:p.add_argument('--'+f,type=Path,required=True)
    p.add_argument('--questions',type=Path);p.add_argument('--plan',type=Path)
    p.add_argument('--databases',type=Path,nargs='+')
    a=p.parse_args()
    if platform.system()=='Darwin' or not os.environ.get('SLURM_JOB_ID'):
        p.error('Raw-text embedding runs only in remote Slurm allocations')
    pin=read(a.pin);validate_pin(pin)
    if a.mode=='questions' and not a.questions:p.error('Question catalogue required')
    if a.mode=='calibration' and (not a.plan or not a.databases):p.error('Complete calibration plan/databases required')
    print(json.dumps(run_questions(a,pin) if a.mode=='questions' else run_calibration(a,pin)),flush=True)

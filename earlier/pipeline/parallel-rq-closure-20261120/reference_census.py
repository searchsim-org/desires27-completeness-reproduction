"""Reference-only quality census; no source answers, models, keys or paid calls."""
from study_prompts import prompt as _prompt
import argparse,base64,collections,fcntl,hashlib,json,math,os,pathlib,random,re,sys,time
sys.path.insert(0,'__COMPLETENESS_ARCHIVE__/interview-design-20261118/parallel-rq-code-v1')
import confirm_diagnostic as d
BASE=d.BASE;ROOT=BASE/'parallel-rq-closure-v1/reference-map-census-v1';PUBLIC=ROOT/'public';PRIVATE=ROOT/'private'
PLAN=BASE/'graded-matching-v1/plan.remote.json';MAPS=BASE/'graded-matching-v1/literal-completion-v1/positive-class-audit-v1/maps.remote.json'
SEED=202611201810
SCHEMA={'references':[{'id':'opaque reference ID','requirements':[{'k':0,'status':'SUPPORTED|EXTRA|UNCLEAR','reference':{'s':0,'e':0,'q':'exact reference words'}}],'omissions':[],'binding':'FAITHFUL|PROBLEM|UNCLEAR','note':''}]}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
def new(p,v):
    with p.open('x') as f:json.dump(v,f,indent=2)
def canonical(r):
    return {'question':r['question'],'reference':r['reference'],'requirements':{str(k):v for k,v in r['requirements'].items()}}
def rid(r):return digest(['reference-census-v1',canonical(r)])[:24]
def semantic(row):
    return {'requirements':[(r.get('k'),r.get('status')) for r in row.get('requirements',[]) if isinstance(r,dict)],'omissions':[(r.get('reason'),r.get('note')) for r in row.get('omissions',[]) if isinstance(r,dict)],'binding':row.get('binding'),'note':row.get('note')}
def partition(ids,max_size=28):
    order=sorted(ids);random.Random(SEED).shuffle(order);n=math.ceil(len(order)/max_size);result=[];offset=0
    if not n:return result
    width,extra=divmod(len(order),n)
    for i in range(n):
        size=width+(i<extra);result.append({'shard_id':digest(['reference-census-shard',SEED,i])[:24],'ids':order[offset:offset+size]});offset+=size
    return result

def match_previous(frame,previous):
    by_content={digest(canonical(r)):key for key,r in frame.items()};assert len(by_content)==len(frame),'Duplicate natural frame inputs need explicit handling'
    reuse={};outside=[]
    for old in previous:
        signature=digest(canonical(old['reference']));key=by_content.get(signature)
        if key is None:outside.append(old);continue
        assert key not in reuse,'Never choose between repeated previous assessments'
        assert canonical(frame[key])==canonical(old['reference'])
        d.validate_reference(old['reference'],old['response']['response'])
        reuse[key]=old
    return reuse,outside

def prepare():
    assert os.environ.get('SLURM_JOB_ID') and not ROOT.exists()
    p=json.loads(PLAN.read_text());maps=json.loads(MAPS.read_text());frame={};links={};inputs={str(PLAN):sha(PLAN),str(MAPS):sha(MAPS),str(pathlib.Path(d.__file__)):sha(pathlib.Path(d.__file__))}
    for r in p['references']:
        m=maps[r['id']];assert m['valid'] and not m['unresolved']
        ref={'question':r['question'],'reference':r['reference'],'requirements':{str(i):v['t'] for i,v in enumerate(m['map']['required'])}}
        key=rid(ref);assert key not in frame;frame[key]=dict(ref,id=key);links[key]={'map_id':r['id'],'issue':r['issue']}
    assert len(frame)==279
    previous=[]
    for fp in sorted((d.PUBLIC/'reference-packets').glob('*.json')):
        packet=json.loads(fp.read_text());inputs[str(fp)]=sha(fp)
        for ref in packet['references']:
            response=d.PRIVATE/'reference-responses'/(ref['id']+'.json');assert response.exists();v=json.loads(response.read_text());inputs[str(response)]=sha(response)
            assert v['source_answers_seen'] is False
            previous.append({'reference':ref,'response':v,'response_path':str(response),'response_sha256':sha(response),'packet_path':str(fp),'packet_sha256':sha(fp)})
    assert len(previous)==97
    reused,outside=match_previous(frame,previous);remaining={key:ref for key,ref in frame.items() if key not in reused}
    PUBLIC.mkdir(parents=True);PRIVATE.mkdir();(PRIVATE/'responses').mkdir();(PRIVATE/'proposals').mkdir();(PRIVATE/'attempts').mkdir()
    packets=[]
    for s in partition(remaining):
        fp=PUBLIC/(s['shard_id']+'.json');new(fp,{'shard_id':s['shard_id'],'instructions':d.REFERENCE_INSTRUCTIONS,'response_format':SCHEMA,'reason_codes':['MAP_MISSING','MAP_BINDING'],'references':[remaining[k] for k in s['ids']]});packets.append({'shard_id':s['shard_id'],'references':len(s['ids']),'sha256':sha(fp)})
    reuse_meta={key:{k:old[k] for k in ['response_path','response_sha256','packet_path','packet_sha256']}|{'old_reference_id':old['reference']['id']} for key,old in reused.items()}
    new(PRIVATE/'frame.remote.json',frame);new(PRIVATE/'frame-links.remote.json',links);new(PRIVATE/'reuse.remote.json',reuse_meta);new(PRIVATE/'registry.json',{})
    manifest={'scope':'same279 natural reference maps; reference-only data-quality audit','natural_maps':279,'prior_reference_assessments':97,'reused_natural_assessments':len(reused),'prior_inputs_outside_natural_frame':len(outside),'new_assessments_required':len(remaining),'shards':packets,'max_packet_size':28,'schema':SCHEMA,'reason_codes':['MAP_MISSING','MAP_BINDING'],'no_source_answers_or_conditions':True,'original_maps_unchanged':True,'primary_and_sensitivity_contracts_unchanged':True,'no_paid_provider_API_calls':True,'model_level_assessment_not_human_truth':True}
    new(PUBLIC/'manifest.json',manifest)
    freeze={'public_manifest_sha256':sha(PUBLIC/'manifest.json'),'frame_sha256':sha(PRIVATE/'frame.remote.json'),'frame_links_sha256':sha(PRIVATE/'frame-links.remote.json'),'reuse_sha256':sha(PRIVATE/'reuse.remote.json'),'helper_sha256':sha(pathlib.Path(__file__)),'input_sha256':inputs,'reference_criterion_sha256':hashlib.sha256(d.REFERENCE_INSTRUCTIONS.encode()).hexdigest(),'validator_source_sha256':sha(pathlib.Path(d.__file__)),'selection_seed':SEED,'execution_permitted':False,'raw_processing_remote':True,'no_source_answers_read':True,'no_map_repair':True,'no_primary_exclusions_or_analysis_changes':True,'no_reserved_access':True,'no_manuscript_or_overleaf_changes':True}
    new(PRIVATE/'freeze.json',freeze)
    print(json.dumps({'prepared':True,'freeze_sha256':sha(PRIVATE/'freeze.json'),'manifest_sha256':sha(PUBLIC/'manifest.json'),'natural_maps':279,'previous':97,'reused_natural':len(reused),'outside_natural':len(outside),'new':len(remaining),'shards':packets,'execution_permitted':False}))

def check(execution=False):
    f=json.loads((PRIVATE/'freeze.json').read_text());assert sha(PUBLIC/'manifest.json')==f['public_manifest_sha256'];assert sha(pathlib.Path(__file__))==f['helper_sha256']
    for name,key in [('frame.remote.json','frame_sha256'),('frame-links.remote.json','frame_links_sha256'),('reuse.remote.json','reuse_sha256')]:assert sha(PRIVATE/name)==f[key]
    for path,value in f['input_sha256'].items():assert sha(pathlib.Path(path))==value,'Frozen prior input changed'
    if execution:
        release=json.loads((PRIVATE/'execution-release.json').read_text());assert release=={'reviewed_by':'/root','freeze_sha256':sha(PRIVATE/'freeze.json'),'execute_reference_only':True,'no_map_repair':True,'no_analysis_change':True,'no_paid_API':True}
    return f

def packet(sid):
    m=json.loads((PUBLIC/'manifest.json').read_text());entry=next(s for s in m['shards'] if s['shard_id']==sid);fp=PUBLIC/(sid+'.json');assert sha(fp)==entry['sha256'];return json.loads(fp.read_text())
def register(sid,reviewer,task,label):
    packet(sid);assert re.fullmatch(r'[A-Za-z0-9_-]{1,60}',reviewer)
    with (PRIVATE/'registry.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);p=PRIVATE/'registry.json';v=json.loads(p.read_text());assert reviewer not in v and not any(r['shard']==sid for r in v.values())
        v[reviewer]={'shard':sid,'agent_task':task,'model_label':label,'exact_model_version_exposed':False,'phase':'reference-only','time':time.time()};tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v,indent=2));tmp.replace(p)
    print(json.dumps({'registered':True,'shard':sid,'reviewer':reviewer}))
def read(sid,page,size):
    assert 1<=size<=3 and page>=0;p=packet(sid);refs=p['references'][page*size:(page+1)*size];assert refs
    pending=[dict(r,reference_word_ids=[[i,m.group()] for i,m in enumerate(d.words(r['reference']))]) for r in refs if not (PRIVATE/'responses'/(r['id']+'.json')).exists()]
    out={'shard':sid,'page':page,'page_size':size,'pages':math.ceil(len(p['references'])/size),'references':pending,'never_rereview_committed':True}
    if page==0:out.update(instructions=p['instructions'],response_format=p['response_format'],reason_codes=p['reason_codes'])
    print(json.dumps(out,ensure_ascii=False))
def submit(sid,reviewer,page,size,encoded):
    assert 1<=size<=3 and page>=0;p=packet(sid);refs={r['id']:r for r in p['references'][page*size:(page+1)*size]};assert refs
    registry=json.loads((PRIVATE/'registry.json').read_text());assert registry[reviewer]['shard']==sid
    attempt=str(time.time_ns())+'-'+digest(encoded)[:12];new(PRIVATE/'attempts'/(attempt+'.json'),{'shard':sid,'reviewer':reviewer,'page':page,'page_size':size,'response_b64':encoded,'time':time.time()})
    try:
        payload=json.loads(base64.b64decode(encoded,validate=True));rows=payload['references'];assert isinstance(rows,list) and rows and len({r['id'] for r in rows})==len(rows) and all(r['id'] in refs for r in rows)
    except (ValueError,KeyError,TypeError,AssertionError):print(json.dumps({'stored':0,'error':'Use {references:[records]} for distinct current-page IDs; raw attempt retained'}));return
    errors=[];stored=0
    for row in rows:
        key=row['id'];target=PRIVATE/'responses'/(key+'.json');proposal=PRIVATE/'proposals'/(key+'.json');signature=semantic(row)
        if not proposal.exists():new(proposal,{'first_response':row,'semantic_signature':signature,'time':time.time()})
        if json.loads(proposal.read_text())['semantic_signature']!=json.loads(json.dumps(signature)):
            errors.append({'id':key,'error':'First semantics retained; only quote/index transcription repairs permitted'});continue
        try:d.validate_reference(refs[key],row)
        except (ValueError,KeyError,TypeError,AssertionError):errors.append({'id':key,'error':'Reference schema or exact span invalid; preserve semantic decisions while repairing indices/quotes'});continue
        if target.exists():
            if json.loads(target.read_text())['response']!=row:errors.append({'id':key,'error':'Accepted first assessment immutable'})
            continue
        new(target,{'reference_id':key,'response':row,'reviewer':reviewer,'provenance':registry[reviewer],'source_answers_seen':False,'time':time.time(),'packet_sha256':sha(PUBLIC/(sid+'.json'))});stored+=1
    done=sum((PRIVATE/'responses'/(r['id']+'.json')).exists() for r in p['references'])
    print(json.dumps({'stored':stored,'errors':errors,'page_pending':[key for key in refs if not (PRIVATE/'responses'/(key+'.json')).exists()],'shard_committed':done,'shard_total':len(p['references']),'shard_complete':done==len(p['references'])}))
def status():
    m=json.loads((PUBLIC/'manifest.json').read_text());done=len(list((PRIVATE/'responses').glob('*.json')));pending=[]
    for s in m['shards']:
        p=packet(s['shard_id']);n=sum((PRIVATE/'responses'/(r['id']+'.json')).exists() for r in p['references'])
        if n<len(p['references']):pending.append({'shard_id':s['shard_id'],'remaining':len(p['references'])-n})
    print(json.dumps({'natural_maps':279,'reused':m['reused_natural_assessments'],'new_committed':done,'new_required':m['new_assessments_required'],'pending_shards':pending,'complete':done==m['new_assessments_required']}))
def aggregate():
    frame=json.loads((PRIVATE/'frame.remote.json').read_text());reuse=json.loads((PRIVATE/'reuse.remote.json').read_text());rows={};origins=collections.Counter()
    for key in frame:
        if key in reuse:
            p=pathlib.Path(reuse[key]['response_path']);assert sha(p)==reuse[key]['response_sha256'];r=json.loads(p.read_text())['response'];original=dict(frame[key],id=reuse[key]['old_reference_id']);d.validate_reference(original,r);origins['reused']+=1
        else:
            p=PRIVATE/'responses'/(key+'.json');assert p.exists(),'Wait for complete natural-map census';r=json.loads(p.read_text())['response'];d.validate_reference(frame[key],r);origins['new']+=1
        rows[key]=r
    bindings=collections.Counter();requirements=collections.Counter();flags=collections.Counter();combinations=collections.Counter();private_flags={}
    for key,r in rows.items():
        bindings[r['binding']]+=1;requirements.update(x['status'] for x in r['requirements']);ff,_=d.reference_diagnosis(r);flags.update(ff);combinations['+'.join(ff) or 'NO_FLAG']+=1
        if ff:private_flags[key]=ff
    new(PRIVATE/'flag-index.remote.json',private_flags)
    report={'status':'complete reference-only census','natural_maps':len(rows),'assessment_origins':dict(origins),'binding_counts':dict(bindings),'requirement_status_counts':dict(requirements),'reference_flag_counts':dict(flags),'reference_flag_combinations':dict(combinations),'flag_index_sha256':sha(PRIVATE/'flag-index.remote.json'),'freeze_sha256':sha(PRIVATE/'freeze.json'),'no_source_answers_in_packets':True,'same_reference_criterion_and_validator':True,'no_map_repair':True,'no_analysis_or_exclusion_change':True,'no_paid_API_calls':True,'no_human_accuracy_claim':True,'interpretation':_prompt('parallel-rq-closure-20261120', 'reference_census.130.594')}
    new(ROOT/'reference-census-aggregate.json',report);print(json.dumps({'complete':True,'natural_maps':279,'aggregate':str(ROOT/'reference-census-aggregate.json')}))
def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['prepare','manifest','status','register','read','submit-page','aggregate']);p.add_argument('--shard');p.add_argument('--reviewer');p.add_argument('--agent-task',default='parent');p.add_argument('--model-label',default='Hosted Codex default route; exact version not exposed');p.add_argument('--page',type=int,default=0);p.add_argument('--page-size',type=int,default=2);p.add_argument('--response-b64');a=p.parse_args();assert sys.platform!='darwin','Case operations remote only'
    if a.command=='prepare':return prepare()
    check(a.command not in ['manifest','status'])
    if a.command=='manifest':print((PUBLIC/'manifest.json').read_text())
    elif a.command=='status':status()
    elif a.command=='register':register(a.shard,a.reviewer,a.agent_task,a.model_label)
    elif a.command=='read':read(a.shard,a.page,a.page_size)
    elif a.command=='submit-page':submit(a.shard,a.reviewer,a.page,a.page_size,a.response_b64)
    else:aggregate()
if __name__=='__main__':main()

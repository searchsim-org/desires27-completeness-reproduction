#!/usr/bin/env python3
"""Remote protocol engineering, without coverage scoring or human-data personas."""
import argparse,hashlib,importlib.metadata,json,os,platform,socket,time
from reliable_jsonl import JsonlWriter
from pathlib import Path
from society_protocol import CONDITIONS,digest,personas,view_prompt,peers_for,expected_calls,validate_config

def sha_file(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--config',type=Path,required=True);ap.add_argument('--model',type=Path,required=True);ap.add_argument('--model-id',required=True);ap.add_argument('--references',type=Path,required=True);ap.add_argument('--selection',type=Path,required=True);ap.add_argument('--output-dir',type=Path,required=True);ap.add_argument('--expected-host',required=True);a=ap.parse_args()
    if platform.system()=='Darwin' or socket.gethostname()!=a.expected_host:ap.error('Remote GPU execution only')
    c=validate_config(json.loads(a.config.read_text()));selection=json.loads(a.selection.read_text())
    hashes=selection['selected_issue_hashes'][:c.get('development_issue_count',5)];questions={}
    # Read only issue text; reference perspectives never enter a generation prompt.
    for line in a.references.read_text().splitlines():
        row=json.loads(line);q=row['question'];key=hashlib.sha256(q.encode()).hexdigest()
        if key in hashes:questions[key]=q
    if set(questions)!=set(hashes):raise ValueError('Development issue selection mismatch')
    a.output_dir.mkdir(parents=True,exist_ok=False)
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    if not torch.cuda.is_available():raise RuntimeError('GPU allocation required')
    tok=AutoTokenizer.from_pretrained(str(a.model),local_files_only=True,padding_side='left')
    if tok.pad_token_id is None:tok.pad_token=tok.eos_token
    model=AutoModelForCausalLM.from_pretrained(str(a.model),local_files_only=True,dtype=torch.bfloat16,device_map='cuda',attn_implementation='sdpa').eval()
    event_id=0;physical=[];runs=[];started=time.monotonic()
    with JsonlWriter(a.output_dir/'events.jsonl') as out:
        def generate(prompts,meta,phase_seed):
            nonlocal event_id
            results=[]
            torch.manual_seed(phase_seed)
            for start in range(0,len(prompts),c['batch_size']):
                batch=prompts[start:start+c['batch_size']]
                rendered=[tok.apply_chat_template([{'role':'user','content':p}],tokenize=False,add_generation_prompt=True) for p in batch]
                ins=tok(rendered,padding=True,add_special_tokens=False,return_tensors='pt')
                if ins['input_ids'].shape[1]>c['max_input_tokens']:raise ValueError('Input budget exceeded; no silent truncation')
                ins={k:v.to('cuda') for k,v in ins.items()}
                with torch.inference_mode():gen=model.generate(**ins,max_new_tokens=c['max_new_tokens'],do_sample=True,temperature=c['temperature'],top_p=c['top_p'],pad_token_id=tok.pad_token_id)
                new=gen[:,ins['input_ids'].shape[1]:];texts=tok.batch_decode(new,skip_special_tokens=True)
                for j,text in enumerate(texts):
                    ids=new[j].tolist();length=ids.index(tok.eos_token_id)+1 if tok.eos_token_id in ids else len(ids)
                    event={'event_id':event_id,**meta[start+j],'prompt_sha256':hashlib.sha256(batch[j].encode()).hexdigest(),
                           'prompt':batch[j],'text':text,'input_tokens':int(ins['attention_mask'][j].sum()),'output_tokens':length,
                           'at_token_cap':length==c['max_new_tokens'],'empty_output':not text.strip(),'phase_seed':phase_seed,'scored':False}
                    out.write_event(event);physical.append({k:v for k,v in event.items() if k not in ['prompt','text']});results.append(event);event_id+=1
            return results
        for seed in c['seeds']:
            for n in c['population_sizes']:
                profiles=personas(n,seed)
                for key in hashes:
                    q=questions[key];base={'issue_sha256':key,'population':n,'seed':seed}
                    per_condition={name:[] for name in CONDITIONS}
                    k=int(key[:8],16)%1000000;phase=seed*1000000+k+n
                    def run_generation(name,role,round_id,ps):
                        metadata=[{**base,'condition':name,'role':role,'round':round_id,'agent_id':i%n} for i in range(len(ps))]
                        return generate(ps,metadata,phase+round_id*100+{'initial':0,'independent':10,'public':20,'endpoint':30}[role]+{'repeated_sampling':0,'independent_personas':10000,'private_continuation':20000,'deliberation':20000}[name])
                    initial=run_generation('independent_personas','initial',0,[view_prompt(q,p['profile']) for p in profiles])
                    for name in ['independent_personas','private_continuation','deliberation']:per_condition[name].extend(initial)
                    samples=expected_calls(n,c['rounds'])
                    per_condition['repeated_sampling']=run_generation('repeated_sampling','independent',0,[view_prompt(q,None) for _ in range(samples)])
                    per_condition['independent_personas']+=run_generation('independent_personas','independent',0,[view_prompt(q,profiles[i%n]['profile']) for i in range(samples-n)])
                    for name in ['private_continuation','deliberation']:
                        history=[[r['text']] for r in initial]
                        snapshot=[r['text'] for r in initial]
                        for round_id in range(1,c['rounds']+1):
                            # Each agent sees the same frozen prior snapshot, never earlier answers from this round.
                            ps=[view_prompt(q,p['profile'],history[i],peers_for(snapshot,i,c['deliberation_group_size']) if name=='deliberation' else []) for i,p in enumerate(profiles)]
                            public=run_generation(name,'public',round_id,ps);per_condition[name]+=public
                            snapshot=[r['text'] for r in public]
                            for i,r in enumerate(public):history[i].append(r['text'])
                            probes=[view_prompt(q,p['profile'],history[i],peers_for(snapshot,i,c['deliberation_group_size']) if name=='deliberation' else [],True) for i,p in enumerate(profiles)]
                            endpoint=run_generation(name,'endpoint',round_id,probes);per_condition[name]+=endpoint
                            # Endpoint texts are never appended to history or peer snapshots.
                    summary={'issue_sha256':key,'population':n,'seed':seed,'shared_initial_event_ids':[r['event_id'] for r in initial],
                             'synthetic_personas_sha256':digest(profiles),'conditions':{}}
                    for name,events in per_condition.items():
                        if len(events)!=samples:raise ValueError('Condition call allowance mismatch')
                        summary['conditions'][name]={'logical_generation_calls':len(events),'output_token_allowance':samples*c['max_new_tokens'],
                           'actual_output_tokens':sum(r['output_tokens'] for r in events),'actual_input_tokens':sum(r['input_tokens'] for r in events),
                           'empty_outputs':sum(not r['text'].strip() for r in events),'outputs_at_token_cap':sum(r['at_token_cap'] for r in events),
                           'event_ids':[r['event_id'] for r in events]}
                    runs.append(summary);print(f'Completed protocol cell {len(runs)}',flush=True)
    summary={'role':'Engineering smoke test; no perspective coverage or social validity inferred','model_id':a.model_id,'cells':len(runs),
             'unique_physical_generation_calls':len(physical),'input_tokens':sum(r['input_tokens'] for r in physical),
             'output_tokens':sum(r['output_tokens'] for r in physical),'empty_outputs':sum(r['empty_output'] for r in physical),
             'elapsed_generation_seconds':time.monotonic()-started,'coverage_scoring_enabled':False,'human_validation_complete':False,
             'shared_initial_outputs_counted_once_in_physical_cost':True,'runs':runs}
    manifest={'config':c,'config_sha256':sha_file(a.config),'model_id':a.model_id,'model_revision':a.model.name,
              'code_sha256':sha_file(Path(__file__)),'protocol_sha256':sha_file(Path(__file__).with_name('society_protocol.py')),
              'writer_sha256':sha_file(Path(__file__).with_name('reliable_jsonl.py')),
              'selection_sha256':sha_file(a.selection),'reference_file_sha256':sha_file(a.references),'reference_text_used_in_prompts':False,
              'slurm_job_id':os.environ.get('SLURM_JOB_ID'),'gpu':torch.cuda.get_device_name(),
              'versions':{p:importlib.metadata.version(p) for p in ['torch','transformers']}}
    for name,value in [('engineering-summary.json',summary),('manifest.json',manifest)]:
        (a.output_dir/name).write_text(json.dumps(value,indent=2)+'\n')
    print('Engineering smoke complete; raw prompts/transcripts retained remotely; no coverage scoring',flush=True)
if __name__=='__main__':main()

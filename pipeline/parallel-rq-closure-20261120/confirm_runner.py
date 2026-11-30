"""Paired dev replication / gated confirmation. All model execution and raw output remote."""
from study_prompts import prompt as _prompt
import argparse,hashlib,json,os,pathlib,sqlite3,time
from confirm_design import PINS,digest,event_id,identity,seed_for,treatment_inputs,expected_ids
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def prompt_identity(candidate,manifest):
    return manifest['generation_notice']+'\nAssigned name: '+candidate['initial_display_name']+'\nAnalytical role: '+candidate['role']+'\nStandpoint brief: '+candidate['standpoint_brief']


def shard_plan(plan,shard):
    if shard is None:
        assert plan['development_only'];return plan,''
    width=1 if plan['development_only'] else 5
    count=5 if plan['development_only'] else 11
    assert type(shard) is int and 0<=shard<count
    selected=sorted(plan['allowed_issues'])[shard*width:(shard+1)*width];assert selected
    return dict(plan,allowed_issues=selected,cells=[c for c in plan['cells'] if c['issue'] in selected]),'-shard-'+str(shard).zfill(2)


def run(root,stage,family,shard=None):
    assert os.environ.get('SLURM_JOB_ID') and root in [BASE/'development-replications-v1',BASE/'confirmation-v1']
    plan=json.loads((root/'plan.json').read_text())
    if not plan['development_only']:
        assert sha(root/'scientific-release.json')==plan['scientific_release_sha256'] and sha(root/'analysis-contract.json')==plan['analysis_contract_sha256']
    else:assert len(plan['allowed_issues'])==5 and plan['repetitions']==[1,2]
    for name,expected in plan['code_sha256'].items():assert sha(pathlib.Path(__file__).with_name(name))==expected,'Frozen code changed'
    for name,expected in plan['source_material_sha256'].items():assert sha(root/name)==expected,'Frozen source changed'
    manifest=json.loads((root/'persona-manifest.json').read_text());candidates={c['candidate_id']:c for c in manifest['candidates']}
    templates=json.loads((root/'prompt-templates.json').read_text())['templates'];assert templates['private_update']==templates['ordinary_update']
    questions={q['issue_sha256']:q['question'] for q in json.loads((root/'questions-only.json').read_text())};assert set(questions)==set(plan['allowed_issues'])
    plan,suffix=shard_plan(plan,shard);questions={q:questions[q] for q in plan['allowed_issues']}
    ids=expected_ids(plan,manifest)
    if stage=='final':assert family=='qwen'
    def read_events(dependency,fam):
        path=root/'outputs'/(dependency+'-'+fam+suffix+'.sqlite');assert path.exists(),'Missing stage dependency'
        db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);events={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};db.close()
        assert set(events)==ids[dependency,fam],'Incomplete stage; no cross-node live reader allowed'
        return events
    initial=None;updates=None
    if stage!='initial':initial={**read_events('initial','qwen'),**read_events('initial','mistral')}
    if stage=='final':updates={**read_events('update','qwen'),**read_events('update','mistral')}
    path=root/'outputs'/(stage+'-'+family+suffix+'.sqlite');db=sqlite3.connect(path)
    db.executescript('create table if not exists meta(key text primary key,value text not null);create table if not exists events(request_key text primary key,payload text not null);create table if not exists attempts(request_key text primary key,status text,started real,error_type text);')
    model_id,revision,folder=PINS[family];recipe=json.dumps({'plan_sha256':sha(root/'plan.json'),'stage':stage,'family':family,'shard':shard,'allowed_issues':plan['allowed_issues'],'model_id':model_id,'revision':revision},sort_keys=True)
    old=db.execute('select value from meta where key=?',('recipe',)).fetchone()
    if old:assert old[0]==recipe,'Resume recipe changed'
    db.execute('insert or ignore into meta values(?,?)',('recipe',recipe));db.commit();model=tokenizer=None
    def generate(ident,prompt,cap,seed):
        nonlocal model,tokenizer
        key=digest(ident);previous=db.execute('select payload from events where request_key=?',(key,)).fetchone()
        if previous:return json.loads(previous[0])
        assert not db.execute('select 1 from attempts where request_key=?',(key,)).fetchone(),'Unresolved earlier attempt; no automatic resampling'
        import torch
        if model is None:
            from transformers import AutoTokenizer,AutoModelForCausalLM
            assert torch.cuda.is_available();snapshot=pathlib.Path('__COMPLETENESS_MODEL_CACHE__')/folder/'snapshots'/revision;assert snapshot.is_dir()
            start=time.monotonic();tokenizer=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True,padding_side='left')
            if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
            model=AutoModelForCausalLM.from_pretrained(str(snapshot),local_files_only=True,dtype=torch.bfloat16,device_map='cuda',attn_implementation='sdpa').eval()
            db.execute('insert or replace into meta values(?,?)',('model_load',json.dumps({'seconds':time.monotonic()-start,'gpu':torch.cuda.get_device_name(),'torch':torch.__version__})));db.commit()
        rendered=tokenizer.apply_chat_template([{'role':'user','content':prompt}],tokenize=False,add_generation_prompt=True);inputs=tokenizer(rendered,add_special_tokens=False,return_tensors='pt');n=inputs['input_ids'].shape[1]
        assert n<=plan['max_input_tokens'],'No silent input truncation';inputs={k:v.to('cuda') for k,v in inputs.items()};torch.manual_seed(seed)
        db.execute('insert into attempts values(?,?,?,?)',(key,'started',time.time(),None));db.commit();start=time.monotonic()
        try:
            with torch.inference_mode():out=model.generate(**inputs,max_new_tokens=cap,do_sample=True,temperature=plan['temperature'],top_p=plan['top_p'],pad_token_id=tokenizer.pad_token_id)
            tokens=out[0,n:].tolist();text=tokenizer.decode(tokens,skip_special_tokens=True)
            result={'identity':ident,'text':text,'prompt':prompt,'seed':seed,'input_tokens':n,'output_tokens':len(tokens),'cap':cap,'at_cap':len(tokens)==cap,'empty':not text.strip(),'seconds':time.monotonic()-start,
                'references_used':False,'development_only':plan['development_only'],'slurm_job_id':os.environ['SLURM_JOB_ID'],'model_id':model_id,'revision':revision}
            db.execute('insert into events values(?,?)',(key,json.dumps(result)));db.execute('update attempts set status=? where request_key=?',('completed',key));db.commit();return result
        except Exception as error:
            db.execute('update attempts set status=?,error_type=? where request_key=?',('failed',type(error).__name__,key));db.commit();raise
    for repetition in plan['repetitions']:
        if stage=='initial':
            for issue in sorted(questions):
                for cid,c in sorted(candidates.items()):
                    if c['family']!=family:continue
                    prompt=prompt_identity(c,manifest)+'\nQuestion: '+questions[issue]+'\n'+templates['fresh_initial']
                    generate(identity('initial',issue,repetition,cid),prompt,plan['output_caps']['initial'],seed_for('initial',issue,repetition,cid))
        else:
            for cell in plan['cells']:
                issue,selector=cell['issue'],cell['selector'];supplied={cid:initial[event_id('initial',issue,repetition,cid)]['text'] for cid in cell['candidate_ids']}
                if stage=='update':
                    for condition in ['private','ordinary']:
                        for cid in cell['candidate_ids']:
                            if candidates[cid]['family']!=family:continue
                            ident=identity('update',issue,repetition,cid,None if condition=='private' else selector,condition)
                            prompt=prompt_identity(candidates[cid],manifest)+'\nQuestion: '+questions[issue]+'\n'+templates['ordinary_update']+'\nInputs:\n'+json.dumps(treatment_inputs(supplied,cid,condition))
                            generate(ident,prompt,plan['output_caps']['update'],seed_for('update',issue,repetition,cid))
                elif stage=='final':
                    for condition in ['private','ordinary','direct']:
                        contributions=supplied if condition=='direct' else {cid:updates[event_id('update',issue,repetition,cid,None if condition=='private' else selector,condition)]['text'] for cid in cell['candidate_ids']}
                        prompt='Question: '+questions[issue]+'\n'+templates['final_synthesis']+'\nContributions:\n'+json.dumps(contributions)
                        generate(identity('final',issue,repetition,selector=selector,condition=condition),prompt,plan['output_caps']['final'],seed_for('final',issue,repetition,selector=selector))
                else:raise ValueError('Unknown stage')
    rows={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};assert set(rows)==ids[stage,family]
    summary={'stage':stage,'family':family,'physical_calls':len(rows),'input_tokens':sum(r['input_tokens'] for r in rows.values()),'output_tokens':sum(r['output_tokens'] for r in rows.values()),
        'generation_seconds':sum(r['seconds'] for r in rows.values()),'empty':sum(r['empty'] for r in rows.values()),'at_cap':sum(r['at_cap'] for r in rows.values()),
        'paid_API_calls':0,'development_only':plan['development_only'],'reserved_questions_opened':not plan['development_only']}
    (root/('summary-'+stage+'-'+family+suffix+'.json')).write_text(json.dumps(summary,indent=2));db.close();print(json.dumps(summary))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['development','confirmation']);parser.add_argument('stage',choices=['initial','update','final']);parser.add_argument('family',choices=list(PINS));parser.add_argument('--shard',type=int);a=parser.parse_args()
    run(BASE/('development-replications-v1' if a.mode=='development' else 'confirmation-v1'),a.stage,a.family,a.shard)

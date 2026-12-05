"""Only genuinely new explicit-self-ID update/readout generations, remote GPU."""
from study_prompts import prompt as _prompt
import argparse,json,os,pathlib,sqlite3,time
from confirm_explicit_prepare import BASE,ROOT,CODE,load,sha,checked_plan,initial_bank,prompt_identity,ident,event_id,expected
from confirm_design import PINS,digest,seed_for
from identified_inputs import identified_inputs

def run(stage,family,shard):
    assert os.environ.get('SLURM_JOB_ID') and stage in ['update','final'];plan=checked_plan();assert type(shard) is int and 0<=shard<5
    q=sorted(plan['allowed_issues'])[shard];suffix='-shard-'+str(shard).zfill(2);manifest=load(ROOT/'persona-manifest.json');candidates={c['candidate_id']:c for c in manifest['candidates']};templates=load(ROOT/'prompt-templates.json')['templates'];questions={x['issue_sha256']:x['question'] for x in load(ROOT/'questions-only.json')};initial=initial_bank(plan)
    ids=expected(plan,stage,family,q);updates={}
    if stage=='final':
        assert family=='qwen'
        for fam in ['qwen','mistral']:
            path=ROOT/'outputs'/('update-'+fam+suffix+'.sqlite');db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);rows={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};assert set(rows)==expected(plan,'update',fam,q) and not list(db.execute("select 1 from attempts where status!='completed'"));db.close();updates.update(rows)
    path=ROOT/'outputs'/(stage+'-'+family+suffix+'.sqlite');db=sqlite3.connect(path);db.executescript('create table if not exists meta(key text primary key,value text not null);create table if not exists events(request_key text primary key,payload text not null);create table if not exists attempts(request_key text primary key,status text,started real,error_type text);')
    model_id,revision,folder=PINS[family];recipe=json.dumps({'plan_sha256':sha(ROOT/'plan.json'),'stage':stage,'family':family,'shard':shard,'issue':q,'model_id':model_id,'revision':revision},sort_keys=True);old=db.execute("select value from meta where key='recipe'").fetchone()
    if old:assert old[0]==recipe,'Do not resume a different protocol/recipe'
    db.execute('insert or ignore into meta values(?,?)',('recipe',recipe));db.commit();model=tokenizer=None
    def generate(i,prompt,cap,seed):
        nonlocal model,tokenizer
        key=digest(i);row=db.execute('select payload from events where request_key=?',(key,)).fetchone()
        if row:return json.loads(row[0])
        assert not db.execute('select 1 from attempts where request_key=?',(key,)).fetchone(),'Unresolved earlier request: no automatic resampling'
        import torch
        if model is None:
            from transformers import AutoTokenizer,AutoModelForCausalLM
            assert torch.cuda.is_available() and torch.cuda.is_bf16_supported();snapshot=pathlib.Path('__COMPLETENESS_MODEL_CACHE__')/folder/'snapshots'/revision;assert snapshot.is_dir();start=time.monotonic();tokenizer=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True,padding_side='left')
            if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
            model=AutoModelForCausalLM.from_pretrained(str(snapshot),local_files_only=True,dtype=torch.bfloat16,device_map='cuda',attn_implementation='sdpa').eval();db.execute('insert or replace into meta values(?,?)',('model_load',json.dumps({'seconds':time.monotonic()-start,'gpu':torch.cuda.get_device_name(),'torch':torch.__version__})));db.commit()
        rendered=tokenizer.apply_chat_template([{'role':'user','content':prompt}],tokenize=False,add_generation_prompt=True);inputs=tokenizer(rendered,add_special_tokens=False,return_tensors='pt');n=inputs['input_ids'].shape[1];assert n<=8192,'No silent truncation';inputs={k:v.to('cuda') for k,v in inputs.items()};torch.manual_seed(seed)
        db.execute('insert into attempts values(?,?,?,?)',(key,'started',time.time(),None));db.commit();start=time.monotonic()
        try:
            with torch.inference_mode():out=model.generate(**inputs,max_new_tokens=cap,do_sample=True,temperature=.7,top_p=.9,pad_token_id=tokenizer.pad_token_id)
            tokens=out[0,n:].tolist();text=tokenizer.decode(tokens,skip_special_tokens=True);result={'identity':i,'text':text,'prompt':prompt,'seed':seed,'input_tokens':n,'output_tokens':len(tokens),'cap':cap,'at_cap':len(tokens)==cap,'empty':not text.strip(),'seconds':time.monotonic()-start,'references_used':False,'development_only':True,'slurm_job_id':os.environ['SLURM_JOB_ID'],'model_id':model_id,'revision':revision,'new_generation':True,'protocol':'replay-v3-explicit-self-id'}
            db.execute('insert into events values(?,?)',(key,json.dumps(result)));db.execute('update attempts set status=? where request_key=?',('completed',key));db.commit();return result
        except Exception as error:db.execute('update attempts set status=?,error_type=? where request_key=?',('failed',type(error).__name__,key));db.commit();raise
    for rep in [1,2]:
        for cell in [c for c in plan['cells'] if c['issue']==q]:
            selector=cell['selector'];supplied={cid:initial[q,rep,cid]['text'] for cid in cell['candidate_ids']}
            for condition in ['private','ordinary']:
                if stage=='update':
                    for cid in cell['candidate_ids']:
                        if candidates[cid]['family']!=family:continue
                        data=identified_inputs(supplied,cid,condition);assert list(data)==['contributions','facilitator','your_contribution_id'] and data['your_contribution_id']==cid
                        prompt=prompt_identity(candidates[cid],manifest)+'\nQuestion: '+questions[q]+'\n'+templates['ordinary_update']+'\nInputs:\n'+json.dumps(data);generate(ident('update',q,rep,cid,None if condition=='private' else selector,condition),prompt,256,seed_for('update',q,rep,cid))
                else:
                    contributions={cid:updates[event_id('update',q,rep,cid,None if condition=='private' else selector,condition)]['text'] for cid in cell['candidate_ids']};prompt='Question: '+questions[q]+'\n'+templates['final_synthesis']+'\nContributions:\n'+json.dumps(contributions);generate(ident('final',q,rep,selector=selector,condition=condition),prompt,768,seed_for('final',q,rep,selector=selector))
    rows={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};assert set(rows)==ids;summary={'stage':stage,'family':family,'shard':shard,'new_generation_calls':len(rows),'generation_seconds':sum(e['seconds'] for e in rows.values()),'input_tokens':sum(e['input_tokens'] for e in rows.values()),'output_tokens':sum(e['output_tokens'] for e in rows.values()),'borrowed_records_are_not_generations':True,'provider_API_calls':0,'reserved_questions_opened':False};(ROOT/('summary-'+stage+'-'+family+suffix+'.json')).write_text(json.dumps(summary,indent=2));db.close();print(json.dumps(summary))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['update','final']);p.add_argument('family',choices=list(PINS));p.add_argument('--shard',type=int,required=True);a=p.parse_args();run(a.stage,a.family,a.shard)

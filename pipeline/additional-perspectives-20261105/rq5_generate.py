#!/usr/bin/env python3
"""Remote GPU execution of frozen RQ5 independent-answer request plans.

Only a question-only catalogue is accepted. Test execution additionally requires
a frozen population selection and an explicit matching-validity gate. SQLite
commits each response so a resumed job preserves completed draws exactly once.
"""
from study_prompts import prompt as _prompt
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import socket
import sqlite3
import time
from rq5_selection import derive_generation_seed, identity_digest


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_plan(plan):
    specs={x['spec_id']:x for x in plan['specifications']}
    if len(specs)!=len(plan['specifications']):raise ValueError('Duplicate specification')
    keys=set()
    for row in plan['requests']:
        if set(row)!={'issue','seed','spec_id','draw'} or row['spec_id'] not in specs:
            raise ValueError('Request must contain only frozen request identity metadata')
        if not isinstance(row['draw'],int) or row['draw']<0:raise ValueError('Invalid draw')
        key=identity_digest(row)
        if key in keys:raise ValueError('Duplicate physical request')
        keys.add(key)
    if plan['split'] not in ['calibration','test']:raise ValueError('Unknown data split')
    return specs


def run(args):
    if platform.system()=='Darwin' or not os.environ.get('SLURM_JOB_ID'):
        raise ValueError('Generation runs only in a remote Slurm allocation')
    plan=json.loads(args.plan.read_text());specs=check_plan(plan)
    if plan['split']=='test':
        if not args.selection_freeze or not args.measurement_gate:
            raise ValueError('No test generation without selection freeze and validity gate')
        frozen=json.loads(args.selection_freeze.read_text())
        gate=json.loads(args.measurement_gate.read_text())
        if gate.get('cleared_for_untouched') is not True:
            raise ValueError('Untouched-issue gate remains closed')
        if plan.get('selection_sha256')!=sha(args.selection_freeze):
            raise ValueError('Test requests do not bind to the frozen selection')
        if set(r['issue'] for r in plan['requests'])-set(frozen['test_issues']):
            raise ValueError('Unexpected test issue')
        from rq5_plan import make_test
        if identity_digest(plan)!=identity_digest(make_test(frozen,sha(args.selection_freeze))):
            raise ValueError('Test request bank differs from the locked selector populations and cost plan')
    questions={}
    for line in args.questions.read_text().splitlines():
        row=json.loads(line)
        if set(row)!={'issue_sha256','question'}:
            raise ValueError('Generation accepts a question-only catalogue, never reference answers')
        if hashlib.sha256(row['question'].encode()).hexdigest()!=row['issue_sha256']:
            raise ValueError('Question hash mismatch')
        questions[row['issue_sha256']]=row['question']
    if set(r['issue'] for r in plan['requests'])-set(questions):
        raise ValueError('Missing requested question')
    if args.model.name!=args.revision:raise ValueError('Model snapshot revision mismatch')
    recipe={'plan_sha256':sha(args.plan),'model_id':args.model_id,'model_revision':args.revision,
            'seed_helper_sha256':sha(Path(__file__).with_name('rq5_selection.py')),
            'protocol_sha256':sha(args.protocol),'max_new_tokens':128,'temperature':0.7,
            'top_p':0.9,'max_input_tokens':8192,'generator_sha256':sha(Path(__file__)),
            'questions_sha256':sha(args.questions),'family':args.family}
    args.output.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(args.output/'generations.sqlite')
    db.execute('CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS events(request_key TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS attempts(attempt_id INTEGER PRIMARY KEY,request_key TEXT NOT NULL,started_utc REAL NOT NULL,slurm_job_id TEXT NOT NULL,input_tokens INTEGER NOT NULL,status TEXT NOT NULL,elapsed_seconds REAL,error_type TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS model_loads(load_id INTEGER PRIMARY KEY,started_utc REAL NOT NULL,slurm_job_id TEXT NOT NULL,status TEXT NOT NULL,elapsed_seconds REAL,gpu TEXT)')
    old=db.execute('SELECT value FROM meta WHERE key="recipe"').fetchone()
    serialized=json.dumps(recipe,sort_keys=True)
    if old and old[0]!=serialized:raise ValueError('Resume recipe changed; use a new output directory')
    db.execute('INSERT OR IGNORE INTO meta VALUES("recipe",?)',(serialized,));db.commit()
    pending=[r for r in plan['requests'] if specs[r['spec_id']]['family']==args.family
             and not db.execute('SELECT 1 FROM events WHERE request_key=?',(identity_digest(r),)).fetchone()]
    if not pending:return {'new_generations':0,'status':'already_complete'}
    module_spec=importlib.util.spec_from_file_location('rq5_original_protocol',args.protocol)
    protocol=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(protocol)
    load_started=time.monotonic()
    load_id=db.execute('INSERT INTO model_loads(started_utc,slurm_job_id,status) VALUES(?,?,?)',
                       (time.time(),os.environ['SLURM_JOB_ID'],'started')).lastrowid
    db.commit()
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    if not torch.cuda.is_available():raise RuntimeError('GPU allocation required')
    tok=AutoTokenizer.from_pretrained(str(args.model),local_files_only=True,padding_side='left')
    if tok.pad_token_id is None:tok.pad_token=tok.eos_token
    model=AutoModelForCausalLM.from_pretrained(str(args.model),local_files_only=True,
              dtype=torch.bfloat16,device_map='cuda',attn_implementation='sdpa').eval()
    db.execute('UPDATE model_loads SET status=?,elapsed_seconds=?,gpu=? WHERE load_id=?',
               ('completed',time.monotonic()-load_started,torch.cuda.get_device_name(),load_id));db.commit()
    started=time.monotonic()
    for number,row in enumerate(pending):
        spec=specs[row['spec_id']]
        prompt=protocol.view_prompt(questions[row['issue']],spec['profile'])
        rendered=tok.apply_chat_template([{'role':'user','content':prompt}],tokenize=False,add_generation_prompt=True)
        ins=tok(rendered,add_special_tokens=False,return_tensors='pt')
        if ins['input_ids'].shape[1]>8192:raise ValueError('Input cap exceeded; no silent truncation')
        ins={k:v.to('cuda') for k,v in ins.items()}
        phase_seed=derive_generation_seed(row['issue'],row['seed'],row['spec_id'],row['draw'])
        torch.manual_seed(phase_seed)
        before=time.monotonic()
        request_key=identity_digest(row)
        attempt=db.execute('INSERT INTO attempts(request_key,started_utc,slurm_job_id,input_tokens,status) VALUES(?,?,?,?,?)',
                          (request_key,time.time(),os.environ['SLURM_JOB_ID'],int(ins['attention_mask'].sum()),'started')).lastrowid
        db.commit()
        try:
            with torch.inference_mode():
                generated=model.generate(**ins,max_new_tokens=128,do_sample=True,temperature=.7,
                                          top_p=.9,pad_token_id=tok.pad_token_id)
        except Exception as error:
            db.execute('UPDATE attempts SET status=?,elapsed_seconds=?,error_type=? WHERE attempt_id=?',
                       ('failed',time.monotonic()-before,type(error).__name__,attempt));db.commit()
            raise
        ids=generated[0,ins['input_ids'].shape[1]:].tolist()
        length=ids.index(tok.eos_token_id)+1 if tok.eos_token_id in ids else len(ids)
        text=tok.decode(ids,skip_special_tokens=True)
        payload={**row,'family':args.family,'profile':spec['profile'],'text':text,'prompt':prompt,
                 'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'phase_seed':phase_seed,
                 'input_tokens':int(ins['attention_mask'].sum()),'output_tokens':length,
                 'at_token_cap':length==128,'empty_output':not text.strip(),
                 'generation_seconds':time.monotonic()-before,'slurm_job_id':os.environ['SLURM_JOB_ID'],
                 'host':socket.gethostname(),'reference_text_used_in_prompts':False,
                 'coverage_scored':False}
        db.execute('INSERT INTO events VALUES(?,?)',(request_key,json.dumps(payload,ensure_ascii=False)))
        db.execute('UPDATE attempts SET status=?,elapsed_seconds=? WHERE attempt_id=?',
                   ('completed',time.monotonic()-before,attempt))
        db.commit()
        if number%10==0:print(json.dumps({'completed_new':number+1,'pending_at_start':len(pending)}),flush=True)
    db.close()
    return {'new_generations':len(pending),'generation_seconds':time.monotonic()-started,
            'reference_text_used_in_prompts':False,'paid_API_calls':0}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for field in ['plan','questions','model','protocol','output']:
        p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--family',choices=['qwen','mistral'],required=True)
    p.add_argument('--model-id',required=True);p.add_argument('--revision',required=True)
    p.add_argument('--selection-freeze',type=Path);p.add_argument('--measurement-gate',type=Path)
    print(json.dumps(run(p.parse_args())))

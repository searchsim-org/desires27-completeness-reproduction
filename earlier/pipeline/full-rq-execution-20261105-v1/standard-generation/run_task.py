#!/usr/bin/env python3
"""Hash-gated, namespaced execution of an unchanged original generation task."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import platform
import signal
import socket
import subprocess
import sys
import time
from standard_plan import RUN_ID, CONFIG, CODE_FILES, digest, load, task_definition, validate_receipt


def now():
    return datetime.now(timezone.utc).isoformat()


def write_new(path,value):
    with path.open('x') as f:
        json.dump(value,f,indent=2);f.write('\n')


def validate_plan(run_root,index):
    code=run_root/'standard-generation';path=code/'plan.json';plan=load(path)
    if plan['run_root']!=str(run_root) or plan['run_id']!=RUN_ID:
        raise ValueError('Wrong frozen run identity')
    for name in CODE_FILES:
        if digest(code/name)!=plan['execution_code_sha256'][name]:
            raise ValueError('Frozen execution code changed: '+name)
    for field in ['questions_only','split','config']:
        if digest(Path(plan[field+'_path']))!=plan[field+'_sha256']:
            raise ValueError('Frozen input changed: '+field)
    if load(Path(plan['config_path']))!=CONFIG:
        raise ValueError('Generation settings differ from the original fixed protocol')
    for name,sha in plan['selection_sha256'].items():
        if digest(code/'frozen-inputs'/name)!=sha:
            raise ValueError('Frozen question shard changed')
    task=task_definition(index,plan['shards'])
    if task!=plan['tasks'][index]:
        raise ValueError('Frozen array task mapping changed')
    return plan,task,path


def scan_events(path,namespace):
    """Read event accounting fields only; never make semantic judgments."""
    result={'complete_event_records':0,'recorded_input_tokens':0,'recorded_output_tokens':0,
            'trailing_incomplete_bytes':0,'event_uids_unique':True}
    uids=set()
    if not path.exists():return result
    with path.open('rb') as f:
        for line in f:
            try:row=json.loads(line)
            except (json.JSONDecodeError,UnicodeDecodeError):
                result['trailing_incomplete_bytes']+=len(line)
                if f.read(1):raise ValueError('Malformed nonfinal event record; preserve and inspect')
                break
            if row['event_namespace']!=namespace or row['event_uid']!=namespace+':'+str(row['event_id']):
                raise ValueError('Colliding or incorrect global event identity')
            if row['event_uid'] in uids:raise ValueError('Duplicate event UID in attempt')
            uids.add(row['event_uid'])
            result['complete_event_records']+=1
            result['recorded_input_tokens']+=row['input_tokens']
            result['recorded_output_tokens']+=row['output_tokens']
    return result


def attempt_accounting(attempt):
    request=load(attempt/'request.json')
    cost=scan_events(attempt/'raw/events.jsonl',request['event_namespace'])
    outcome=load(attempt/'outcome.json') if (attempt/'outcome.json').exists() else {}
    return {'attempt_id':attempt.name,'slurm':request['slurm'],
            'started_utc':request['started_utc'],'outcome':outcome,**cost,
            'recorded_cost_is_lower_bound':outcome.get('completion_verified') is not True,
            'unrecorded_inference_cost':'unknown for incomplete attempts; not zero'}


def save_cost_ledger(task_root):
    attempts=sorted(p for p in task_root.glob('attempt-*') if p.is_dir())
    entries=[attempt_accounting(p) for p in attempts]
    ledger={'all_attempts_retained':True,'attempts':entries,
            'total_recorded_events':sum(e['complete_event_records'] for e in entries),
            'total_recorded_input_tokens':sum(e['recorded_input_tokens'] for e in entries),
            'total_recorded_output_tokens':sum(e['recorded_output_tokens'] for e in entries),
            'interpretation':'Include every attempt in generation expenditure. Missing inference before failed writes is unknown. Use retained Slurm IDs/elapsed data for GPU cost.'}
    temp=task_root/'cost-ledger.next.json'
    temp.write_text(json.dumps(ledger,indent=2)+'\n')
    temp.replace(task_root/'cost-ledger.json')
    return ledger


def verify_complete(attempt,plan,task,plan_sha):
    req=load(attempt/'request.json')
    if req['plan_sha256']!=plan_sha or req['task']!=task:
        raise ValueError('Existing attempt belongs to different frozen parameters')
    raw=attempt/'raw'
    names=['events.jsonl','manifest.json','engineering-summary.json']
    if any(not (raw/name).is_file() for name in names):return None
    m,s=load(raw/'manifest.json'),load(raw/'engineering-summary.json')
    if (m['model_id']!=task['model_id'] or m['model_revision']!=task['revision']
        or m['code_sha256']!=plan['execution_code_sha256']['run_society_engineering.py']
        or m['protocol_sha256']!=plan['execution_code_sha256']['society_protocol.py']
        or m['writer_sha256']!=plan['execution_code_sha256']['reliable_jsonl.py']
        or m['config_sha256']!=plan['config_sha256']
        or m['selection_sha256']!=plan['selection_sha256'][task['shard_id']+'-selection.json']
        or m['reference_file_sha256']!=plan['questions_only_sha256']
        or m['reference_text_used_in_prompts'] is not False):
        raise ValueError('Generator manifest identity/parameters differ')
    expected={(issue,n,seed) for issue in task['issues'] for n in CONFIG['population_sizes'] for seed in CONFIG['seeds']}
    cells={(r['issue_sha256'],r['population'],r['seed']) for r in s['runs']}
    if cells!=expected or len(s['runs'])!=45 or s['unique_physical_generation_calls']!=37800:
        raise ValueError('Incomplete or duplicated protocol cells')
    for row in s['runs']:
        if set(row['conditions'])!={'repeated_sampling','independent_personas','private_continuation','deliberation'}:
            raise ValueError('Missing original condition')
        if any(c['logical_generation_calls']!=5*row['population'] for c in row['conditions'].values()):
            raise ValueError('Condition call expenditure differs from fixed design')
    cost=scan_events(raw/'events.jsonl',req['event_namespace'])
    if cost['complete_event_records']!=37800 or cost['trailing_incomplete_bytes']:
        raise ValueError('Complete metadata disagrees with physical event stream')
    return {'plan_sha256':plan_sha,'task_index':task['task_index'],'family':task['family'],
            'shard_id':task['shard_id'],'accepted_attempt':attempt.name,
            'event_namespace':req['event_namespace'],'physical_events':37800,
            'artifact_sha256':{name:digest(raw/name) for name in names},
            'question_input_kind':'questions only; no human reference statements',
            'selection_policy':'First valid complete attempt, independent of response content',
            'clearance':req['clearance']}


def verified_skip(task_root,plan,task,plan_sha):
    completion=task_root/'completion-receipt.json'
    if not completion.exists():return None
    previous=load(completion)
    actual=verify_complete(task_root/previous['accepted_attempt'],plan,task,plan_sha)
    if actual!=previous:raise ValueError('Previously completed task no longer verifies')
    return previous


def run(run_root,index,receipt_path,retry=False,preflight=False):
    if platform.system()=='Darwin':raise ValueError('Remote execution only')
    run_root=run_root.resolve()
    plan,task,plan_path=validate_plan(run_root,index)
    # Gate before GPU loading, task/attempt creation or examining test outputs.
    clearance=validate_receipt(receipt_path,plan_path)
    model=Path(task['model_dir'])
    if not model.is_dir() or model.name!=task['revision']:
        raise ValueError('Pinned cached model is unavailable; no automatic download')
    if preflight:return {'status':'cleared_preflight','task_index':index,'new_calls':0}
    if not os.environ.get('SLURM_JOB_ID') or os.environ.get('SLURM_ARRAY_TASK_ID')!=str(index):
        raise ValueError('Use the fixed Slurm array; no login-node inference')
    code=run_root/'standard-generation';plan_sha=digest(plan_path)
    task_root=code/'outputs'/task['family']/task['shard_id'];task_root.mkdir(parents=True,exist_ok=True)
    with (task_root/'.execution.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if verified_skip(task_root,plan,task,plan_sha):
            return {'status':'already_complete','task_index':index,'new_calls':0}
        attempts=sorted(p for p in task_root.glob('attempt-*') if p.is_dir())
        for attempt in attempts:
            complete=verify_complete(attempt,plan,task,plan_sha)
            if complete:
                write_new(task_root/'completion-receipt.json',complete)
                save_cost_ledger(task_root)
                return {'status':'recovered_complete','task_index':index,'new_calls':0}
        if attempts and not retry:
            save_cost_ledger(task_root)
            raise ValueError('Partial attempts retained; retry requires explicit --retry-incomplete')
        attempt_id=f'attempt-{len(attempts)+1:04d}'
        attempt=task_root/attempt_id;attempt.mkdir(exist_ok=False)
        namespace='/'.join([RUN_ID,task['family'],task['shard_id'],attempt_id])
        request={'started_utc':now(),'plan_sha256':plan_sha,'task':task,'event_namespace':namespace,
                 'clearance':clearance,'slurm':{k:os.environ.get(k) for k in ['SLURM_JOB_ID','SLURM_ARRAY_JOB_ID','SLURM_ARRAY_TASK_ID','SLURM_JOB_NODELIST']}}
        write_new(attempt/'request.json',request)
        env=os.environ.copy();env.update({'SOA_RUN_ID':RUN_ID,'SOA_FAMILY':task['family'],
            'SOA_SHARD_ID':task['shard_id'],'SOA_ATTEMPT_ID':attempt_id,
            'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','PYTHONUNBUFFERED':'1'})
        command=[sys.executable,str(code/'run_society_engineering.py'),
            '--config',plan['config_path'],'--model',task['model_dir'],'--model-id',task['model_id'],
            '--references',plan['questions_only_path'],'--selection',str(code/'frozen-inputs'/(task['shard_id']+'-selection.json')),
            '--output-dir',str(attempt/'raw'),'--expected-host',socket.gethostname()]
        process=None;started=time.monotonic();exitcode=None;error=None;complete=None
        def terminated(signum,frame):
            raise InterruptedError('Received termination signal '+str(signum))
        previous=signal.signal(signal.SIGTERM,terminated)
        try:
            with (attempt/'generator.stdout').open('x') as stdout,(attempt/'generator.stderr').open('x') as stderr:
                process=subprocess.Popen(command,cwd=code,env=env,stdout=stdout,stderr=stderr)
                exitcode=process.wait()
            if exitcode==0:
                complete=verify_complete(attempt,plan,task,plan_sha)
                if complete is None:raise ValueError('Generator exited without complete artifacts')
        except BaseException as e:
            error=type(e).__name__+': '+str(e)
            if process is not None and process.poll() is None:
                process.terminate()
                try:process.wait(timeout=15)
                except subprocess.TimeoutExpired:process.kill();process.wait()
            exitcode=process.returncode if process is not None else None
        finally:
            signal.signal(signal.SIGTERM,previous)
            write_new(attempt/'outcome.json',{'finished_utc':now(),'elapsed_wall_seconds':time.monotonic()-started,
                'generator_exit_code':exitcode,'error':error,'completion_verified':complete is not None})
            save_cost_ledger(task_root)
        if complete is None:raise RuntimeError('Attempt incomplete; all logs/events retained: '+str(attempt))
        write_new(task_root/'completion-receipt.json',complete)
        return {'status':'completed','task_index':index,'physical_events':37800,
                'attempt':attempt_id,'previous_incomplete_attempts':len(attempts)}


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--run-root',type=Path,required=True)
    ap.add_argument('--task-index',type=int,required=True)
    ap.add_argument('--clearance-receipt',type=Path,required=True)
    ap.add_argument('--retry-incomplete',action='store_true')
    ap.add_argument('--preflight-only',action='store_true')
    args=ap.parse_args()
    print(json.dumps(run(args.run_root,args.task_index,args.clearance_receipt,
                         args.retry_incomplete,args.preflight_only)))

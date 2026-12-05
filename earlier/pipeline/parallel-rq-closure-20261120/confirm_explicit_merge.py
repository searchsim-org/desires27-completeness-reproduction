"""Close corrected traces, preserve350borrowed origins, create90endpoint bank."""
from study_prompts import prompt as _prompt
import collections,json,os,pathlib,sqlite3,subprocess
from confirm_explicit_prepare import ROOT,A,load,sha,digest,checked_plan,read_db,expected,save_new

def borrowed_endpoint(row,e):
    i=e['identity'];return {'issue':i['issue'],'repetition':i['repetition'],'selector':i['selector'],'condition':'direct','source_id':row['source_id'],'physical_source_id':row['source_id'],'text':e['text'],'references_used':False,'seed':e['seed'],'cap':e['cap'],'model_id':e['model_id'],'revision':e['revision'],'origin':{'root':str(A),'database':row['source_database'],'request_key':row['source_id'],'payload_sha256':row['payload_sha256'],'new_generation':False,'actual_original_identity':dict(e['identity'])}}

def main():
    assert os.environ.get('SLURM_JOB_ID');plan=checked_plan();submission=load(ROOT/'submission.json');jobs=submission['generation_job_ids'];r=subprocess.run(['sacct','-j',','.join(jobs),'--format=JobIDRaw,State','--parsable2','--noheader'],check=True,capture_output=True,text=True).stdout;states={p[0]:p[1] for p in (x.split('|') for x in r.splitlines()) if p[0] in jobs};assert len(states)==15 and all(s=='COMPLETED' for s in states.values())
    new_events={};new_origins={};stage_counts={}
    for stage,family in [('update','qwen'),('update','mistral'),('final','qwen')]:
        rows={};attempts={};sources=[]
        for shard in range(5):
            q=sorted(plan['allowed_issues'])[shard];fp=ROOT/'outputs'/(stage+'-'+family+'-shard-'+str(shard).zfill(2)+'.sqlite');ee,meta=read_db(fp);assert set(ee)==expected(plan,stage,family,q) and json.loads(meta['recipe'])['plan_sha256']==sha(ROOT/'plan.json');db=sqlite3.connect('file:'+str(fp)+'?mode=ro',uri=True);aa={r[0]:r for r in db.execute('select request_key,status,started,error_type from attempts')};db.close();assert set(aa)==set(ee) and all(r[1]=='completed' and r[3] is None for r in aa.values());assert not set(rows)&set(ee)
            for key,e in ee.items():assert digest(e['identity'])==key and e['new_generation'] and not e['references_used'];new_origins[key]={'root':str(ROOT),'database':str(fp),'request_key':key,'payload_sha256':digest(e),'new_generation':True}
            rows.update(ee);attempts.update(aa);sources.append({'file':fp.name,'sha256':sha(fp),'events':len(ee)})
        assert set(rows)==expected(plan,stage,family);dest=ROOT/'outputs'/(stage+'-'+family+'.sqlite');assert not dest.exists();db=sqlite3.connect(dest);db.executescript('create table meta(key text primary key,value text not null);create table events(request_key text primary key,payload text not null);create table attempts(request_key text primary key,status text,started real,error_type text);');db.execute('insert into meta values(?,?)',('merge_provenance',json.dumps(sources)));db.executemany('insert into events values(?,?)',[(k,json.dumps(v)) for k,v in rows.items()]);db.executemany('insert into attempts values(?,?,?,?)',attempts.values());db.commit();assert db.execute('pragma integrity_check').fetchone()[0]=='ok';db.close();new_events.update(rows);stage_counts[stage+'-'+family]=len(rows)
    assert sum(stage_counts.values())==568 and stage_counts['final-qwen']==60
    reuse=load(ROOT/'reuse-manifest.remote.json');assert sha(ROOT/'reuse-manifest.remote.json')==plan['reuse_manifest_sha256'];assert collections.Counter(r['kind'] for r in reuse['records'])=={'initial':320,'direct':30}
    borrowed_banks={path:read_db(pathlib.Path(path))[0] for path in plan['borrowed_database_sha256']}
    for row in reuse['records']:
        e=borrowed_banks[row['source_database']][row['source_id']];assert digest(e)==row['payload_sha256'] and sha(pathlib.Path(row['source_database']))==row['source_database_sha256'] and not row['new_generation']
    endpoints=[]
    for key,e in new_events.items():
        i=e['identity']
        if i['stage']!='final':continue
        endpoints.append({'issue':i['issue'],'repetition':i['repetition'],'selector':i['selector'],'condition':i['condition'],'source_id':key,'physical_source_id':key,'text':e['text'],'references_used':False,'seed':e['seed'],'cap':e['cap'],'model_id':e['model_id'],'revision':e['revision'],'origin':new_origins[key]})
    direct_events,_=read_db(A/'outputs/final-qwen.sqlite')
    for row in reuse['records']:
        if row['kind']!='direct':continue
        e=direct_events[row['source_id']];i=e['identity'];assert i['condition']=='direct'
        endpoints.append(borrowed_endpoint(row,e))
    keys=[(e['issue'],e['repetition'],e['selector'],e['condition']) for e in endpoints];assert len(keys)==len(set(keys))==90 and len([e for e in endpoints if e['selector']=='top_individual'])==30
    for q in plan['allowed_issues']:
        for rep in [1,2]:
            for selector in ['top_individual','complementary','random']:
                rr=[e for e in endpoints if (e['issue'],e['repetition'],e['selector'])==(q,rep,selector)];assert {e['condition'] for e in rr}=={'ordinary','private','direct'} and len({e['seed'] for e in rr})==1
    endpoints.sort(key=lambda e:(e['issue'],e['repetition'],e['selector'],e['condition']));save_new(ROOT/'annotation-bank.remote.json',endpoints)
    receipt={'complete':True,'protocol':'replay-v3-explicit-self-id','plan_sha256':sha(ROOT/'plan.json'),'bank_sha256':sha(ROOT/'annotation-bank.remote.json'),'expected_endpoint_records':90,'endpoint_records':90,'top_endpoint_records':30,'new_writer_jobs':states,'bank_writer_job_id':os.environ['SLURM_JOB_ID'],'bank_writer_state_at_receipt_creation':'RUNNING; consumer must independently require COMPLETED','reuse_manifest_sha256':sha(ROOT/'reuse-manifest.remote.json'),'references_used':False,'new_generation_calls':568,'new_generation_stage_counts':stage_counts,'borrowed_initial_records':320,'borrowed_direct_records':30,'borrowed_actual_ids_retained':True,'all_generation_attempts_complete':True,'provider_API_calls':0,'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False}
    save_new(ROOT/'annotation-bank-receipt.json',receipt);print(json.dumps(receipt))

if __name__=='__main__':main()

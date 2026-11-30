"""Close the disjoint one-question GPU shards before any reader/paid grading."""
from study_prompts import prompt as _prompt
import hashlib,json,pathlib,sqlite3
from confirm_design import expected_ids
from confirm_runner import shard_plan
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'development-replications-v1'

def main():
    plan=json.loads((ROOT/'plan.json').read_text());manifest=json.loads((ROOT/'persona-manifest.json').read_text());whole=expected_ids(plan,manifest);receipt={'development_only':True,'reserved_questions_opened':False,'stages':{}}
    for (stage,family),expected in whole.items():
        dest=ROOT/'outputs'/(stage+'-'+family+'.sqlite');assert not dest.exists(),'Do not overwrite an earlier physical generation database'
        collected={};attempts={};sources=[]
        for shard in range(5):
            part,suffix=shard_plan(plan,shard);path=ROOT/'outputs'/(stage+'-'+family+suffix+'.sqlite');db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True)
            rows=dict(db.execute('select request_key,payload from events'));attempt=dict((r[0],r) for r in db.execute('select request_key,status,started,error_type from attempts'))
            assert set(rows)==expected_ids(part,manifest)[stage,family];assert set(attempt)==set(rows) and all(r[1]=='completed' and r[3] is None for r in attempt.values())
            assert not set(collected)&set(rows);recipe=json.loads(db.execute("select value from meta where key='recipe'").fetchone()[0]);assert recipe['shard']==shard and recipe['plan_sha256']==hashlib.sha256((ROOT/'plan.json').read_bytes()).hexdigest()
            for key,payload in rows.items():
                r=json.loads(payload);assert hashlib.sha256(json.dumps(r['identity'],sort_keys=True).encode()).hexdigest()==key and not r['references_used'] and r['development_only']
            db.close();collected.update(rows);attempts.update(attempt);sources.append({'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'events':len(rows)})
        assert set(collected)==expected
        tmp=dest.with_suffix('.merge.sqlite');assert not tmp.exists();db=sqlite3.connect(tmp);db.executescript('create table meta(key text primary key,value text not null);create table events(request_key text primary key,payload text not null);create table attempts(request_key text primary key,status text,started real,error_type text);')
        db.execute('insert into meta values(?,?)',('merge_provenance',json.dumps(sources)));db.executemany('insert into events values(?,?)',collected.items());db.executemany('insert into attempts values(?,?,?,?)',attempts.values());db.commit();assert db.execute('pragma integrity_check').fetchone()[0]=='ok';db.close();tmp.rename(dest)
        rows=[json.loads(v) for v in collected.values()];summary={'stage':stage,'family':family,'physical_calls':len(rows),'input_tokens':sum(r['input_tokens'] for r in rows),'output_tokens':sum(r['output_tokens'] for r in rows),'generation_seconds':sum(r['seconds'] for r in rows),'empty':sum(r['empty'] for r in rows),'at_cap':sum(r['at_cap'] for r in rows),'paid_API_calls':0,'development_only':True,'reserved_questions_opened':False,'source_shards':sources}
        (ROOT/('summary-'+stage+'-'+family+'.json')).write_text(json.dumps(summary,indent=2));receipt['stages'][stage+'-'+family]={'events':len(rows),'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()}
    assert sum(v['events'] for v in receipt['stages'].values())==918
    (ROOT/'merge-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))

if __name__=='__main__':main()

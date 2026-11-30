"""Closed-bank accounting and evidence checks; no live SQLite readers or API calls."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,sqlite3
import analyze,validate
ROOT=analyze.OUT;OUT=ROOT/'single-case-census-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID');summary=json.loads((OUT/'summary.json').read_text());assert summary['complete']
    plan=json.loads((ROOT/'plan.remote.json').read_text());tasks={t['task_id']:t for t in plan['tasks']}
    expected={(t['task_id'],r['id']) for t in plan['tasks'] for r in t['public']['references']}
    db=sqlite3.connect('file:'+str(OUT/'requests.sqlite')+'?mode=ro',uri=True);records=db.execute('select id,task_id,reference_id,state,amount,payload from requests').fetchall();db.close()
    assert len(records)==len(expected)==35626 and {(r[1],r[2]) for r in records}==expected
    counts=collections.Counter();errors=[]
    for rid,tid,ref,state,amount,payload in records:
        d=json.loads(payload) if payload else {'value':None};value=d.get('value');counts[state]+=1;counts['value_'+str(value)]+=1
        assert type(value) is bool or value is None
        if value is True:
            q=d.get('quote');source=tasks[tid]['public']['source']
            if not isinstance(q,str) or not q.strip() or q not in source:errors.append({'source_hash':tid,'reference_id':ref,'reason':'Invalid positive witness'})
        if value is None:counts['genuine_unclear_or_no_decision']+=1
    assert abs(sum(r[4] for r in records)-summary['new_charged_or_reserved'])<1e-7
    result={'expected_pairs':len(expected),'recorded_pairs':len(records),'unique_pairs':len({r[0] for r in records}),
            'complete_source_reference_universe':True,'states_and_values':dict(counts),'positive_evidence_errors':errors,
            'evidence_passed':not errors,'subledger_amount_matches':True,'no_new_API_calls':True,'raw_processing_remote':True,
            'subledger_sha256':hashlib.sha256((OUT/'requests.sqlite').read_bytes()).hexdigest()}
    (OUT/'qa-summary.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='positive_evidence_errors'}))


if __name__=='__main__':main()

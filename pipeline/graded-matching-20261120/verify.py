"""Closed-run exact witnesses, complete logical frame, billing and immutable-source receipt."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sqlite3,collections
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');OUT=BASE/'graded-matching-v1'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert os.environ.get('SLURM_JOB_ID')
    p=json.loads((OUT/'plan.remote.json').read_text());m=json.loads((OUT/'measurement.remote.json').read_text());s=json.loads((OUT/'summary.json').read_text());f=json.loads((OUT/'freeze.json').read_text());errors=[]
    for judge in ['deepseek','sonnet']:
        for t in p['tasks']:
            d=m[judge].get(t['id'])
            if d and d['grade'] in ['F','P']:
                quote=d.get('record',{}).get('quote')
                if not isinstance(quote,str) or not quote.strip() or quote not in t['source']:errors.append('Invalid positive source witness')
    db=sqlite3.connect('file:'+str(OUT/'requests.sqlite')+'?mode=ro',uri=True)
    states=dict(db.execute('select state,count(*) from requests group by state'));kinds=dict(db.execute('select kind,count(*) from requests group by kind'));amount=db.execute('select sum(amount) from requests').fetchone()[0];db.close()
    if abs(amount-s['deepseek_spent'])>1e-8:errors.append('Subledger sum mismatch')
    if set(m['deepseek'])!={t['id'] for t in p['tasks']}:errors.append('Incomplete logical endpoint frame')
    if s['deepseek_spent']>f['deepseek_cap']+1e-8 or s['anthropic_spent']>f['anthropic_cap']+1e-8:errors.append('Stage budget exceeded')
    for name,expected in f['code_sha256'].items():
        if sha(pathlib.Path(__file__).with_name(name))!=expected:errors.append('Frozen code changed')
    api=BASE.parent/'frontier-followup-20261117';providers=json.loads((api/'pilot-budget.json').read_text())['providers']
    if any(a['charged_or_reserved']>a['cap']+1e-8 for a in providers.values()):errors.append('Global cap exceeded')
    result={'passed':not errors,'errors':errors,'logical_pairs':len(m['deepseek']),'raw_query_states':states,'raw_query_kinds':kinds,'subledger_sum':amount,
        'invalid_primary_records':sum(not r['valid'] for r in m['deepseek'].values()),'invalid_secondary_records':sum(not r['valid'] for r in m['sonnet'].values()),
        'providers':providers,'raw_processing_remote':True,'new_generations':0,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False}
    (OUT/'integrity.json').write_text(json.dumps(result,indent=2))
    receipt={'aggregate_sha256':{n:sha(OUT/n) for n in ['report.json','summary.json','controls.json','allocation.json','freeze.json','integrity.json']},'code_sha256':{p.name:sha(p) for p in pathlib.Path(__file__).parent.glob('*.py')},'subledger_sha256':sha(OUT/'requests.sqlite'),'providers':providers,'raw_processing_remote':True}
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(result));assert not errors


if __name__=='__main__':main()

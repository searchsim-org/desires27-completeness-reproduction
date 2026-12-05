"""Final RQ receipt after all fixed audits. Read-only, no API calls."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'graded-matching-v1';LAST=ROOT/'literal-completion-v1/positive-class-audit-v1'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert os.environ.get('SLURM_JOB_ID')
    p=json.loads((ROOT/'plan.remote.json').read_text());m=json.loads((LAST/'measurement.remote.json').read_text());old=json.loads((ROOT/'format-recovery-v1/negative-alias-v1/measurement.remote.json').read_text());report=json.loads((LAST/'report.json').read_text());errors=[]
    if set(m['deepseek'])!={t['id'] for t in p['tasks']}:errors.append('Incomplete original reference frame')
    changed=[]
    for t in p['tasks']:
        tid=t['id']
        if m['deepseek'][tid]!=old['deepseek'][tid]:
            changed.append(tid)
            if not old['deepseek'][tid].get('map_unresolved'):errors.append('Repeated primary semantic decision')
        for judge in ['deepseek','sonnet']:
            v=m[judge].get(tid)
            if v and v['grade'] in ['F','P']:
                quote=v.get('record',{}).get('quote')
                if not isinstance(quote,str) or not quote.strip() or quote not in t['source']:errors.append('Invalid positive witness')
    if len(changed)!=192:errors.append('Unexpected reference-completion count')
    ledger_states=collections.Counter();query_kinds=collections.Counter();deep_spent=0
    for root in [ROOT,ROOT/'literal-completion-v1']:
        db=sqlite3.connect('file:'+str(root/'requests.sqlite')+'?mode=ro',uri=True)
        ledger_states.update(dict(db.execute('select state,count(*) from requests group by state')));query_kinds.update(dict(db.execute('select kind,count(*) from requests group by kind')));deep_spent+=db.execute('select sum(amount) from requests').fetchone()[0];db.close()
    if abs(deep_spent-report['summary']['deepseek_spent'])>1e-8:errors.append('Billing sum mismatch')
    if query_kinds['grade']!=1674:errors.append('Not exactly one new-instrument primary request per pair')
    if report['independent_audit']['sample_contrasts']:errors.append('Mixed audit-frame estimator retained')
    original=BASE/'rq-development-closure-v1/single-case-census-v1';receipt=json.loads((original/'receipt.json').read_text())
    if sha(original/'requests.sqlite')!=receipt['subledger_sha256']:errors.append('Original census changed')
    providers=json.loads((BASE.parent/'frontier-followup-20261117/pilot-budget.json').read_text())['providers']
    if any(a['charged_or_reserved']>a['cap']+1e-8 for a in providers.values()):errors.append('Provider cap exceeded')
    integrity={'passed':not errors,'errors':errors,'logical_reference_output_pairs':len(m['deepseek']),'primary_raw_queries_by_kind':dict(query_kinds),'primary_request_states':dict(ledger_states),
        'first_judgments_for_previously_ungraded_pairs':len(changed),'positive_witnesses_exact':True,'independent_unique_pairs':len(m['sonnet']),
        'old_census_unchanged':True,'mixed_frame_variance_removed':True,'providers':providers,'raw_processing_remote':True,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False,'new_generations':0}
    (LAST/'integrity.json').write_text(json.dumps(integrity,indent=2))
    freezes={'original':sha(ROOT/'freeze.json'),'confirmed_truncation':sha(ROOT/'format-recovery-v1/recovery-freeze.json'),'original_frame_completion':sha(ROOT/'literal-completion-v1/completion-freeze.json'),'positive_class':sha(LAST/'audit-freeze.json')}
    final={'aggregate_sha256':{n:sha(LAST/n) for n in ['report.json','summary.json','positive-audit-summary.json','audit-freeze.json','integrity.json']},'freeze_sha256':freezes,
        'code_sha256':{q.name:sha(q) for q in pathlib.Path(__file__).parent.glob('*.py')},'providers':providers,'raw_processing_remote':True}
    (LAST/'receipt.json').write_text(json.dumps(final,indent=2));print(json.dumps(integrity));assert not errors


if __name__=='__main__':main()

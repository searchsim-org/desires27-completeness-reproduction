"""Closed-run integrity and receipt; never reads credentials or makes API calls."""
import collections,hashlib,json,os,pathlib
import diagnostic
import analyze,measure
BASE=analyze.BASE;OLD=analyze.OUT/'single-case-census-v1';OUT=BASE/'matching-resolution-v1'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert os.environ.get('SLURM_JOB_ID')
    p=json.loads((OUT/'plan.remote.json').read_text());f=json.loads((OUT/'freeze.json').read_text());r=json.loads((OUT/'report.json').read_text())
    old=json.loads((OLD/'receipt.json').read_text());source=json.loads((OLD/'plan.remote.json').read_text());tasks={t['task_id']:t for t in source['tasks']}
    errors=[];served=collections.Counter();stops=collections.Counter();kinds=collections.Counter()
    if analyze.digest(p['requests'])!=f['requests_sha256']:errors.append('Frozen requests changed')
    for name,expected in f['code_sha256'].items():
        if sha(pathlib.Path(__file__).with_name(name))!=expected:errors.append('Frozen code changed: '+name)
    if sha(OLD/'requests.sqlite')!=old['subledger_sha256']:errors.append('Primary census subledger changed')
    if sha(OLD/'plan.remote.json')!=old['parent_plan_sha256']:errors.append('Primary source plan changed')
    fresh=[q for q in p['requests'] if q['kind']=='probability'];pairs=[(q['metadata']['task_id'],q['metadata']['reference_id']) for q in fresh]
    if len(set(pairs))!=100:errors.append('Probability audit is not 100 distinct pairs')
    past={(a['task_id'],a['reference_id']) for a in json.loads((OLD/'audit-selection.remote.json').read_text())}
    if set(pairs)&past:errors.append('Fresh and prior audit overlap')
    for q in p['requests']:
        if q['kind']!='control':
            t=tasks[q['metadata']['task_id']];ref=next(a for a in t['public']['references'] if a['id']==q['metadata']['reference_id'])
            if q['source']!=t['public']['source'] or q['reference']!=ref['text']:errors.append('Source/reference mismatch')
        fp=OUT/'decisions.remote'/(q['id']+'.json')
        if not fp.exists():errors.append('Unrecorded request');continue
        d=json.loads(fp.read_text());kinds[q['kind']]+=1;served[q['model']+'/'+str(d.get('served_model'))]+=1;stops[str(d.get('stop'))]+=1
    for provider,spent in r['spending'].items():
        if spent>f['caps'][provider]+1e-9:errors.append('Stage cap exceeded')
    providers=json.loads((measure.API/'pilot-budget.json').read_text())['providers']
    for provider,a in providers.items():
        if a['charged_or_reserved']>a['cap']+1e-9:errors.append('Global cap exceeded')
    result={'checks_passed':not errors,'errors':errors,'requests_expected':len(p['requests']),'request_records':dict(kinds),'served_models':dict(served),'stop_reasons':dict(stops),
        'primary_census_unchanged':sha(OLD/'requests.sqlite')==old['subledger_sha256'],'providers':providers,'new_generations':0,
        'raw_processing_remote':True,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False,
        'semantic_validity_established':False,'interpretation':'Integrity verifies identity, conservation, frozen requests and retained records. It is not semantic validation.'}
    (OUT/'integrity.json').write_text(json.dumps(result,indent=2))
    receipt={'aggregate_sha256':{name:sha(OUT/name) for name in ['report.json','mechanism-report.json','freeze.json','transport-check.json','integrity.json']},
        'code_sha256':{q.name:sha(q) for q in pathlib.Path(__file__).parent.glob('*.py')},'providers':providers,'raw_processing_remote':True}
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(result));assert not errors


if __name__=='__main__':main()

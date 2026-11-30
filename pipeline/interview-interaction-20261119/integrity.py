"""Aggregate-only integrity receipt for the fixed developmental interaction bank."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3
from run import ROOT,event_id,parse_facilitator
def expected_ids(plan,manifest):
    result={('initial',family):set() for family in ['qwen','mistral']}
    result.update({('facilitator','qwen'):set(),('update','qwen'):set(),('update','mistral'):set(),('final','qwen'):set()})
    candidates={c['candidate_id']:c for c in manifest['candidates']}
    for issue in plan['allowed_issues']:
        for cid,c in candidates.items():result['initial',c['family']].add(event_id('initial',issue,cid))
    for cell in plan['cells']:
        issue=cell['issue'];selector=cell['selector'];result['facilitator','qwen'].add(event_id('facilitator',issue,selector=selector))
        for condition in plan['conditions']:
            for cid in cell['candidate_ids']:
                result['update',candidates[cid]['family']].add(event_id('update',issue,cid,None if condition=='private' else selector,condition))
        for condition in plan['conditions']+['direct','single']:result['final','qwen'].add(event_id('final',issue,selector=selector,condition=condition))
    return result
def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((ROOT/'plan.json').read_text());manifest=json.loads((ROOT/'persona-manifest.json').read_text())
    expected=expected_ids(plan,manifest);summaries=[];all_events={};complete=True
    for (stage,family),keys in expected.items():
        path=ROOT/'outputs'/(stage+'-'+family+'.sqlite');events={};attempts={}
        if path.exists():
            db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True)
            events={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')}
            attempts=dict(db.execute('select status,count(*) from attempts group by status'));db.close()
        assert set(events)<=keys,'Unexpected generated event'
        if set(events)!=keys:complete=False
        for key,e in events.items():
            assert key==e['request_key'] and not e['references_used']
            assert e['identity']['issue'] in plan['allowed_issues']
            assert e['input_tokens']<=8192
        all_events.update(events)
        summaries.append({'stage':stage,'family':family,'expected':len(keys),'completed':len(events),'missing':len(keys-set(events)),
          'empty':sum(e['empty'] for e in events.values()),'at_cap':sum(e['at_cap'] for e in events.values()),
          'input_tokens':sum(e['input_tokens'] for e in events.values()),'output_tokens':sum(e['output_tokens'] for e in events.values()),'attempt_states':attempts})
    facil=[]
    for cell in plan['cells']:
        key=event_id('facilitator',cell['issue'],selector=cell['selector'])
        ikeys={c:event_id('initial',cell['issue'],c) for c in cell['candidate_ids']}
        if key not in all_events or not set(ikeys.values())<=set(all_events):continue
        supplied={c:all_events[k]['text'] for c,k in ikeys.items()};message,check=parse_facilitator(all_events[key]['text'],supplied)
        facil.append({'fold':cell['fold'],'selector':cell['selector'],'valid_mechanical_provenance':check['compliant'],
          'fallback':check['fallback'],'clarification_requests':len(message['requests']),'semantic_audit_required':check['semantic_audit_required']})
    report={'complete':complete,'stages':summaries,'physical_calls':len(all_events),'maximum_planned_calls':700,
      'facilitator':facil,'paid_API_calls':0,'measured_completeness':False,'manuscript_changed':False,'overleaf_synced':False,
      'raw_text_exported':False,'plan_sha256':hashlib.sha256((ROOT/'plan.json').read_bytes()).hexdigest()}
    assert len(all_events)<=700
    (ROOT/'integrity.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()

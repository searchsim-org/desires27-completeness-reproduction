"""Propagate observed judge disagreement through shared society unions; no API calls."""
from study_prompts import prompt as _prompt
import json,os,pathlib,hashlib
import analyze
ROOT=analyze.OUT/'single-case-census-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((ROOT/'plan.remote.json').read_text())
    sample=json.loads((ROOT/'audit-selection.remote.json').read_text())
    audit=json.loads((ROOT/'audit-summary.json').read_text())
    affected={(a['task_id'],a['reference_id']) for a,b in zip(sample,audit['results']) if b.get('secondary') is None or b['secondary']!=a['primary']}
    labels={t['task_id']:json.loads((ROOT/'decisions'/(t['task_id']+'.json')).read_text())['values'] for t in plan['tasks']}
    sources=plan['sources'];rows=[]
    for cell in plan['generation']['cells']:
        issue,sel=cell['issue'],cell['selector']
        def event(stage,cid=None,cond=None):
            return sources[analyze.key(stage,issue,cid,None if stage=='initial' or stage=='update' and cond=='private' else sel,cond)]['task_id']
        initial=[event('initial',cid) for cid in cell['candidate_ids']]
        groups={'initial':initial}
        for cond in ['private','ordinary','facilitated']:
            updates=[event('update',cid,cond) for cid in cell['candidate_ids']]
            groups['update_'+cond]=updates;groups['public_'+cond]=initial+updates
            groups['readout_'+cond]=[event('final',cond=cond)]
        groups.update({cond:[event('final',cond=cond)] for cond in ['direct','single']})
        for stage,keys in groups.items():
            witnesses={r['id']:{k for k in keys if labels[k][r['id']] is True} for r in plan['references'][issue]['references']}
            disputed={rid:{k for k in keys if (k,rid) in affected} for rid in witnesses}
            rows.append({'fold':cell['fold'],'selector':sel,'stage':stage,'reference_count':len(witnesses),
                'positive_reference_units':sum(bool(ws) for ws in witnesses.values()),
                'positive_units_with_disputed_witness':sum(bool(ws&disputed[rid]) for rid,ws in witnesses.items()),
                'positive_units_with_all_witnesses_disputed':sum(bool(ws) and ws<=disputed[rid] for rid,ws in witnesses.items())})
    out={'rows':rows,'operator':_prompt('rq-development-closure-20261119', 'set_audit.33.32'),
         'unreviewed_error_bound':False,'new_API_calls':0}
    (ROOT/'set-audit-report.json').write_text(json.dumps(out,indent=2))
    api=analyze.BASE.parent/'frontier-followup-20261117';ledger=json.loads((api/'pilot-budget.json').read_text())
    artifacts={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.json') if not p.name.endswith('.remote.json') and p.name!='receipt.json'}
    code={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path(__file__).parent.glob('*.py')}
    receipt={'date':'2026-11-19','status':'complete census, independent audit, RQ projections, sensitivity and integrity checks',
        'providers':ledger['providers'],'artifact_sha256':artifacts,'code_sha256':code,'subledger_sha256':hashlib.sha256((ROOT/'requests.sqlite').read_bytes()).hexdigest(),
        'parent_plan_sha256':hashlib.sha256((ROOT/'plan.remote.json').read_bytes()).hexdigest(),
        'raw_processing_remote':True,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False,
        'measurement_validated':False,'reason':'Independent audit disagreed on 38 of 50 effect-enriched positive matches; synthetic control success is insufficient.'}
    (ROOT/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps({'aggregate_rows':len(rows),'providers':ledger['providers']}))


if __name__=='__main__':main()

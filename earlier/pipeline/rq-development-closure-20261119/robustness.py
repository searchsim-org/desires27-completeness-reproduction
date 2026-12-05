"""Observed audit disagreement as shared unknowns, never an asserted correction."""
from study_prompts import prompt as _prompt
import json, os, statistics
import analyze
from core import bounds
OUT=analyze.OUT


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((OUT/'plan.remote.json').read_text());report=json.loads((OUT/'rq-report.json').read_text())
    sample=json.loads((OUT/'audit-selection.remote.json').read_text());audit=json.loads((OUT/'audit-summary.json').read_text())
    assert len(sample)==len(audit['results'])
    uncertain={(r['task_id'],r['reference_id']) for r,a in zip(sample,audit['results']) if a.get('secondary') is None or a['secondary']!=r['primary']}
    qa_path=OUT/'qa-summary.json'
    witness_errors=json.loads(qa_path.read_text()).get('positive_evidence_errors',[]) if qa_path.exists() else []
    uncertain.update((r['source_hash'],r['reference_id']) for r in witness_errors)
    freeze={'operator':_prompt('rq-development-closure-20261119', 'robustness.17.23'),
        'sample_sha256':analyze.digest(sample),'affected_source_reference_decisions':len(uncertain),'invalid_positive_witnesses':len(witness_errors),
        'interpretation':'Sensitivity to observed audited disagreement only. Does not bound unreviewed errors or establish accuracy.',
        'primary_results_replaced':False,'new_API_calls':0}
    (OUT/'robustness-freeze.json').write_text(json.dumps(freeze,indent=2))
    bank={}
    for t in plan['tasks']:
        p=OUT/'decisions'/(t['task_id']+'.json');d=json.loads(p.read_text()) if p.exists() else {'values':{}}
        rr={r['id'] for r in t['public']['references']};low={r for r,v in d['values'].items() if v is True};upper=low|(rr-set(d['values']))|{r for r,v in d['values'].items() if v is None}
        for tid,r in uncertain:
            if tid==t['task_id']:low.discard(r);upper.add(r)
        bank[t['task_id']]=(low,upper)
    cells={(c['fold'],c['selector']):c for c in plan['generation']['cells']};sources=plan['sources']
    def ids(cell,stage):
        issue,sel=cell['issue'],cell['selector'];I=[sources[analyze.key('initial',issue,cid)]['task_id'] for cid in cell['candidate_ids']]
        if stage=='initial':return I
        if stage in ['direct','single']:return [sources[analyze.key('final',issue,selector=sel,condition=stage)]['task_id']]
        prefix,cond=stage.split('_',1)
        if prefix=='readout':return [sources[analyze.key('final',issue,selector=sel,condition=cond)]['task_id']]
        U=[sources[analyze.key('update',issue,cid,None if cond=='private' else sel,cond)]['task_id'] for cid in cell['candidate_ids']]
        return I+U if prefix=='public' else U
    results=[]
    for item in report['comparisons']:
        comp=item['comparison'];left,right=comp.split('_minus_',1);rows=[]
        for old in item['folds']:
            fold=old['fold'];cell=cells[fold,item['selector']];issue=cell['issue'];rr={r['id'] for r in plan['references'][issue]['references']}
            if left.startswith('selection_'):
                stage=left.removeprefix('selection_');groups=[ids(cell,stage),ids(cells[fold,right],stage)];fn=lambda a,b:a-b
            else:
                if right.endswith('_initial_retention'):
                    right_cond=right.removesuffix('_initial_retention');groups=[ids(cell,'initial'),ids(cell,left),ids(cell,'readout_'+right_cond)];fn=lambda i,a,b:i*(a-b)
                elif right.endswith('_initially_absent'):
                    right_cond=right.removesuffix('_initially_absent');groups=[ids(cell,'initial'),ids(cell,left),ids(cell,'readout_'+right_cond)];fn=lambda i,a,b:(1-i)*(a-b)
                else:
                    stage=left.split('_',1)[0];rstage=right if right in ['direct','single'] else stage+'_'+right;groups=[ids(cell,left),ids(cell,rstage)];fn=lambda a,b:a-b
            lo,hi=bounds(bank,groups,rr,fn);rows.append({'fold':fold,'lower_pp':100*lo/len(rr),'upper_pp':100*hi/len(rr)})
        results.append({'selector':item['selector'],'comparison':comp,'primary_lower_pp':item['mean_lower_pp'],'primary_upper_pp':item['mean_upper_pp'],
            'audited_uncertainty_lower_pp':statistics.mean(r['lower_pp'] for r in rows),'audited_uncertainty_upper_pp':statistics.mean(r['upper_pp'] for r in rows),'folds':rows})
    (OUT/'robustness-report.json').write_text(json.dumps({'operator':freeze,'comparisons':results},indent=2))
    # Diagnose synthetic failures without exporting any natural text.
    control_errors=[]
    for t in plan['controls']:
        p=OUT/'decisions'/(t['task_id']+'.json');d=json.loads(p.read_text()) if p.exists() else {'values':{}}
        for rid,gold in t['expected'].items():
            value=d['values'].get(rid)
            if value is not gold:control_errors.append({'case':t['name'],'reference_id':rid,'expected':gold,'observed':value,'transport_errors':d.get('errors',[])})
    (OUT/'control-error-summary.json').write_text(json.dumps({'errors':control_errors,'no_rule_revision':True},indent=2))
    print(json.dumps({'affected_audit_decisions':len(uncertain),'comparisons':len(results),'control_error_decisions':len(control_errors)}))


if __name__=='__main__':main()

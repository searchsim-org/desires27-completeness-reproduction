"""Aggregate diagnosis, probability agreement, and existing RQ sensitivity. No new calls."""
import collections,json,os,pathlib,statistics,hashlib
import diagnostic
import analyze,measure
from core import bounds
BASE=analyze.BASE;OLD=analyze.OUT/'single-case-census-v1';OUT=BASE/'matching-resolution-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((OUT/'plan.remote.json').read_text());freeze=json.loads((OUT/'freeze.json').read_text());oldplan=json.loads((OLD/'plan.remote.json').read_text())
    oldselection=json.loads((OLD/'audit-selection.remote.json').read_text());oldaudit=json.loads((OLD/'audit-summary.json').read_text())
    ledger=json.loads((OUT/'budget.json').read_text());data=[]
    for r in plan['requests']:
        path=OUT/'decisions.remote'/(r['id']+'.json');d=json.loads(path.read_text()) if path.exists() else {'state':ledger['entries'].get(r['id'],{}).get('state','not_attempted')}
        data.append((r,d))
    probability=[];stratum_results=[];new_uncertain=set()
    for r,d in data:
        if r['kind']!='probability':continue
        value=d.get('value') if not d.get('capped') else None;row=r['metadata']
        probability.append(dict(fold=row['fold'],primary=row['primary'],secondary=value,agrees=value is not None and value==row['primary']))
        if value is None or value!=row['primary']:new_uncertain.add((row['task_id'],row['reference_id']))
    for st in plan['strata']:
        rows=[r for r in probability if r['fold']==st['fold'] and r['primary']==st['primary']];n=st['sample']
        agrees=sum(r['agrees'] for r in rows);unknown=sum(r['secondary'] is None for r in rows)+(n-len(rows))
        stratum_results.append(dict(st,observed=len(rows),agreed=agrees,disagreed=n-agrees-unknown,unresolved=unknown,agreement_lower=agrees/n,agreement_upper=(agrees+unknown)/n))
    estimates=[]
    for polarity in [True,False]:
        ss=[s for s in stratum_results if s['primary']==polarity];N=sum(s['population'] for s in ss)
        estimates.append({'primary':polarity,'population':N,'sample':sum(s['sample'] for s in ss),
            'weighted_agreement_lower':sum(s['population']*s['agreement_lower'] for s in ss)/N,
            'weighted_agreement_upper':sum(s['population']*s['agreement_upper'] for s in ss)/N,
            'macro_question_agreement_lower':statistics.mean(s['agreement_lower'] for s in ss),
            'interpretation':'Agreement with archived primary labels in the eligible source-pair frame, not human accuracy. Ranges only allow unresolved secondary votes. Source/reference clustering and unreviewed systematic errors are not bounded.'})
    diagnoses=[]
    for r,d in data:
        if r['kind']!='diagnostic':continue
        i=r['metadata']['old_audit_index'];old=oldaudit['results'][i];valid=d.get('valid_structure',False) and not d.get('capped',False)
        diagnoses.append({'index':i,'model':r['model'],'primary':r['metadata']['primary'],'previous_secondary':old.get('secondary'),
            'old_agreement':old.get('agrees',False),'valid':valid,'v':d['diagnosis']['v'] if valid else None,
            'reasons':d['diagnosis']['reasons'] if valid else [],'requirement_states':[a['v'] for a in d['diagnosis']['requirements']] if valid else [],
            'state':d.get('state'),'stop':d.get('stop')})
    diagnostic_summary=[]
    for model in ['deepseek-flash','claude-opus-5-5']:
        for group in ['all','old_positive_dispute','old_positive_agreement','old_negative_dispute','old_negative_agreement']:
            def eligible(a):
                if group=='all':return True
                return a['primary']==('positive' in group) and a['old_agreement']==('dispute' not in group)
            rr=[a for a in diagnoses if a['model']==model and eligible(a)]
            diagnostic_summary.append({'model':model,'group':group,'cases':len(rr),'valid':sum(a['valid'] for a in rr),
                'statuses':dict(collections.Counter(str(a['v']) for a in rr)),
                'reasons':dict(collections.Counter(v for a in rr for v in set(a['reasons']))),
                'requirement_states':dict(collections.Counter(v for a in rr for v in a['requirement_states']))})
    overlap=[]
    for i in sorted({a['index'] for a in diagnoses if a['model']=='claude-opus-5-5'}):
        rr={a['model']:a for a in diagnoses if a['index']==i};a=rr['deepseek-flash'];b=rr['claude-opus-5-5']
        overlap.append({'deepseek':a['v'],'opus':b['v'],'both_valid':a['valid'] and b['valid'],'both_nonfull':a['valid'] and b['valid'] and a['v'] in ['partial','absent'] and b['v'] in ['partial','absent'],
            'common_reason_codes':sorted(set(a['reasons'])&set(b['reasons']))})
    controls=[]
    for r,d in data:
        if r['kind']=='control':controls.append({'name':r['metadata']['name'],'expected':r['metadata']['expected'],'observed':d.get('value'),'pass':d.get('value') is r['metadata']['expected'] and not d.get('capped',False)})
    affected={(a['task_id'],a['reference_id']) for a,b in zip(oldselection,oldaudit['results']) if b.get('secondary') is None or b.get('secondary')!=a['primary']}|new_uncertain
    bank={}
    for t in oldplan['tasks']:
        values=json.loads((OLD/'decisions'/(t['task_id']+'.json')).read_text())['values'];lo={r for r,v in values.items() if v is True};hi=lo|{r for r,v in values.items() if v is None}
        for tid,r in affected:
            if tid==t['task_id']:lo.discard(r);hi.add(r)
        bank[t['task_id']]=(lo,hi)
    cells={(c['fold'],c['selector']):c for c in oldplan['generation']['cells']};sources=oldplan['sources']
    def ids(cell,stage):
        issue,sel=cell['issue'],cell['selector'];I=[sources[analyze.key('initial',issue,c)]['task_id'] for c in cell['candidate_ids']]
        if stage=='initial':return I
        if stage in ['direct','single']:return [sources[analyze.key('final',issue,selector=sel,condition=stage)]['task_id']]
        prefix,cond=stage.split('_',1)
        if prefix=='readout':return [sources[analyze.key('final',issue,selector=sel,condition=cond)]['task_id']]
        U=[sources[analyze.key('update',issue,c,None if cond=='private' else sel,cond)]['task_id'] for c in cell['candidate_ids']]
        return I+U if prefix=='public' else U
    comparisons=[]
    for old in json.loads((OLD/'rq-report.json').read_text())['comparisons']:
        left,right=old['comparison'].split('_minus_',1);rows=[]
        for f in old['folds']:
            fold=f['fold'];cell=cells[fold,old['selector']];refs={r['id'] for r in oldplan['references'][cell['issue']]['references']}
            if left.startswith('selection_'):
                stage=left.removeprefix('selection_');groups=[ids(cell,stage),ids(cells[fold,right],stage)];fn=lambda a,b:a-b
            elif right.endswith('_initial_retention'):
                rc=right.removesuffix('_initial_retention');groups=[ids(cell,'initial'),ids(cell,left),ids(cell,'readout_'+rc)];fn=lambda i,a,b:i*(a-b)
            elif right.endswith('_initially_absent'):
                rc=right.removesuffix('_initially_absent');groups=[ids(cell,'initial'),ids(cell,left),ids(cell,'readout_'+rc)];fn=lambda i,a,b:(1-i)*(a-b)
            else:
                stage=left.split('_',1)[0];rs=right if right in ['direct','single'] else stage+'_'+right;groups=[ids(cell,left),ids(cell,rs)];fn=lambda a,b:a-b
            lo,hi=bounds(bank,groups,refs,fn);rows.append({'fold':fold,'lower_pp':100*lo/len(refs),'upper_pp':100*hi/len(refs)})
        comparisons.append({'selector':old['selector'],'comparison':old['comparison'],'primary_lower_pp':old['mean_lower_pp'],'primary_upper_pp':old['mean_upper_pp'],
            'updated_audit_lower_pp':statistics.mean(a['lower_pp'] for a in rows),'updated_audit_upper_pp':statistics.mean(a['upper_pp'] for a in rows),'folds':rows})
    provider=json.loads((measure.API/'pilot-budget.json').read_text())['providers']
    report={'request_count':len(data),'states':dict(collections.Counter(d.get('state') for _,d in data)),
        'transport':json.loads((OUT/'transport-check.json').read_text()),'probability_audit':{'strata':stratum_results,'estimates':estimates,'table':dict(collections.Counter(str(r['primary'])+'/'+str(r['secondary']) for r in probability))},
        'diagnostics':diagnostic_summary,'diagnostic_model_overlap':overlap,'controls':controls,'primary_labels_replaced':False,
        'audit_affected_pairs':len(affected),'newly_affected_pairs':len(new_uncertain),'comparisons':comparisons,
        'spending':ledger['charged_or_reserved'],'providers':provider,'raw_processing_remote':True,'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False,
        'limitations':['Model agreement is not semantic truth. Diagnostic requirement extraction is not independently validated.',
            'No full-bank relabeling or pair-level error correction of society unions. No new agent generations or reserved questions.',
            'Observed-disagreement sensitivity does not bound unreviewed systematic label errors. No new RQ or condition selected from these outcomes.']}
    (OUT/'report.json').write_text(json.dumps(report,indent=2))
    receipt={'freeze_sha256':hashlib.sha256((OUT/'freeze.json').read_bytes()).hexdigest(),'report_sha256':hashlib.sha256((OUT/'report.json').read_bytes()).hexdigest(),
        'providers':provider,'raw_processing_remote':True,'code_sha256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in pathlib.Path(__file__).parent.glob('*.py')}}
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps({'requests':len(data),'controls_passed':sum(c['pass'] for c in controls),'controls_expected':len(controls),'probability_table':report['probability_audit']['table'],'diagnostic_summary':diagnostic_summary,'providers':provider}))


if __name__=='__main__':main()

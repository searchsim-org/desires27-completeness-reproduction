"""Existing RQ4/RQ5 candidate: initial-supply strata and selection-by-exposure contrasts."""
from study_prompts import prompt as _prompt
import json,os,statistics
import diagnostic
import analyze
from core import bounds
BASE=analyze.BASE;OLD=analyze.OUT/'single-case-census-v1';OUT=BASE/'matching-resolution-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID')
    p=json.loads((OLD/'plan.remote.json').read_text());sources=p['sources'];cells={(c['fold'],c['selector']):c for c in p['generation']['cells']}
    pairs=json.loads((OLD/'audit-selection.remote.json').read_text());votes=json.loads((OLD/'audit-summary.json').read_text())['results']
    uncertain={(a['task_id'],a['reference_id']) for a,b in zip(pairs,votes) if b.get('secondary') is None or b['secondary']!=a['primary']}
    for r in json.loads((OUT/'plan.remote.json').read_text())['requests']:
        if r['kind']!='probability':continue
        path=OUT/'decisions.remote'/(r['id']+'.json');d=json.loads(path.read_text()) if path.exists() else {};v=d.get('value') if not d.get('capped') else None
        if v is None or v!=r['metadata']['primary']:uncertain.add((r['metadata']['task_id'],r['metadata']['reference_id']))
    banks={name:{} for name in ['primary','audited_uncertainty']}
    for t in p['tasks']:
        values=json.loads((OLD/'decisions'/(t['task_id']+'.json')).read_text())['values'];lo={r for r,v in values.items() if v is True};hi=lo|{r for r,v in values.items() if v is None}
        banks['primary'][t['task_id']]=(lo.copy(),hi.copy())
        for tid,r in uncertain:
            if tid==t['task_id']:lo.discard(r);hi.add(r)
        banks['audited_uncertainty'][t['task_id']]=(lo,hi)
    def initial(c):return [sources[analyze.key('initial',c['issue'],cid)]['task_id'] for cid in c['candidate_ids']]
    def final(c,cond):return [sources[analyze.key('final',c['issue'],selector=c['selector'],condition=cond)]['task_id']]
    strata=[];interaction=[]
    for mode,bank in banks.items():
        for fold,issue in enumerate(sorted(p['references'])):
            refs={r['id'] for r in p['references'][issue]['references']};n=len(refs);comp=cells[fold,'complementary']
            for comparator in ['top_individual','random']:
                other=cells[fold,comparator]
                for cond in ['private','ordinary','facilitated']:
                    groups=[initial(comp),initial(other),final(comp,cond),final(other,cond)]
                    for name,fn in [('both_initial',lambda a,b,c,d:a*b*(c-d)),('complementary_only_initial',lambda a,b,c,d:a*(1-b)*(c-d)),('comparator_only_initial',lambda a,b,c,d:(1-a)*b*(c-d)),('neither_initial',lambda a,b,c,d:(1-a)*(1-b)*(c-d))]:
                        lo,hi=bounds(bank,groups,refs,fn);strata.append({'mode':mode,'fold':fold,'comparator':comparator,'condition':cond,'initial_stratum':name,'lower_pp':100*lo/n,'upper_pp':100*hi/n})
                for cond in ['ordinary','facilitated']:
                    groups=[final(comp,cond),final(other,cond),final(comp,'private'),final(other,'private')]
                    lo,hi=bounds(bank,groups,refs,lambda a,b,c,d:a-b-c+d)
                    interaction.append({'mode':mode,'fold':fold,'comparator':comparator,'exposure':cond,'lower_pp':100*lo/n,'upper_pp':100*hi/n})
    def summarize(rows,keys):
        out=[]
        for vals in sorted({tuple(r[k] for k in keys) for r in rows}):
            rr=[r for r in rows if tuple(r[k] for k in keys)==vals]
            out.append(dict(zip(keys,vals),mean_lower_pp=statistics.mean(r['lower_pp'] for r in rr),mean_upper_pp=statistics.mean(r['upper_pp'] for r in rr),folds=rr))
        return out
    report={'strata':summarize(strata,['mode','comparator','condition','initial_stratum']),
        'selection_by_exposure':summarize(interaction,['mode','comparator','exposure']),
        'interpretation':_prompt('matching-resolution-20261120', 'mechanism.49.25')}
    (OUT/'mechanism-report.json').write_text(json.dumps(report,indent=2));print(json.dumps({'stratum_summaries':len(report['strata']),'interaction_summaries':len(report['selection_by_exposure'])}))


if __name__=='__main__':main()

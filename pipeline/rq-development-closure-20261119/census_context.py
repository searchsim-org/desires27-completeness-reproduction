"""Realized-expenditure selection diagnostics, without new generations or labels."""
import json,os,random,statistics
import analyze
from core import bounds
ROOT=analyze.OUT;OUT=ROOT/'single-case-census-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID');assert json.loads((OUT/'summary.json').read_text())['complete']
    plan=json.loads((ROOT/'plan.remote.json').read_text());sources=plan['sources'];bank={}
    for t in plan['tasks']:
        d=json.loads((OUT/'decisions'/(t['task_id']+'.json')).read_text());rr={r['id'] for r in t['public']['references']};lo={r for r,v in d['values'].items() if v is True};up=lo|{r for r,v in d['values'].items() if v is None};bank[t['task_id']]=(lo,up)
    candidates=sorted({s['identity']['candidate'] for s in sources.values() if s['stage']=='initial'});families={f:[c for c in candidates if c.startswith(f+':')] for f in ['qwen','mistral']};rows=[];costs=[]
    for fold,issue in enumerate(sorted(plan['references'])):
        cell=next(c for c in plan['generation']['cells'] if c['fold']==fold and c['selector']=='complementary');refs={r['id'] for r in plan['references'][issue]['references']}
        def roster(xs):return [sources[analyze.key('initial',issue,c)] for c in xs]
        def tokens(xs):return (sum(s['input_tokens'] for s in xs),sum(s['output_tokens'] for s in xs))
        selected=roster(cell['candidate_ids']);target=tokens(selected);rng=random.Random(20263119+fold);draws=[]
        for _ in range(200):
            r=roster(rng.sample(families['qwen'],5)+rng.sample(families['mistral'],5));tok=tokens(r)
            lo,hi=bounds(bank,[[s['task_id'] for s in selected],[s['task_id'] for s in r]],refs,lambda a,b:a-b)
            draws.append({'input':tok[0],'output':tok[1],'lower_pp':100*lo/len(refs),'upper_pp':100*hi/len(refs)})
        for tolerance in [.05,.10,.20]:
            eligible=[r for r in draws if abs(r['input']/target[0]-1)<=tolerance and abs(r['output']/target[1]-1)<=tolerance]
            rows.append({'fold':fold,'input_and_output_tolerance':tolerance,'eligible_of_200':len(eligible),
                'selected_minus_random_lower_pp':statistics.mean(r['lower_pp'] for r in eligible) if eligible else None,
                'selected_minus_random_upper_pp':statistics.mean(r['upper_pp'] for r in eligible) if eligible else None})
        for selector in ['random','top_individual','complementary']:
            c=next(c for c in plan['generation']['cells'] if c['fold']==fold and c['selector']==selector);tt=tokens(roster(c['candidate_ids']));costs.append({'fold':fold,'selector':selector,'initial_input_tokens':tt[0],'initial_output_tokens':tt[1]})
    result={'cost_matched_random_diagnostics':rows,'initial_costs':costs,'tolerance_grid':[.05,.10,.20],
        'interpretation':['All 200 balanced draws and all tolerance values are reported; no outcome-based choice of tolerance. These are dependent resamples of the same bank.',
        'Controls realized initial generation tokens at fixed k and family balance, not screening cost or a causal direct effect. Screening remains separately charged.',
        'Tokens across families are not equal FLOPs or dollars. No efficiency claim without the relevant comparator.']}
    (OUT/'expenditure-diagnostics.json').write_text(json.dumps(result,indent=2));print(json.dumps({'cost_matched_rows':len(rows)}))


if __name__=='__main__':main()

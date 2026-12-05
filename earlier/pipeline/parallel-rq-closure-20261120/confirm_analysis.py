"""Question-cluster inference from paired aggregate contrast bounds, not agent replicates."""
from study_prompts import prompt as _prompt
import argparse,json,math,pathlib,random,statistics


def quantile(values,p):
    ss=sorted(values);x=(len(ss)-1)*p;lo=int(x);hi=min(lo+1,len(ss)-1);return ss[lo]+(ss[hi]-ss[lo])*(x-lo)


def question_estimates(records,question_ids,seeds,contrasts):
    assert len(question_ids)==len(set(question_ids)) and len(seeds)==len(set(seeds))
    indexed={}
    for row in records:
        key=row['question_id'],row['seed'],row['contrast'];assert key not in indexed
        assert row['lower']<=row['upper'] and row['reference_count']>0;indexed[key]=row
    expected={(q,s,c) for q in question_ids for s in seeds for c in contrasts};assert set(indexed)==expected,'Missing or extra paired aggregate cells'
    out=[]
    for q in question_ids:
        ns={indexed[q,s,c]['reference_count'] for s in seeds for c in contrasts};assert len(ns)==1
        reference_count=next(iter(ns))
        for c in contrasts:
            out.append({'question_id':q,'contrast':c,'lower':statistics.mean(indexed[q,s,c]['lower'] for s in seeds),'upper':statistics.mean(indexed[q,s,c]['upper'] for s in seeds),'reference_count':reference_count})
    return out


def analyze(records,question_ids,seeds,contrasts,bootstrap=10000,seed=202611201020,clusters=None):
    rows=question_estimates(records,question_ids,seeds,contrasts);by={(r['question_id'],r['contrast']):r for r in rows}
    rng=random.Random(seed)
    if clusters is None:groups=[[i] for i in range(len(question_ids))]
    else:
        assert set(clusters)==set(question_ids);names=sorted(set(clusters.values()));groups=[[i for i,q in enumerate(question_ids) if clusters[q]==name] for name in names]
    draws=[[i for group in rng.choices(groups,k=len(groups)) for i in group] for _ in range(bootstrap)]
    anchor=statistics.mean(1/by[q,contrasts[0]]['reference_count'] for q in question_ids);result=[]
    for c in contrasts:
        low=[by[q,c]['lower'] for q in question_ids];high=[by[q,c]['upper'] for q in question_ids]
        bootlo=[statistics.mean(low[i] for i in ds) for ds in draws];boothi=[statistics.mean(high[i] for i in ds) for ds in draws]
        lo,hi=quantile(bootlo,.025),quantile(boothi,.975)
        result.append({'contrast':c,'mean_lower':statistics.mean(low),'mean_upper':statistics.mean(high),'interval_lower':lo,'interval_upper':hi,'positive_beyond_zero':lo>0,'above_one_reference_anchor':lo>anchor,'precision_anchor_met':(hi-lo)/2<=anchor,'question_estimates':[by[q,c] for q in question_ids]})
    return {'contrasts':result,'questions':len(question_ids),'resampling_units':len(groups),'seeds_per_question':len(seeds),'one_reference_anchor':anchor,
        'joint_primary_positive':all(r['positive_beyond_zero'] for r in result),'joint_primary_above_anchor':all(r['above_one_reference_anchor'] for r in result),
        'interpretation':_prompt('parallel-rq-closure-20261120', 'confirm_analysis.40.25')}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();d=json.loads(a.input.read_text())
    assert d['measurement_release_verified'] and d['contract_sha256']==d['frozen_contract_sha256']
    assert len(d['question_ids'])==55 and d['seeds']==[0,1,2]
    a.output.write_text(json.dumps(analyze(d['records'],d['question_ids'],d['seeds'],d['primary_contrasts']),indent=2))

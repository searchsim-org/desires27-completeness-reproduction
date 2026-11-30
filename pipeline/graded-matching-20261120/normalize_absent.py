"""Deterministic negative-only enum normalization; no API calls or positive promotion."""
import collections,json,os,statistics
import run,rubric,analyze_results
OLD=run.OUT;SRC=OLD/'format-recovery-v1';DEST=SRC/'negative-alias-v1'


def normalize(raw,source,n):
    if not run.raw_ok(raw):return None
    try:
        d=rubric.obj(raw['text']);assert d['v']=='A' and d['w'] is None and len(d['r'])==n
        assert all(type(i) is int and v in ['A','M','C'] for i,v in d['r']) and sorted(i for i,v in d['r'])==list(range(n)) and any(v=='A' for i,v in d['r'])
        d['r']=[[i,'M' if v=='A' else v] for i,v in d['r']];v=rubric.grade_result(json.dumps(d),source,n);assert v['valid'] and v['grade']=='A';return dict(v,negative_enum_normalized=True)
    except (ValueError,KeyError,TypeError,AssertionError):return None


def main():
    assert os.environ.get('SLURM_JOB_ID') and not DEST.exists();DEST.mkdir()
    p=json.loads((OLD/'plan.remote.json').read_text());m=json.loads((SRC/'measurement.remote.json').read_text());maps=json.loads((OLD/'maps.remote.json').read_text());ma=json.loads((SRC/'map-audits.remote.json').read_text());controls=json.loads((SRC/'controls.json').read_text());counts=collections.Counter()
    for t in p['tasks']:
        if not maps[t['map_id']]['valid']:continue
        n=len(maps[t['map_id']]['map']['required']);qid=run.digest(['grade',t['id']])
        for judge,prefix in [('deepseek','d-'),('sonnet','a-')]:
            old=m[judge].get(t['id']);fp=OLD/'raw.remote'/(prefix+qid+'.json')
            if old is None or old['valid'] or not fp.exists():continue
            raw=json.loads(fp.read_text());raw.setdefault('state','completed' if judge=='deepseek' else 'measured');z=normalize(raw,t['source'],n)
            if z is not None:m[judge][t['id']]=z;counts[judge]+=1
    for c in p['controls']:
        qid=run.digest(['control',c['id']])
        for judge,prefix in [('deepseek','d-'),('sonnet','a-')]:
            old=next(a for a in controls if a['name']==c['name'] and a['judge']==judge)
            if old['observed']!='U':continue
            raw=json.loads((OLD/'raw.remote'/(prefix+qid+'.json')).read_text());raw.setdefault('state','completed' if judge=='deepseek' else 'measured');z=normalize(raw,c['source'],1)
            if z is not None:old.update(observed='A',negative_enum_normalized=True);old['pass']=c['expected']=='A';counts['control_'+judge]+=1
    for name in ['plan.remote.json','maps.remote.json','allocation.json','freeze.json']:(DEST/name).symlink_to(OLD/name)
    (DEST/'map-audits.remote.json').symlink_to(SRC/'map-audits.remote.json')
    run.save(DEST/'measurement.remote.json',m);run.save(DEST/'controls.json',controls)
    summary=json.loads((SRC/'summary.json').read_text());summary.update(controls_passed=sum(c['pass'] for c in controls),negative_enum_normalized=dict(counts));run.save(DEST/'summary.json',summary)
    analyze_results.OUT=DEST;analyze_results.main()
    valid_by_fold={fold:{r['reference_id'] for r in p['references'] if r['fold']==fold and maps[r['id']]['valid'] and not maps[r['id']]['unresolved'] and (r['id'] not in ma or ma[r['id']]['valid'])} for fold in range(5)}
    bycell={(t['fold'],t['reference_id'],t['selector'],t['condition']):t['id'] for t in p['tasks']};sets={}
    for t in p['tasks']:
        g=m['deepseek'][t['id']]['grade'];vv={g} if g!='U' else {'F','P','A'}
        if t['id'] in m['sonnet']:
            v=m['sonnet'][t['id']]['grade'];vv={'F','P','A'} if g=='U' or v=='U' else {g,v}
        sets[t['id']]=vv
    conditional=[];coverage=[]
    for metric in ['full','substantive']:
        for sel in ['complementary','top_individual','random']:
            for cond in ['ordinary','private']:
                rows=[]
                for fold,rr in valid_by_fold.items():
                    vs=[analyze_results.linear_bounds(sets,[(bycell[fold,rid,sel,cond],1)],metric) for rid in rr]
                    rows.append({'fold':fold,'references':len(rr),'lower':statistics.mean(x[0] for x in vs),'upper':statistics.mean(x[1] for x in vs)})
                coverage.append({'metric':metric,'selector':sel,'condition':cond,'lower':statistics.mean(x['lower'] for x in rows),'upper':statistics.mean(x['upper'] for x in rows),'folds':rows})
        for comparator in ['top_individual','random']:
            for contrast in ['ordinary','private','interaction']:
                rows=[]
                for fold,rr in valid_by_fold.items():
                    vs=[]
                    for rid in rr:
                        cond='ordinary' if contrast=='interaction' else contrast;terms=[(bycell[fold,rid,'complementary',cond],1),(bycell[fold,rid,comparator,cond],-1)]
                        if contrast=='interaction':terms += [(bycell[fold,rid,'complementary','private'],-1),(bycell[fold,rid,comparator,'private'],1)]
                        vs.append(analyze_results.linear_bounds(sets,terms,metric))
                    rows.append({'fold':fold,'references':len(rr),'lower_pp':100*statistics.mean(x[0] for x in vs),'upper_pp':100*statistics.mean(x[1] for x in vs)})
                conditional.append({'metric':metric,'comparator':comparator,'contrast':contrast,'lower_pp':statistics.mean(x['lower_pp'] for x in rows),'upper_pp':statistics.mean(x['upper_pp'] for x in rows),'folds':rows})
    run.save(DEST/'conditional-report.json',{'comparisons':conditional,'coverage':coverage,'reference_counts':{str(k):len(v) for k,v in valid_by_fold.items()},'normalizations':dict(counts),'positive_promotions':0,'interpretation':'Conditional on the same usable reference maps for every condition. Not full-population recall. Original records preserved; only already-negative global grades normalized.'})
    print(json.dumps({'normalizations':dict(counts),'reference_counts':{str(k):len(v) for k,v in valid_by_fold.items()}}))


if __name__=='__main__':main()

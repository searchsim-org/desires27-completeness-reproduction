"""Provisional development selection with all fixed candidates and missing-label bounds."""
import collections,hashlib,json,os,pathlib,random,statistics
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')

def score(roster,coverage,issues,denominators):
    return statistics.mean(len(set().union(*(coverage[c][q] for c in roster)))/denominators[q] for q in issues)

def select(candidates,coverage,issues,denominators,mode,k=10,quota=5):
    chosen=[];counts=collections.Counter()
    for _ in range(k):
        eligible=[c for c in candidates if c not in chosen and counts[c.split(':')[0]]<quota]
        if not eligible:raise ValueError('Insufficient candidates for family quotas')
        def value(c):
            if mode=='complementary':return score(chosen+[c],coverage,issues,denominators)-score(chosen,coverage,issues,denominators)
            if mode=='top_individual':return score([c],coverage,issues,denominators)
            raise ValueError('Unknown selector')
        winner=min(eligible,key=lambda c:(-value(c),c));chosen.append(winner);counts[winner.split(':')[0]]+=1
    return chosen

def main():
    assert os.environ.get('SLURM_JOB_ID')
    base=ROOT/'interview-measurement-v1/recovered-v1';plan=json.loads((base/'plan.json').read_text());packets=json.loads((base/'packets.remote.json').read_text())
    candidates=sorted({p['private']['candidate_id'] for p in packets});issues=sorted({p['private']['issue'] for p in packets})
    assert len(candidates)==32 and len(issues)==5 and len(packets)==160
    counts=collections.Counter((p['private']['candidate_id'],p['private']['issue']) for p in packets);assert set(counts.values())=={1}
    denominators={};cov={};measured={}
    judges=plan['judges']
    for judge in judges:
        low={c:{} for c in candidates};high={c:{} for c in candidates};valid=0;unknown=0
        for packet in packets:
            c=packet['private']['candidate_id'];q=packet['private']['issue'];refs={r['id'] for r in packet['public']['references']}
            if q in denominators:assert denominators[q]==len(refs)
            denominators[q]=len(refs);f=base/judge/(packet['packet_id']+'.json');rs={}
            if f.exists():
                o=json.loads(f.read_text())
                if o['state'] in ['complete','partial']:
                    rs={r['id']:r for r in o['decisions']};assert len(rs)==len(o['decisions']) and set(rs)<=refs
                    if set(rs)==refs:valid+=1
            known={r for r,v in rs.items() if v['full']};unresolved=(refs-set(rs))|{r for r,v in rs.items() if v['unresolved']}
            low[c][q]=known;high[c][q]=known|unresolved;unknown+=len(unresolved)
        cov[judge]=(low,high);measured[judge]={'complete_packets':valid,'expected_packets':160,'unresolved_decisions':unknown}
    a,b=judges
    bothlow={c:{q:cov[a][0][c][q]&cov[b][0][c][q] for q in issues} for c in candidates}
    bothhigh={c:{q:cov[a][1][c][q]&cov[b][1][c][q] for q in issues} for c in candidates}
    cov['both_primary']=(bothlow,bothhigh)
    fixed={'version':'development-ranking-v1','rule':'Equal issue weights, position references only, quota five per family, lexical ties',
        'folds':'leave one of five development questions out; no reserved topics','selector_modes':['complementary','top_individual','random'],
        'ranking_scenarios':'Each judge and primary intersection, using lower and upper assignment scenarios. Upper scenario is not an error or truth bound.',
        'random_draws_per_fold':200,'seed':20261118,'no_confirmatory_roster':True,
        'code_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
    frozen=base/'ranking-freeze.json'
    if frozen.exists():assert json.loads(frozen.read_text())==fixed
    else:
        with frozen.open('x') as f:json.dump(fixed,f,indent=2)
    rows=[];rosters=[]
    for fold,heldout in enumerate(issues):
        train=[q for q in issues if q!=heldout];rng=random.Random(20261118+fold)
        families={f:[c for c in candidates if c.startswith(f+':')] for f in ['mistral','qwen']}
        random_rosters=[rng.sample(families['mistral'],5)+rng.sample(families['qwen'],5) for _ in range(200)]
        for channel,(low,high) in cov.items():
            for scenario,bank in [('known_full',low),('possible_full',high)]:
                selected={mode:select(candidates,bank,train,denominators,mode) for mode in ['complementary','top_individual']}
                for mode,roster in selected.items():
                    rosters.append({'fold':fold,'channel':channel,'scenario':scenario,'selector':mode,'candidate_ids':roster})
                    rows.append({'fold':fold,'channel':channel,'scenario':scenario,'selector':mode,
                      'training_recall':score(roster,bank,train,denominators),
                      'heldout_lower':score(roster,low,[heldout],denominators),'heldout_upper':score(roster,high,[heldout],denominators)})
                rows.append({'fold':fold,'channel':channel,'scenario':scenario,'selector':'random_mean_200',
                  'training_recall':statistics.mean(score(r,bank,train,denominators) for r in random_rosters),
                  'heldout_lower':statistics.mean(score(r,low,[heldout],denominators) for r in random_rosters),
                  'heldout_upper':statistics.mean(score(r,high,[heldout],denominators) for r in random_rosters)})
    stability=[]
    for mode in ['complementary','top_individual']:
      for fold in range(5):
        rs=[set(r['candidate_ids']) for r in rosters if r['selector']==mode and r['fold']==fold]
        overlaps=[len(x&y)/len(x|y) for i,x in enumerate(rs) for y in rs[:i]]
        stability.append({'fold':fold,'selector':mode,'measurement_scenario_mean_jaccard':statistics.mean(overlaps)})
    contrasts=[]
    for channel in cov:
      for scenario in ['known_full','possible_full']:
       for comparator in ['random_mean_200','top_individual']:
        diffs=[]
        for fold in range(5):
          aa=next(r for r in rows if (r['fold'],r['channel'],r['scenario'],r['selector'])==(fold,channel,scenario,'complementary'))
          bb=next(r for r in rows if (r['fold'],r['channel'],r['scenario'],r['selector'])==(fold,channel,scenario,comparator))
          diffs.append({'fold':fold,'lower_pp':100*(aa['heldout_lower']-bb['heldout_upper']),'upper_pp':100*(aa['heldout_upper']-bb['heldout_lower'])})
        contrasts.append({'channel':channel,'scenario':scenario,'comparator':comparator,'folds':diffs,
          'mean_lower_pp':statistics.mean(d['lower_pp'] for d in diffs),'mean_upper_pp':statistics.mean(d['upper_pp'] for d in diffs)})
    # Matched role sets isolate supply from differing occupational mixtures.
    family_supply=[]
    role_ids=sorted({c.split(':',1)[1] for c in candidates})
    assert len(role_ids)==16
    for fold,q in enumerate(issues):
      rng=random.Random(20261118+1000+fold);draws=[]
      for _ in range(200):
        roles=rng.sample(role_ids,10);a_roles=set(rng.sample(roles,5))
        draws.append({'mistral_only':['mistral:'+r for r in roles],
          'qwen_only':['qwen:'+r for r in roles],
          'mixed':['mistral:'+r if r in a_roles else 'qwen:'+r for r in roles]})
      for channel,(low,high) in cov.items():
        for population in ['mistral_only','qwen_only','mixed']:
          family_supply.append({'fold':fold,'channel':channel,'population':population,'draws':200,
            'lower_recall':statistics.mean(score(d[population],low,[q],denominators) for d in draws),
            'upper_recall':statistics.mean(score(d[population],high,[q],denominators) for d in draws)})
    report={'measured':measured,'rows':rows,'contrasts':contrasts,'rosters':rosters,'stability':stability,'family_supply':family_supply,
      'interpretation':['Provisional automated development analysis. No human accuracy or validation claim.','Intervals assign unresolved labels; they do not bound semantic error.','Five dependent development folds; no confirmatory significance or selected test roster.','Interview selection responses evaluated here; transfer to fresh initial answers must be tested separately.','All 32 candidates and all five questions retained even when labels missing.']}
    (base/'ranking-aggregate.json').write_text(json.dumps(report,indent=2));print(json.dumps({'measured':measured,'comparisons':len(contrasts)}))
if __name__=='__main__':main()

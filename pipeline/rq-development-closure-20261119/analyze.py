"""Fixed RQ-level development comparisons from traceable individual incidence."""
from study_prompts import prompt as _prompt
import collections, hashlib, json, math, os, pathlib, random, statistics
from core import bounds, union
BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
OUT = BASE / 'rq-development-closure-v1'


def digest(o): return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()
def key(stage, issue, candidate=None, selector=None, condition=None):
    return digest(dict(stage=stage, issue=issue, candidate=candidate, selector=selector, condition=condition))


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan = json.loads((OUT / 'plan.remote.json').read_text()); refs = plan['references']; sources = plan['sources']
    bank = {}; task_data = {}; resolution = collections.Counter()
    for task in plan['tasks']:
        tid = task['task_id']; p = OUT / 'decisions' / (tid + '.json'); ids = {r['id'] for r in task['public']['references']}
        d = json.loads(p.read_text()) if p.exists() else {'values': {}, 'state': 'unattempted'}; task_data[tid] = d
        low = {r for r, v in d['values'].items() if v is True}; unknown = (ids - set(d['values'])) | {r for r, v in d['values'].items() if v is None}
        bank[tid] = (low, low | unknown); resolution[d['state']] += 1
    def event(k): return sources[k]['task_id']
    def initial(issue, cid): return event(key('initial', issue, cid))
    def update(issue, cid, selector, cond): return event(key('update', issue, cid, None if cond == 'private' else selector, cond))
    def final(issue, selector, cond): return event(key('final', issue, selector=selector, condition=cond))
    coverage = []; flows = []; comparisons = []; echoes = []; singletons = []; redundancy = []
    cells = plan['generation']['cells']; cell_groups = {}
    for cell in cells:
        issue, fold, selector = cell['issue'], cell['fold'], cell['selector']; rr = {r['id'] for r in refs[issue]['references']}; n = len(rr)
        I = [initial(issue, cid) for cid in cell['candidate_ids']]; groups = {'initial': I}
        for cond in ['private', 'ordinary', 'facilitated']:
            U = [update(issue, cid, selector, cond) for cid in cell['candidate_ids']]; F = [final(issue, selector, cond)]
            groups['update_' + cond] = U; groups['public_' + cond] = I + U; groups['readout_' + cond] = F
            fs = {'update_new': lambda i, u, f: (1-i)*u, 'update_initial_lost': lambda i,u,f:i*(1-u),
                  'readout_initial_retained':lambda i,u,f:i*f, 'readout_initial_lost':lambda i,u,f:i*(1-f),
                  'public_new_retained':lambda i,u,f:(1-i)*u*f, 'public_new_dropped':lambda i,u,f:(1-i)*u*(1-f),
                  'readout_only':lambda i,u,f:(1-i)*(1-u)*f, 'update_to_readout_lost':lambda i,u,f:u*(1-f)}
            row = {'fold':fold,'selector':selector,'condition':cond,'reference_count':n}
            for name, fn in fs.items(): row[name+'_lower'],row[name+'_upper'] = bounds(bank,[I,U,F],rr,fn)
            flows.append(row)
            certain = {r for r in rr if sum(r in bank[t][0] for t in I) == sum(r in bank[t][1] for t in I) == 1}
            us, fs2 = union(bank,U),union(bank,F)
            singletons.append({'fold':fold,'selector':selector,'condition':cond,'certain_initial_singletons':len(certain),
                'update_retained_lower':len(certain&us[0]),'update_retained_upper':len(certain&us[1]),
                'readout_retained_lower':len(certain&fs2[0]),'readout_retained_upper':len(certain&fs2[1])})
            pair_lo = sum(math.comb(sum(r in bank[t][0] for t in U),2) for r in rr)
            pair_hi = sum(math.comb(sum(r in bank[t][1] for t in U),2) for r in rr)
            redundancy.append({'fold':fold,'selector':selector,'condition':cond,'reference_pair_overlap_lower':pair_lo/(n*math.comb(len(U),2)),
                               'reference_pair_overlap_upper':pair_hi/(n*math.comb(len(U),2))})
        groups['direct']=[final(issue,selector,'direct')];groups['single']=[final(issue,selector,'single')];cell_groups[fold,selector]=groups
        for stage, g in groups.items():
            a,b = union(bank,g);coverage.append({'fold':fold,'selector':selector,'stage':stage,'reference_count':n,'lower':len(a)/n,'upper':len(b)/n})
        for cond, other in [('ordinary','private'),('facilitated','private'),('facilitated','ordinary')]:
            for stage in ['update','public','readout']:
                lo,hi=bounds(bank,[groups[stage+'_'+cond],groups[stage+'_'+other]],rr,lambda a,b:a-b)
                comparisons.append({'fold':fold,'selector':selector,'comparison':stage+'_'+cond+'_minus_'+other,'lower_pp':100*lo/n,'upper_pp':100*hi/n})
            for mode,fn in [('initial_retention',lambda i,a,b:i*(a-b)),('initially_absent',lambda i,a,b:(1-i)*(a-b))]:
                lo,hi=bounds(bank,[I,groups['readout_'+cond],groups['readout_'+other]],rr,fn)
                comparisons.append({'fold':fold,'selector':selector,'comparison':'readout_'+cond+'_minus_'+other+'_'+mode,'lower_pp':100*lo/n,'upper_pp':100*hi/n})
            lo=hi=0
            for ci,cid in enumerate(cell['candidate_ids']):
                own=[I[ci]];peer=I[:ci]+I[ci+1:];a=[update(issue,cid,selector,cond)];b=[update(issue,cid,selector,other)]
                x,y=bounds(bank,[own,peer,a,b],rr,lambda own,peer,a,b:(1-own)*peer*(a-b));lo+=x;hi+=y
            echoes.append({'fold':fold,'selector':selector,'comparison':cond+'_minus_'+other,'excess_peer_initial_reexpression_lower_pp':100*lo/(n*len(I)),
                           'excess_peer_initial_reexpression_upper_pp':100*hi/(n*len(I))})
        for cond in ['private','ordinary','facilitated']:
            for baseline in ['direct','single']:
                lo,hi=bounds(bank,[groups['readout_'+cond],groups[baseline]],rr,lambda a,b:a-b)
                comparisons.append({'fold':fold,'selector':selector,'comparison':'readout_'+cond+'_minus_'+baseline,'lower_pp':100*lo/n,'upper_pp':100*hi/n})
    for fold,issue in enumerate(sorted(refs)):
        rr={r['id'] for r in refs[issue]['references']};n=len(rr)
        for other in ['random','top_individual']:
            for stage in ['initial','update_private','update_ordinary','update_facilitated','readout_private','readout_ordinary','readout_facilitated']:
                lo,hi=bounds(bank,[cell_groups[fold,'complementary'][stage],cell_groups[fold,other][stage]],rr,lambda a,b:a-b)
                comparisons.append({'fold':fold,'selector':'complementary','comparison':'selection_'+stage+'_minus_'+other,'lower_pp':100*lo/n,'upper_pp':100*hi/n})
    summaries=[]
    for selector,comparison in sorted({(r['selector'],r['comparison']) for r in comparisons}):
        rows=[r for r in comparisons if r['selector']==selector and r['comparison']==comparison]
        lo=statistics.mean(r['lower_pp'] for r in rows);hi=statistics.mean(r['upper_pp'] for r in rows)
        summaries.append({'selector':selector,'comparison':comparison,'mean_lower_pp':lo,'mean_upper_pp':hi,
            'positive_issues':sum(r['lower_pp']>0 for r in rows),'negative_issues':sum(r['upper_pp']<0 for r in rows),
            'leave_one_issue_out_lower_min':min(statistics.mean(x['lower_pp'] for x in rows if x['fold']!=r['fold']) for r in rows),
            'leave_one_issue_out_upper_max':max(statistics.mean(x['upper_pp'] for x in rows if x['fold']!=r['fold']) for r in rows),'folds':rows})
    # Nested bank accumulation is descriptive: it cannot establish a causal social effect.
    accumulation=[];families=[];selection_resampling=[];candidates=sorted({s['identity']['candidate'] for s in sources.values() if s['stage']=='initial'})
    for fold,issue in enumerate(sorted(refs)):
        n=len(refs[issue]['references']);rng=random.Random(20261119+fold);values=collections.defaultdict(list)
        pools={'all':candidates,'qwen':[c for c in candidates if c.startswith('qwen:')],'mistral':[c for c in candidates if c.startswith('mistral:')]}
        for _ in range(200):
            for name,pool in pools.items():
                order=rng.sample(pool,len(pool))
                for k in [1,2,5,10,16,32]:
                    if k>len(pool):continue
                    events=[key('initial',issue,c) for c in order[:k]];a,b=union(bank,[event(e) for e in events]);values[name,k].append((len(a)/n,len(b)/n,sum(sources[e]['input_tokens']+sources[e]['output_tokens'] for e in events)))
        for (name,k),vs in values.items():accumulation.append({'fold':fold,'population':name,'k':k,'lower':statistics.mean(v[0] for v in vs),'upper':statistics.mean(v[1] for v in vs),'generation_tokens':statistics.mean(v[2] for v in vs)})
        fv=collections.defaultdict(list);rng=random.Random(20262118+fold)
        for _ in range(200):
            roles=rng.sample(range(16),10);half=set(rng.sample(roles,5))
            rosters={'qwen_only':['qwen:role-'+str(i).zfill(2) for i in roles],'mistral_only':['mistral:role-'+str(i).zfill(2) for i in roles],
                     'mixed':[('qwen' if i in half else 'mistral')+':role-'+str(i).zfill(2) for i in roles]}
            for name,roster in rosters.items():
                a,b=union(bank,[initial(issue,c) for c in roster]);fv[name].append((len(a)/n,len(b)/n))
        for name,vs in fv.items():families.append({'fold':fold,'population':name,'lower':statistics.mean(v[0] for v in vs),'upper':statistics.mean(v[1] for v in vs)})
        rng=random.Random(20263119+fold);ds=[];rr={r['id'] for r in refs[issue]['references']}
        for _ in range(200):
            roster=rng.sample(pools['qwen'],5)+rng.sample(pools['mistral'],5)
            ds.append(bounds(bank,[cell_groups[fold,'complementary']['initial'],[initial(issue,c) for c in roster]],rr,lambda a,b:a-b))
        selection_resampling.append({'fold':fold,'draws':200,'mean_lower_pp':100*statistics.mean(x[0] for x in ds)/n,'mean_upper_pp':100*statistics.mean(x[1] for x in ds)/n})
    # Reference-level omissions and witness counts stay remote; only distributions exported.
    omissions=[]
    for fold,issue in enumerate(sorted(refs)):
        rr={r['id'] for r in refs[issue]['references']};I=[initial(issue,c) for c in candidates];a,b=union(bank,I)
        omissions.append({'fold':fold,'references':len(rr),'never_in_initial_bank_certain':len(rr-b),'never_in_initial_bank_possible':len(rr-a),
                          'single_initial_witness_certain':sum(sum(r in bank[t][0] for t in I)==sum(r in bank[t][1] for t in I)==1 for r in rr)})
    controls=[]
    for t in plan['controls']:
        p=OUT/'decisions'/(t['task_id']+'.json');d=json.loads(p.read_text()) if p.exists() else {'values':{}}
        errors=[rid for rid,v in t['expected'].items() if d['values'].get(rid) is not v]
        controls.append({'case':t['name'],'expected':len(t['expected']),'errors':len(errors)})
    calibration=[]
    prev_inputs=json.loads((BASE/'component-measurement-gate-v2/natural-inputs.remote.json').read_text());prev_meta=json.loads((BASE/'component-measurement-gate-v2/natural-metadata.remote.json').read_text());prev_scores=json.loads((BASE/'primary-only-transport-check-v1/summary.json').read_text())
    bycase={r['case_hash']:r for r in prev_scores['rows']};foldbycase={r['case_hash']:r['fold'] for r in prev_meta}
    for case in prev_inputs:
        issue=sorted(refs)[foldbycase[case['id']]];ref=next(r for r in refs[issue]['references'] if r['text']==case['target'])
        tid=next(t['task_id'] for t in plan['tasks'] if t['issue']==issue and t['public']['source']==case['outputs']['0'])
        value=task_data[tid]['values'].get(ref['id']);old=bycase[case['id']]['votes'];calibration.append({'case_hash':case['id'],'new':value,'previous':old,'agrees_with_both':value is not None and all(value==v for v in old.values())})
    resolution_by_stage={}
    for stage in ['initial','update','final']:
        relevant=[s for s in sources.values() if s['stage']==stage]
        resolution_by_stage[stage]={'sources':len(relevant),'unresolved_decisions':sum(len(bank[s['task_id']][1]-bank[s['task_id']][0]) for s in relevant),
                                    'total_decisions':sum(len(refs[s['identity']['issue']]['references']) for s in relevant),'at_generation_cap':sum(s['at_cap'] for s in relevant)}
    report={'coverage':coverage,'comparisons':summaries,'flows':flows,'peer_reexpression':echoes,'singleton_survival':singletons,'reference_pair_redundancy':redundancy,
        'accumulation':accumulation,'matched_role_family_supply':families,'balanced_random_selection_resampling':selection_resampling,'initial_bank_omissions':omissions,'resolution_by_stage':resolution_by_stage,
        'measurement_task_states':dict(resolution),'controls':controls,'single_case_calibration':calibration,
        'limitations':['Five development questions; dependent agents, overlapping societies and resamples. No confirmatory significance or new-domain claim.',
          _prompt('rq-development-closure-20261119', 'analyze.136.10'),
          'Updates are generated considered positions, not independent hidden belief probes. Re-expression is not necessarily harmful echo.',
          'Final readouts are consolidated Qwen answers, distinct from individual-agent updates and older manuscript private endpoints.',
          'Family-specific names remain confounded with family; calibration-to-fresh transfer also changes elicitation format.',
          'Accumulation is mathematically monotone and not proof of social benefit; this bank does not contain a matched repeated-single-specification sampling experiment.',
          'Unknown-label ranges are not confidence intervals or bounds on semantic truth. One-family bank labels require independent auditing.'],
        'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False}
    (OUT/'rq-report.json').write_text(json.dumps(report,indent=2));print(json.dumps({'comparisons':len(summaries),'controls_with_errors':sum(c['errors']>0 for c in controls),'calibration_agree':sum(c['agrees_with_both'] for c in calibration),'resolution':resolution_by_stage}))


if __name__=='__main__':main()

"""Conditional endpoint sensitivity; saved data only, no API calls."""
import collections, hashlib, json, pathlib, statistics, itertools
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__')
BASE=ROOT/'additional-perspectives-20261105-01'
OUT=ROOT/'four-experiment-plan-20261118'
def read(p):return json.loads(p.read_text())
def main():
    private=read(OUT/'private-pair-map.json')
    labels=read(OUT/'field-recovery-decisions.remote.json')
    ledger=read(ROOT/'frontier-followup-20261117/three-tests-20261118/remote-unit-ledger.json')
    ledger=[r for r in ledger if r['axis']=='position' and r['channel']=='reviewed']
    assert len(ledger)==60
    issues=sorted({r['issue'] for r in ledger})
    refs={}; sizes={}
    for issue in issues:
        p=read(BASE/'subscription-full/match-packets'/(issue+'.json'))
        refs[issue]={g['group_id']:g['index'] for g in p['human_groups'] if g['axis']=='position'}
        sizes[issue]=len(refs[issue])
    scopes=[json.loads(s) for s in (BASE/'prepared/scopes.jsonl').read_text().splitlines()]
    endpoint_scopes={(s['issue'],s['family'],s['seed'],s['condition']):set(s['source_ids']) for s in scopes if s['scope']=='endpoint' and s['round']==2}
    wanted={r['source_id'] for r in private}|set().union(*endpoint_scopes.values());prov={}
    with (BASE/'prepared/source-provenance.jsonl').open() as f:
        for line in f:
            r=json.loads(line)
            if r['source_id'] in wanted:prov[r['source_id']]=r['origins']
    # Each endpoint frame has one source per agent. Verify source cardinality before removal.
    # Identical answers can share a source ID, so count per agent rather than unique texts.
    for r in ledger:
        per_agent=collections.defaultdict(set)
        for sid in endpoint_scopes[r['issue'],r['family'],r['seed'],r['condition']]:
            for o in prov[sid]:
                if o['source_type']=='agent' and o['role']=='endpoint' and o['family']==r['family'] and o['seed']==r['seed'] and o['source_condition']==r['condition']:
                    per_agent[o['agent_id']].add(sid)
        assert set(per_agent)==set(range(10)) and all(len(s)==1 for s in per_agent.values())
    mappings=collections.defaultdict(list); roles=collections.Counter(); pair_counts=collections.Counter()
    for p in private:
        issue=issues[p['issue_index']];target=refs[issue][p['reference_group_id']]
        relevant=[o for o in prov.get(p['source_id'],[]) if o['source_type']=='agent']
        roles.update(set(o['role'] for o in relevant))
        seen=set()
        for o in relevant:
            frame=(issue,o['family'],o['seed'],o['source_condition'])
            if o['role']!='endpoint' or p['source_id'] not in endpoint_scopes.get(frame,set()):continue
            key=frame+(str(o['agent_id']),target)
            if key in seen:continue
            seen.add(key);mappings[key].append(p['id']);pair_counts[o['source_condition']]+=1
    panel_sets={}; baseline={}; altered={}; touched=collections.Counter(); contradictory=collections.Counter()
    for row in ledger:
        frame=(row['issue'],row['family'],row['seed'],row['condition'])
        initial={a:set(v) for a,v in row['final'].items()}
        baseline[frame]=len(set().union(*initial.values()))
        panel_sets[frame,'baseline']=(initial,initial)
        for mode in ['sonnet','deepseek','joint']:
            low={a:set(v) for a,v in initial.items()};high={a:set(v) for a,v in initial.items()}
            for key,ids in mappings.items():
                if key[:4]!=frame:continue
                agent,target=key[4:];votes=[];missing=False
                judges={'sonnet':['claude-sonnet-5-5'],'deepseek':['deepseek-flash'],'joint':list(labels)}[mode]
                for judge in judges:
                    for ident in ids:
                        vote=labels[judge].get(ident,{}).get('source')
                        if vote is None or vote['unresolved']:missing=True
                        else:votes.append(vote['full'])
                lo=bool(votes) and all(votes) and not missing
                hi=any(votes) or missing or not votes
                low[agent].discard(target);high[agent].discard(target)
                if lo:low[agent].add(target)
                if hi:high[agent].add(target)
                if mode=='joint':
                    touched[row['condition']]+=1
                    if votes and len(set(votes))>1:contradictory[row['condition']]+=1
            altered[frame,mode]=(len(set().union(*low.values())),len(set().union(*high.values())))
            panel_sets[frame,mode]=(low,high)
    results=[]
    for mode in ['baseline','sonnet','deepseek','joint']:
        issue_rows=[]
        for issue in issues:
            bounds=[]
            for family in ['mistral','qwen']:
                for seed in [27,28,29]:
                    d=(issue,family,seed,'deliberation');p=(issue,family,seed,'private_continuation')
                    if mode=='baseline':dl=dh=baseline[d];pl=ph=baseline[p]
                    else:dl,dh=altered[d,mode];pl,ph=altered[p,mode]
                    bounds.append((100*(dl-ph)/sizes[issue],100*(dh-pl)/sizes[issue]))
            issue_rows.append({'issue_index':issues.index(issue),'lower_delta_pp':statistics.mean(x[0] for x in bounds),'upper_delta_pp':statistics.mean(x[1] for x in bounds)})
        results.append({'mode':mode,'lower_mean_delta_pp':statistics.mean(x['lower_delta_pp'] for x in issue_rows),'upper_mean_delta_pp':statistics.mean(x['upper_delta_pp'] for x in issue_rows),'issues':issue_rows})
    panel_results=[]
    for size in [1,2,5,10]:
        combinations=list(itertools.combinations([str(i) for i in range(10)],size))
        for mode in ['baseline','joint']:
            byissue=[]
            for issue in issues:
                lows=[];highs=[]
                for family in ['mistral','qwen']:
                    for seed in [27,28,29]:
                        dl,dh=panel_sets[(issue,family,seed,'deliberation'),mode]
                        pl,ph=panel_sets[(issue,family,seed,'private_continuation'),mode]
                        for ids in combinations:
                            lows.append(100*(len(set().union(*(dl[i] for i in ids)))-len(set().union(*(ph[i] for i in ids))))/sizes[issue])
                            highs.append(100*(len(set().union(*(dh[i] for i in ids)))-len(set().union(*(pl[i] for i in ids))))/sizes[issue])
                byissue.append({'issue_index':issues.index(issue),'lower':statistics.mean(lows),'upper':statistics.mean(highs)})
            panel_results.append({'readout_size':size,'mode':mode,'subsets_per_frame':len(combinations),'lower_delta_pp':statistics.mean(x['lower'] for x in byissue),'upper_delta_pp':statistics.mean(x['upper'] for x in byissue),'by_issue':byissue})
    report={'analysis':'discussion minus private endpoint position coverage; five development issues; N=10',
            'interpretation':'Conditional replacement sensitivity on audited source/reference cells only. All unaudited matches held fixed. Not confidence intervals or global error bounds; not a new validated completeness estimate.',
            'source_scoring_is_different_from_atom_union':True,'bounds_allow_adversarial_assignments_for_missing_or_disputed_audited_cells':True,
            'audit_pairs':300,'pair_role_counts_nonexclusive':dict(roles),'endpoint_pair_memberships':dict(pair_counts),
            'distinct_endpoint_agent_reference_cells':dict(touched),'disputed_endpoint_cells':dict(contradictory),
            'results':results,'readout_subsets':panel_results,'readout_interpretation':'All subsets of existing N10 endpoints; not independently generated N1/N2/N5 societies, and not an error-rate estimate.','new_API_calls':0,'untouched_issues_read':False,'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
    with (OUT/'readout-size-sensitivity.json').open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({'readout_subsets':[{k:v for k,v in r.items() if k!='by_issue'} for r in panel_results]},indent=2))
if __name__=='__main__':main()

"""Close bounded audit milestones using saved judgments and provenance only."""
from study_prompts import prompt as _prompt
import collections,hashlib,itertools,json,pathlib,statistics,sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__');OUT=ROOT/'four-experiment-plan-20261118'
def load(p):return json.loads(p.read_text())
def save(name,x):
    with (OUT/name).open('x') as f:json.dump(x,f,indent=2)
def main():
    private=load(OUT/'private-pair-map.json');source=load(OUT/'field-recovery-decisions.remote.json');repair=OUT/'unit-transport-repair-v1'
    deep={}
    for f in repair.glob('[0-9]*.json'):
        for r in load(f)['decisions']:deep[r['id']]=r
    sonnet=source['claude-sonnet-5-5'];counts=collections.Counter();strata=collections.defaultdict(collections.Counter)
    for p in private:
        ident=p['id'];a=sonnet.get(ident,{}).get('unit');b=deep.get(ident);c=strata[p['stratum']]
        if a is None or b is None:counts['missing']+=1;c['missing']+=1;continue
        state='unclear' if a['unresolved'] or b['unresolved'] else ('agree' if a['full']==b['full'] else 'disagree')
        counts[state]+=1;c[state]+=1
        for judge,r in [('sonnet',a),('deepseek',b)]:c[judge+'_full']+=int(r['full'])
    controls={}
    for kind in ['empty','content_free','wrong_issue']:
        ids=[r['id'] for r in load(OUT/'audit-controls.remote.json') if r['kind']==kind];rows=[deep[i] for i in ids if i in deep]
        controls[kind]={'expected':5,'valid':len(rows),'full':sum(r['full'] for r in rows),'unclear':sum(r['unresolved'] for r in rows)}
    summary={'research_pairs':300,'unit_comparison':dict(counts),'strata':[{'stratum':k,**v} for k,v in strata.items()],
             'deepseek_controls':controls,'repair_run':load(repair/'summary.json'),'meaning':'Automated agreement after isolated-source transport repair; not accuracy. One pass, missing retained.'}
    save('unit-transport-comparison.json',summary)
    # Exact accounting decomposition, not a causal mechanism test.
    ledger=load(ROOT/'frontier-followup-20261117/three-tests-20261118/remote-unit-ledger.json')
    rows=[r for r in ledger if r['axis']=='position' and r['channel']=='reviewed'];issues=sorted({r['issue'] for r in rows});stats=[]
    for issue in issues:
        packet=load(ROOT/'additional-perspectives-20261105-01/subscription-full/match-packets'/(issue+'.json'))
        n=sum(g['axis']=='position' for g in packet['human_groups']);sides={}
        for condition in ['private_continuation','deliberation']:
            frames=[]
            for r in rows:
                if r['issue']!=issue or r['condition']!=condition:continue
                sets=[set(v) for v in r['final'].values()];total=sum(map(len,sets));unique=len(set().union(*sets));excess=total-unique
                frames.append({'mean_individual_recall_pp':100*total/(10*n),'society_recall_pp':100*unique/n,'excess_occurrence_pp':100*excess/n})
            sides[condition]={k:statistics.mean(r[k] for r in frames) for k in frames[0]}
        delta={k:sides['deliberation'][k]-sides['private_continuation'][k] for k in sides['deliberation']}
        assert abs(delta['society_recall_pp']-(10*delta['mean_individual_recall_pp']-delta['excess_occurrence_pp']))<1e-9
        stats.append({'issue_index':issues.index(issue),'conditions':sides,'delta':delta})
    decomposition={'by_issue':stats,'mean_delta':{k:statistics.mean(r['delta'][k] for r in stats) for k in stats[0]['delta']},'interpretation':_prompt('four-experiment-plan-20261118', 'finish_milestones.42.143')}
    save('overlap-decomposition.json',decomposition)
    # Prepare deterministic participant-disjoint halves before reference construction.
    prep=ROOT/'full-rq-execution-20261105-v1/reference-construction/prepared';path=prep/'participant-records.jsonl'
    groups=collections.defaultdict(dict)
    for line in path.read_text().splitlines():
        r=json.loads(line);q=r['issue_sha256'];u=r['user_hash'];assert u not in groups[q];groups[q][u]=r['participant_record_id']
    assert len(groups)==55
    assignments=[];metadata=[]
    for q,people in sorted(groups.items()):
        metadata.append({'issue_index':len(metadata),'participants':len(people),'reference_half':len(people)//2,'evaluation_half':len(people)-len(people)//2})
        for split in range(200):
            ordered=sorted(people,key=lambda u:hashlib.sha256(('human-split-v1|20261119|'+q+'|'+str(split)+'|'+u).encode()).hexdigest())
            cut=len(ordered)//2;left=ordered[:cut];right=ordered[cut:];assert not set(left)&set(right)
            assignments.append({'issue':q,'split':split,'reference_participant_records':[people[u] for u in left],'evaluation_participant_records':[people[u] for u in right]})
    save('human-split-assignments.remote.json',assignments)
    plan={'issues':55,'participant_records':sum(len(p) for p in groups.values()),'splits_per_issue':200,'metadata':metadata,
          'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'assignment_sha256':hashlib.sha256((OUT/'human-split-assignments.remote.json').read_bytes()).hexdigest(),
          'reference_construction':_prompt('four-experiment-plan-20261118', 'finish_milestones.60.35'),
          'repetition':'Repeated splits are dependent, not additional issues. 200 assignments prepared; construction and scoring cost must be assessed before execution.',
          'outcome_text_read':False,'semantic_reference_created':False,'panel_scores_computed':False,'human_equivalent_size_computed':False}
    save('human-split-preparation.json',plan)
    costs=load(ROOT/'frontier-followup-20261117/pilot-budget.json')['providers'];save('budget-after-five-milestones.json',costs)
    print(json.dumps({'unit':summary,'overlap_mean_delta':decomposition['mean_delta'],'human_split_issues':55,'participant_records':plan['participant_records'],'budget':costs},indent=2))
if __name__=='__main__':main()

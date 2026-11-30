"""Remote existing-label flow analysis and conditional human-panel comparison."""
import collections, hashlib, json, os, pathlib, random, statistics, sys
D = pathlib.Path('__COMPLETENESS_ARCHIVE__')
BASE = D / 'additional-perspectives-20261105-01'
OUT = D / 'frontier-followup-20261117/three-tests-20261118'
sys.path.insert(0, str(BASE))

def load(p): return json.loads(p.read_text())
def lines(p): return [json.loads(s) for s in p.read_text().splitlines()]
def union(xs): return set().union(*xs)
def mean(xs):
    xs=list(xs); return statistics.mean(xs) if xs else None
def write(name, obj):
    p=OUT/name
    with p.open('x') as f: json.dump(obj,f,indent=2)

def main():
    assert os.environ.get('SLURM_JOB_ID'), 'Remote allocation required'
    OUT.mkdir(exist_ok=True)
    write('analysis-freeze.json', {'version':1, 'splits':200, 'seed':20261118,
        'scope':'five development issues; existing N10 labels only; no reserved issues',
        'human_estimand':'participant-disjoint evaluation conditional on globally constructed vocabulary; not independently reconstructed split references',
        'human_assignment':'catalogue atom membership; agent assignment from existing matching labels; assignment asymmetry remains',
        'channels':['a','b','original_both','reviewed','possible'],
        'primary_axis':'position','secondary_axis':'consideration',
        'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        'grouping':'agent_id integer division by five, as in original peers_for protocol',
        'inference':'issue-level descriptive means; split quantiles are not generalization confidence intervals'})
    from reviewed_expression import load_reviewed_data, selected_hits
    packets, originals, selected, _ = load_reviewed_data(BASE)
    prov={r['source_id']:r['origins'] for r in lines(BASE/'prepared/source-provenance.jsonl')}
    scopes=lines(BASE/'prepared/scopes.jsonl')
    channels=['a','b','original_both','reviewed','possible']
    flows=[]; survival=[]; paired=[]; human=[]; audits=[]; raw=[]
    for issue_index,packet in enumerate(sorted(packets,key=lambda p:p['issue_sha256'])):
      issue=packet['issue_sha256']; groups=packet['human_groups']
      catalogue=load(BASE/'subscription-full/catalogue-packets'/(issue+'.json'))
      atomsource={a['atom_id']:a['source_id'] for a in catalogue['atoms']}
      participants=collections.defaultdict(set); missing=[]
      for g in groups:
        for aid in g['member_atom_ids']:
          sid=atomsource.get(aid)
          owners=[o['user_hash'] for o in prov.get(sid,[]) if o['source_type']=='participant']
          if not owners: missing.append(aid)
          for owner in owners: participants[owner].add(g['index'])
      # Include participants whose extracted responses contribute no catalogue unit.
      human_sources={r['source_id'] for r in packet['participant_texts']}
      for sid in human_sources:
        for o in prov.get(sid,[]):
          if o['source_type']=='participant': participants[o['user_hash']]
      audits.append({'issue_index':issue_index,'participants':len(participants),
        'human_texts':len(human_sources),'reference_groups':len(groups),
        'unmapped_member_atoms':len(missing),
        'texts_shared_by_multiple_people':sum(len({o['user_hash'] for o in prov.get(s,[]) if o['source_type']=='participant'})>1 for s in human_sources),
        'participants_with_multiple_texts':sum(sum(any(o['source_type']=='participant' and o['user_hash']==u for o in prov.get(s,[])) for s in human_sources)>1 for u in participants)})
      assert not missing, 'Unresolved participant provenance; do not infer ownership'
      for axis in ['position','consideration']:
        allowed={g['index'] for g in groups if g['axis']==axis}
        hits={ch:collections.defaultdict(set) for ch in channels}
        for a in packet['query_atoms']:
          if a['source_id'].startswith('synthetic-control-'): continue
          aid=a['atom_id'];sid=a['source_id']
          aa=set(originals['a',aid]['covers'])&allowed;bb=set(originals['b',aid]['covers'])&allowed
          rr,pp=selected_hits(selected[aid],allowed)
          for ch,ss in zip(channels,[aa,bb,aa&bb,rr,pp]):hits[ch][sid].update(ss)
        iscopes=[s for s in scopes if s['issue']==issue]
        for ch in channels:
          for family in ['mistral','qwen']:
            for seed in [27,28,29]:
              ss=[s for s in iscopes if s['family']==family and s['seed']==seed]
              def get(condition,scope,roundno):
                found=[s for s in ss if s['condition']==condition and s['scope']==scope and s['round']==roundno]
                assert len(found)==1;return found[0]
              def agents(scope,role,condition):
                result={i:set() for i in range(10)};seen=set()
                for sid in scope['source_ids']:
                  for o in prov[sid]:
                    if o['source_type']!='agent' or o['family']!=family or o['seed']!=seed or o['role']!=role:continue
                    if role!='initial' and o['source_condition']!=condition:continue
                    result[o['agent_id']].update(hits[ch][sid]);seen.add(o['agent_id'])
                assert seen==set(range(10)), 'Incomplete agent frame'
                return result
              initial_scope=get('private_continuation','public_cumulative',0)
              assert set(initial_scope['source_ids'])==set(get('deliberation','public_cumulative',0)['source_ids'])
              initial=agents(initial_scope,'initial',None);I=union(initial.values());sides={}
              for cond in ['private_continuation','deliberation']:
                final=agents(get(cond,'endpoint',2),'endpoint',cond);F=union(final.values())
                U=union(hits[ch][sid] for sid in get(cond,'public_cumulative',2)['source_ids'])
                assert I<=U
                counts=collections.Counter()
                for i in range(10):
                  peers=union(initial[j] for j in range(10) if j!=i and j//5==i//5)
                  own=final[i]&initial[i];peer=(final[i]-initial[i])&peers
                  external=(final[i]-initial[i]-peers)&I;novel=final[i]-I
                  assert len(own)+len(peer)+len(external)+len(novel)==len(final[i])
                  counts.update(own_initial=len(own),peer_initial=len(peer),other_group_initial=len(external),initial_pool_novel=len(novel),dropped_own=len(initial[i]-final[i]))
                for group in [0,1]:
                  members=range(group*5,group*5+5);G=union(initial[j] for j in members);GF=union(final[j] for j in members)
                  for unit in sorted(G):
                    support=sum(unit in initial[j] for j in members)
                    survival.append({'issue_index':issue_index,'family':family,'seed':seed,'axis':axis,'channel':ch,'condition':cond,'initial_support':support,'survived_in_group':int(unit in GF)})
                row={'issue_index':issue_index,'family':family,'seed':seed,'axis':axis,'channel':ch,'condition':cond,'reference_count':len(allowed),
                  'initial':len(I),'final':len(F),'retained':len(I&F),'gained':len(F-I),'lost':len(I-F),
                  'public':len(U),'public_unretained':len(U-F),'final_only':len(F-U),'agent_origin_counts':dict(counts)}
                assert row['final']-row['initial']==row['gained']-row['lost']
                flows.append(row);sides[cond]=row
                raw.append({'issue':issue,'family':family,'seed':seed,'axis':axis,'channel':ch,'condition':cond,
                            'initial':{str(k):sorted(v) for k,v in initial.items()},'final':{str(k):sorted(v) for k,v in final.items()},'public':sorted(U)})
              a=sides['deliberation'];b=sides['private_continuation']
              paired.append({'issue_index':issue_index,'family':family,'seed':seed,'axis':axis,'channel':ch,
                **{k+'_delta':a[k]-b[k] for k in ['final','retained','gained','lost']},
                'coverage_delta_pp':100*(a['final']-b['final'])/len(allowed)})
          # Paired humans/agent curves on the same split reference inventory.
          rng=random.Random(20261118+issue_index);people=sorted(participants);samples=collections.defaultdict(list)
          agent_sets=[r for r in raw if r['issue']==issue and r['axis']==axis and r['channel']==ch]
          for split in range(200):
            order=people[:];rng.shuffle(order);half=len(order)//2
            R=union(participants[u] for u in order[:half])&allowed
            panel=order[half:]
            if not R:continue
            for n in sorted(set([1,2,4,8,16,len(panel)])):
              if n<=len(panel):samples['human',n].append(len(union(participants[u] for u in panel[:n])&R)/len(R))
            for row in agent_sets:
              key=(row['family'],row['seed'],row['condition'])
              samples['agent_endpoint',key].append(len(union(row['final'].values())&R)/len(R))
              # Initial generation shared by conditions, so compute once.
              if row['condition']=='private_continuation':
                ids=list(range(10));rng.shuffle(ids)
                for n in [1,2,5,10]:samples['agent_initial',(row['family'],row['seed'],n)].append(len(union(row['initial'][str(i)] for i in ids[:n])&R)/len(R))
          for (kind,key),vals in samples.items():
            vals=sorted(vals)
            human.append({'issue_index':issue_index,'axis':axis,'channel':ch,'kind':kind,'setting':key,
              'splits':len(vals),'mean_recall':mean(vals),'split_p025':vals[int(.025*(len(vals)-1))],'split_p975':vals[int(.975*(len(vals)-1))]})
    # Raw incidence remains remote. Aggregate export contains no unit/participant IDs or text.
    write('remote-unit-ledger.json',raw)
    write('provenance-summary.json',{'issues':audits,'complete':True,'source':'existing source-provenance and catalogue atoms','independent_split_reference_constructed':False})
    write('flow-summary.json',{'cells':flows,'paired':paired,'survival_counts':survival,'unit':'five development issues; dependent agents and seeds','human_validated':False})
    write('human-conditional-curves.json',{'rows':human,'conditional_global_vocabulary':True,'human_assignment':'catalogue membership','agent_assignment':'existing semantic matches','independent_split_reference':False,'human_equivalent_size_claim':False,'N_available':[1,2,5,10]})
    summary=[]
    for axis in ['position','consideration']:
      for ch in channels:
        rows=[r for r in paired if r['axis']==axis and r['channel']==ch]
        issues=[mean(r['coverage_delta_pp'] for r in rows if r['issue_index']==i) for i in range(5)]
        summary.append({'axis':axis,'channel':ch,'paired_cells':len(rows),'issue_delta_pp':issues,'mean_delta_pp':mean(issues),
          'mean_gain_delta':mean(r['gained_delta'] for r in rows),'mean_loss_delta':mean(r['lost_delta'] for r in rows)})
    write('analysis-summary.json',{'provenance_complete':True,'issues':len(audits),'participants':sum(r['participants'] for r in audits),'paired_effects':summary,'human_comparison':'conditional on pooled inventory only; not a ceiling or substitute equivalence','new_paid_calls':0})
    print(json.dumps({'completed':True,'paired_cells':len(paired),'human_curve_rows':len(human)}))

if __name__=='__main__':main()

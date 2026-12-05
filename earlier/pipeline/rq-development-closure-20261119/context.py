"""Frozen resource, premise/cap and participant-support context; zero API calls."""
from study_prompts import prompt as _prompt
import collections, hashlib, json, os, pathlib, statistics
from core import union
from analyze import key
BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
OUT = BASE / 'rq-development-closure-v1'


def support_users(group, atoms, origins):
    users=set()
    for aid in group['member_atom_ids']:
        assert aid in atoms, 'Unknown group atom'
        sid=atoms[aid]['source_id'];assert sid in origins,'Unknown participant source'
        rows=[r for r in origins[sid] if r['source_type']=='participant']
        assert rows and all(isinstance(r.get('user_hash'),str) and r['user_hash'] for r in rows)
        users.update(r['user_hash'] for r in rows)
    assert users,'Reference has no participant support'
    return users


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((OUT/'plan.remote.json').read_text());report=json.loads((OUT/'rq-report.json').read_text());sources=plan['sources'];bank={}
    for t in plan['tasks']:
        p=OUT/'decisions'/(t['task_id']+'.json');d=json.loads(p.read_text()) if p.exists() else {'values':{}}
        rr={r['id'] for r in t['public']['references']};low={r for r,v in d['values'].items() if v is True};unknown=(rr-set(d['values']))|{r for r,v in d['values'].items() if v is None};bank[t['task_id']]=(low,low|unknown)
    def task(k):return sources[k]['task_id']
    resources=json.loads((BASE/'five-milestone-measurement-v3/sensitivity-and-resources.json').read_text())['resources']
    screening=json.loads((BASE/'five-milestone-measurement-v3/screening-and-deployment-costs.json').read_text())
    meta={(r['fold'],r['selector'],r['condition']):r for r in resources};diagnostics=[]
    for c in report['comparisons']:
        if c['comparison'].startswith('selection_'):continue
        left,right=c['comparison'].split('_minus_',1)
        if right not in ['private','ordinary','facilitated','direct','single']:continue
        stage,cond=left.split('_',1)
        if stage not in ['update','public','readout']:continue
        for rule in ['no_readout_cap','no_update_or_readout_cap','no_flagged_facilitator_premise']:
            kept=[]
            for r in c['folds']:
                a,b=meta[r['fold'],c['selector'],cond],meta[r['fold'],c['selector'],right]
                if rule=='no_readout_cap':good=(stage!='readout' or not(a['final_at_cap'] or b['final_at_cap']))
                elif rule=='no_update_or_readout_cap':good=not(a['update_outputs_at_cap'] or b['update_outputs_at_cap']) and (stage!='readout' or not(a['final_at_cap'] or b['final_at_cap']))
                else:good=not('facilitated' in [cond,right] and a['facilitator_premise_flagged'])
                if good:kept.append(r)
            diagnostics.append({'selector':c['selector'],'comparison':c['comparison'],'rule':rule,'issues_retained':len(kept),
                'mean_lower_pp':statistics.mean(r['lower_pp'] for r in kept) if kept else None,'mean_upper_pp':statistics.mean(r['upper_pp'] for r in kept) if kept else None})
    # Source IDs are deduplicated text, so count participant identities through provenance.
    root=BASE.parent/'additional-perspectives-20261105-01';prov=root/'prepared/source-provenance.jsonl'
    origins={r['source_id']:r['origins'] for r in map(json.loads,prov.read_text().splitlines())}
    freq={};provenance=[]
    for issue,frame in plan['references'].items():
        path=root/'subscription-full/match-packets'/(issue+'.json');packet=json.loads(path.read_text())
        atom_path=root/'subscription-full/catalogue-packets'/(issue+'.json');human_packet=json.loads(atom_path.read_text())
        atoms={r['atom_id']:r for r in human_packet['atoms']};groups={str(g['index']):g for g in packet['human_groups'] if g['axis']=='position'}
        freq[issue]={}
        for ref in frame['references']:
            g=groups[ref['original_id']];assert g['stance']==ref['text']
            users=support_users(g,atoms,origins)
            freq[issue][ref['id']]={'support':len(users),'users':users,'ambiguity':g['uncertainty']}
        provenance.append({'fold':sorted(plan['references']).index(issue),'packet_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'human_atom_packet_sha256':hashlib.sha256(atom_path.read_bytes()).hexdigest(),'references':len(freq[issue]),
                           'ambiguity_values':dict(collections.Counter(r['ambiguity'] for r in freq[issue].values()))})
    support_rows=[];support_summary=[]
    for fold,issue in enumerate(sorted(freq)):
        weights={r:v['support'] for r,v in freq[issue].items()};summary={'fold':fold,'references':len(weights),'contributing_participants':len(set().union(*(v['users'] for v in freq[issue].values()))),
                'support_bins':dict(collections.Counter('1' if w==1 else '2-3' if w<=3 else '4+' for w in weights.values()))};support_summary.append(summary)
        for cell in [c for c in plan['generation']['cells'] if c['fold']==fold]:
            selector=cell['selector'];I=[task(key('initial',issue,cid)) for cid in cell['candidate_ids']]
            groups={'initial':I}
            for cond in ['private','ordinary','facilitated']:
                U=[task(key('update',issue,cid,None if cond=='private' else selector,cond)) for cid in cell['candidate_ids']]
                groups['update_'+cond]=U;groups['public_'+cond]=I+U;groups['readout_'+cond]=[task(key('final',issue,selector=selector,condition=cond))]
            for stage,ks in groups.items():
                a,b=union(bank,ks);row={'fold':fold,'selector':selector,'stage':stage,'weighted_lower':sum(weights[r] for r in a)/sum(weights.values()),'weighted_upper':sum(weights[r] for r in b)/sum(weights.values())}
                for label in ['1','2-3','4+']:
                    rr={r for r,w in weights.items() if ('1' if w==1 else '2-3' if w<=3 else '4+')==label}
                    row['support_'+label]={'references':len(rr),'lower':len(a&rr)/len(rr) if rr else None,'upper':len(b&rr)/len(rr) if rr else None}
                support_rows.append(row)
    # Selection screening vs generation of the complete existing candidate pool.
    pool_cost=[]
    for c in plan['generation']['cells']:
        if c['selector']=='random':continue
        fold=c['fold'];issue=c['issue'];all_initial=[s for s in sources.values() if s['stage']=='initial' and s['identity']['issue']==issue]
        sel_initial=[sources[key('initial',issue,cid)] for cid in c['candidate_ids']]
        screen=next(r['screening'] for r in screening['rows'] if r['fold']==fold and r['selector']==c['selector'])
        st=screen['input_tokens']+screen['output_tokens'];at=sum(s['input_tokens']+s['output_tokens'] for s in all_initial);dt=sum(s['input_tokens']+s['output_tokens'] for s in sel_initial)
        pool_cost.append({'fold':fold,'selector':c['selector'],'screening_tokens':st,'selected_initial_tokens':dt,'all32_initial_tokens':at,
                          'token_amortization_break_even_topics':st/(at-dt) if at>dt else None,
                          'interpretation':'Resource scenario only. All32 coverage dominates selected10 by set inclusion; that mathematical property is not a novel empirical effect.'})
    result={'resources':resources,'screening_and_deployment':screening,'diagnostics':diagnostics,'participant_support_summary':support_summary,
            'participant_support_coverage':support_rows,'provenance':provenance,'source_provenance_sha256':hashlib.sha256(prov.read_bytes()).hexdigest(),'selection_vs_all32_cost':pool_cost,
            'interpretation':['Support counts distinct participants whose source statements contributed atoms to a reference, not endorsement ratings or population prevalence.',
                             _prompt('rq-development-closure-20261119', 'context.92.29'),
                             'All fixed cases remain primary. Cap/premise subsets are diagnostics. Resource amortization is not a new-topic coverage prediction.']}
    (OUT/'context-report.json').write_text(json.dumps(result,indent=2));print(json.dumps({'support_questions':len(support_summary),'diagnostic_rows':len(diagnostics),'resource_rows':len(resources)}))


if __name__=='__main__':main()

"""Original extracted stance–reason binding sensitivity; no new semantic labels.

Canonical human pair identity is the tuple of its already judged human-group
components. All components must be expressed by the SAME extracted agent pair.
This conservative conjunction is not a substitute for direct pair-level judging.
"""
from collections import defaultdict


def pair_targets(human_atoms, groups, medoid_source_ids):
    group_of = {aid: g['index'] for g in groups for aid in g['member_atom_ids']}
    parents = defaultdict(list)
    for atom in human_atoms:
        parents[atom['parent_unit_id']].append(atom)
    targets = {}
    for parent, atoms in parents.items():
        key = tuple(sorted({group_of[a['atom_id']] for a in atoms}))
        rec = targets.setdefault(key, {'components': key, 'human_parent_ids': [],
                                       'has_medoid_source': False})
        rec['human_parent_ids'].append(parent)
        rec['has_medoid_source'] |= any(a['source_id'] in medoid_source_ids for a in atoms)
    return list(targets.values())


def coverage(agent_atoms, matches, source_ids, targets):
    sids = set(source_ids)
    parents = defaultdict(list)
    for atom in agent_atoms:
        if atom['source_id'] in sids:
            parents[atom['parent_unit_id']].append(atom)
    covered = {'a': set(), 'b': set(), 'same_parent_consensus': set()}
    for atoms in parents.values():
        hits = {j: set() for j in ['a', 'b']}
        same_atom = set()
        for atom in atoms:
            rows = [matches[j, atom['atom_id']] for j in ['a', 'b']]
            for j, row in zip(['a', 'b'], rows):
                if row['grounded'] == 'yes':
                    hits[j].update(row['covers'])
            if all(r['grounded'] == 'yes' for r in rows):
                same_atom.update(set(rows[0]['covers']) & set(rows[1]['covers']))
        for i, target in enumerate(targets):
            needed = set(target['components'])
            for judge in ['a', 'b']:
                if needed <= hits[judge]:
                    covered[judge].add(i)
            if needed <= same_atom:
                covered['same_parent_consensus'].add(i)
    return {key: sorted(value) for key, value in covered.items()}


def reviewed_coverage(agent_atoms, selected, source_ids, targets):
    """Conjoin corrected component matches inside the same original parent."""
    from reviewed_expression import selected_hits
    parents = defaultdict(list)
    sids = set(source_ids)
    for atom in agent_atoms:
        if atom['source_id'] in sids:
            parents[atom['parent_unit_id']].append(atom)
    allowed = {i for t in targets for i in t['components']}
    result = {'reviewed_same_parent': set(), 'reviewed_parent_annotation_choices': set()}
    for atoms in parents.values():
        definite, possible = set(), set()
        for atom in atoms:
            d, p = selected_hits(selected[atom['atom_id']], allowed)
            definite.update(d)
            possible.update(p)
        for i, target in enumerate(targets):
            components = set(target['components'])
            if components <= definite:
                result['reviewed_same_parent'].add(i)
            if components <= possible:
                result['reviewed_parent_annotation_choices'].add(i)
    return {k: sorted(v) for k, v in result.items()}


def run(root, output, reviewed=False, prefetched_matches=None):
    import hashlib
    import json
    from scoped_measurement import load, digest
    work = root / 'subscription-full'
    packets = [load(p) for p in sorted((work / 'match-packets').glob('*.json')) if p.stem != 'summary']
    selected = None
    originals = prefetched_matches
    if reviewed:
        from reviewed_expression import load_reviewed_data
        packets, originals, selected, _ = load_reviewed_data(root)
    scopes = [json.loads(s) for s in (root / 'prepared/scopes.jsonl').read_text().splitlines()]
    medoid = set(load(root / 'prepared/reference-sources.json').values())
    alternative = root.parent / 'completeness-investigation-20261015-01/audited/alternative-reference-frame.jsonl'
    if digest(alternative) != 'f775c90957c85038fc4f29cc20a590147e28c64269dc5484352604dab9393c2a':
        raise ValueError('Alternative frame changed')
    alt = {hashlib.sha256(json.dumps([r['issue_sha256'], r['alternative'] or r['original']], ensure_ascii=False).encode()).hexdigest()
           for r in map(json.loads, alternative.read_text().splitlines())}
    byissue = {}
    for p in packets:
        human = load(work / 'catalogue-packets' / (p['issue_sha256'] + '.json'))
        base = pair_targets(human['atoms'], p['human_groups'], medoid)
        alt_targets = {tuple(t['components']) for t in pair_targets(human['atoms'], p['human_groups'], alt)
                       if t['has_medoid_source']}
        for t in base:
            t['has_alternative_source'] = tuple(t['components']) in alt_targets
        matches = {}
        for a in p['query_atoms']:
            for judge in ['a', 'b']:
                path = work / 'matches' / judge / (a['atom_id'] + '.json')
                if originals is None and not path.exists():
                    raise ValueError('Both full atomic passes required')
                row = originals[judge, a['atom_id']] if originals is not None else load(path)
                if not row['complete'] or row['semantic_rule'] != 'role-aware-v2':
                    raise ValueError('Incomplete or incompatible matching record')
                matches[judge, a['atom_id']] = row
        byissue[p['issue_sha256']] = p, base, matches
    records = []
    for scope in scopes:
        p, base, matches = byissue[scope['issue']]
        for frame, target in [('participant', base),
                              ('medoid', [t for t in base if t['has_medoid_source']]),
                              ('alternative_medoid', [t for t in base if t['has_alternative_source']])]:
            for clear_only in [False, True]:
                targets = [t for t in target if not clear_only or all(p['human_groups'][i]['uncertainty'] == 'clear' for i in t['components'])]
                sets = (reviewed_coverage(p['query_atoms'], selected, scope['source_ids'], targets)
                        if reviewed else coverage(p['query_atoms'], matches, scope['source_ids'], targets))
                records.append({**{k: v for k, v in scope.items() if k != 'source_ids'},
                                'frame': frame, 'axis': 'stance_reason_pair',
                                'sensitivity': ('reviewed_' if reviewed else 'original_instrument_')
                                + 'same_extracted_parent_conjunction' + ('_clear_frame' if clear_only else ''),
                                'denominator': list(range(len(targets))), 'channel_sets': sets})
    output.mkdir(exist_ok=False)
    with (output / 'scope-coverage.jsonl').open('w') as f:
        for row in records:
            f.write(json.dumps(row) + '\n')
    return {'records': len(records), 'interpretation': 'Conjunction of existing component matches within one extracted agent parent; not direct pair-level semantic annotation.'}


if __name__ == '__main__':
    import argparse
    import json
    import platform
    from pathlib import Path
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--reviewed', action='store_true')
    args = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Keep raw processing remote')
    print(json.dumps(run(args.root, args.output, args.reviewed)))

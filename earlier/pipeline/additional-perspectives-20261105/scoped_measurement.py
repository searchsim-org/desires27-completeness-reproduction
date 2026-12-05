#!/usr/bin/env python3
"""Remote, provenance-preserving projection of COMPLETE native matching passes.

No semantic labels are produced here. Coverage describes expression of recorded
human content, not factual truth. Candidate additions require later independent
canonicalization and factual review; this script never counts them as validated.
"""
import argparse
import hashlib
import json
import platform
from collections import defaultdict
from pathlib import Path

JUDGES = ('a', 'b')


def scope_sets(atoms, matches, groups, source_ids, targets,
               within_role=False, speaker_only=False, clear_only=False):
    """Each consensus target needs a common atom witness, not disjoint votes."""
    target_set = set(targets)
    covered = {j: set() for j in JUDGES}
    unclear = {j: set() for j in JUDGES}
    witnesses = defaultdict(list)
    sids = set(source_ids)
    for atom in atoms:
        if atom['source_id'] not in sids:
            continue
        if speaker_only and atom['attribution'] != 'speaker':
            continue
        aid = atom['atom_id']
        hits = {}
        for judge in JUDGES:
            if (judge, aid) not in matches:
                raise ValueError('Missing judge; partial condition scoring forbidden')
            row = matches[judge, aid]
            if row['semantic_rule'] != 'role-aware-v2' or not row['complete']:
                raise ValueError('Wrong matching method or incomplete frame')
            allowed = {i for i in target_set
                       if (not within_role or groups[i]['axis'] == atom['axis'])
                       and (not clear_only or groups[i]['uncertainty'] == 'clear')}
            hits[judge] = set(row['covers']) & allowed
            if row['grounded'] != 'yes' and hits[judge]:
                raise ValueError('Ungrounded coverage')
            covered[judge].update(hits[judge])
            unclear[judge].update(set(row['unclear_covers']) & allowed)
        for target in hits['a'] & hits['b']:
            witnesses[target].append(aid)
    denominator = {i for i in target_set
                   if not clear_only or groups[i]['uncertainty'] == 'clear'}
    return {
        'denominator': sorted(denominator),
        'covered': {j: sorted(covered[j]) for j in JUDGES},
        'unclear': {j: sorted(unclear[j] - covered[j]) for j in JUDGES},
        'same_witness': sorted(witnesses),
        'same_witness_atoms': dict(witnesses),
        'set_vote_intersection': sorted(covered['a'] & covered['b']),
        'set_vote_union': sorted(covered['a'] | covered['b']),
    }


def transitions(initial, cumulative, endpoint):
    initial, cumulative, endpoint = map(set, (initial, cumulative, endpoint))
    if not initial <= cumulative:
        raise ValueError('Cumulative expression must contain initial expression')
    return {
        'initial_retained': sorted(initial & endpoint),
        'initial_missing': sorted(initial - endpoint),
        'public_new': sorted(cumulative - initial),
        'public_new_retained': sorted((cumulative - initial) & endpoint),
        'public_new_missing': sorted((cumulative - initial) - endpoint),
        'endpoint_only': sorted(endpoint - cumulative),
    }


def candidate_state(rows):
    """Scheduling strata only; never certifies novelty or empirical validity."""
    if len(rows) != 2:
        raise ValueError('Both complete passes required')
    if all(r['panel_status'] == 'present' for r in rows):
        return 'both_panel_present'
    if any(r['relevant'] == 'no' or r['grounded'] == 'no' for r in rows):
        return 'rejected_by_at_least_one_judge'
    if all(r['panel_status'] == 'absent' and r['relevant'] == 'yes'
           and r['grounded'] == 'yes' for r in rows):
        return 'candidate_requires_independent_distinctness_and_factual_review'
    return 'disputed_or_uncertain_requires_review'


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(root, output, prefetched_matches=None):
    work = root / 'subscription-full'
    packets = [load(p) for p in sorted((work / 'match-packets').glob('*.json'))
               if p.stem != 'summary']
    all_atoms = [a for p in packets for a in p['query_atoms']]
    matches = {}
    # Gate globally, not just the scopes that happen to be favorable or complete.
    for judge in JUDGES:
        for atom in all_atoms:
            path = work / 'matches' / judge / (atom['atom_id'] + '.json')
            if prefetched_matches is None and not path.exists():
                raise ValueError('All 5,003 atoms need both passes before scoring')
            row = prefetched_matches[judge, atom['atom_id']] if prefetched_matches is not None else load(path)
            if row['atom_id'] != atom['atom_id'] or row['semantic_rule'] != 'role-aware-v2':
                raise ValueError('Judgment identity/method mismatch')
            matches[judge, atom['atom_id']] = row
    source_atoms = {}
    for p in packets:
        h = load(work / 'catalogue-packets' / (p['issue_sha256'] + '.json'))
        source_atoms.update({a['atom_id']: a['source_id'] for a in h['atoms']})
    ref_sources = set(load(root / 'prepared/reference-sources.json').values())
    alternative_path = root.parent / 'completeness-investigation-20261015-01/audited/alternative-reference-frame.jsonl'
    if digest(alternative_path) != 'f775c90957c85038fc4f29cc20a590147e28c64269dc5484352604dab9393c2a':
        raise ValueError('Alternative representative frame changed')
    alternative_rows = [json.loads(s) for s in alternative_path.read_text().splitlines()]
    alternative_sources = {hashlib.sha256(json.dumps(
        [r['issue_sha256'], r['alternative'] or r['original']], ensure_ascii=False).encode()).hexdigest()
        for r in alternative_rows}
    if not alternative_sources <= set(source_atoms.values()):
        raise ValueError('Alternative reference lacks an extracted participant source')
    scopes = [json.loads(s) for s in (root / 'prepared/scopes.jsonl').read_text().splitlines()]
    if len(scopes) != 240:
        raise ValueError('Incomplete frozen scopes')
    packet_map = {p['issue_sha256']: p for p in packets}
    records = []
    candidates = []
    for p in packets:
        for a in p['query_atoms']:
            if a['source_id'].startswith('synthetic-control-'):
                continue
            rows = [matches[j, a['atom_id']] for j in JUDGES]
            candidates.append({'atom_id': a['atom_id'], 'source_id': a['source_id'],
                               'issue': p['issue_sha256'], 'axis': a['axis'],
                               'state': candidate_state(rows)})
    for scope in scopes:
        p = packet_map[scope['issue']]
        groups = p['human_groups']
        ref_indices = {g['index'] for g in groups
                       if any(source_atoms[aid] in ref_sources
                              for aid in g['member_atom_ids'])}
        alt_indices = {g['index'] for g in groups
                       if any(source_atoms[aid] in alternative_sources
                              for aid in g['member_atom_ids'])}
        for axis in ('position', 'consideration'):
            axis_indices = {g['index'] for g in groups if g['axis'] == axis}
            for frame, targets in [('participant', axis_indices),
                                   ('medoid', axis_indices & ref_indices),
                                   ('alternative_medoid', axis_indices & alt_indices)]:
                for sensitivity, options in [
                    ('role_aware', {}), ('within_role', {'within_role': True}),
                    ('speaker_only', {'speaker_only': True}),
                    ('clear_frame', {'clear_only': True})]:
                    result = scope_sets(p['query_atoms'], matches, groups,
                                        scope['source_ids'], targets, **options)
                    records.append({**{k: v for k, v in scope.items() if k != 'source_ids'},
                                    'axis': axis, 'frame': frame,
                                    'sensitivity': sensitivity, **result})
    output.mkdir(exist_ok=False)
    for name, rows in [('scope-coverage.jsonl', records),
                       ('candidate-scheduling.jsonl', candidates)]:
        with (output / name).open('w') as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
    manifest = {'scope_count': len(scopes), 'coverage_records': len(records),
                'candidate_rows': len(candidates), 'method': 'role-aware-v2',
                'semantic_decisions_generated_by_this_script': 0,
                'validated_additional_count_available': False,
                'interpretation': 'Expression of human content, conditional on native judges; not truth or population completeness.',
                'input_sha256': {str(p.relative_to(root)): digest(p)
                                 for p in sorted((work / 'matches').glob('*/*.json'))},
                'code_sha256': digest(Path(__file__))}
    manifest['alternative_frame_sha256'] = digest(alternative_path)
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return {k: v for k, v in manifest.items() if k != 'input_sha256'}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Raw-data processing must remain remote')
    print(json.dumps(run(args.root, args.output)))

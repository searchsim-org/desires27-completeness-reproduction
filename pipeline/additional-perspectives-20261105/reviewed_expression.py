#!/usr/bin/env python3
"""Frozen attribution/flag repair projection, with original instrument retained.

This performs no semantic adjudication. Corrective rows come from a single fresh
context and must never be described as independent two-judge agreement. Possible
annotation choices are neither a truth bound nor a confidence interval.
"""
import argparse
import hashlib
import json
import platform
from collections import defaultdict
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from scoped_measurement import load, digest
from subscription_match import validate

FIELDS = ['index', 'covers', 'unclear_covers', 'panel_contains', 'panel_status',
          'panel_evidence', 'relevant', 'factual_review', 'grounded', 'complete',
          'considered_group_count', 'notes']


def check_record(row, atom, packet, expected_judge=None):
    validate({k: row[k] for k in FIELDS}, packet)
    if (row['atom_id'] != atom['atom_id'] or row['source_id'] != atom['source_id']
            or row['issue_sha256'] != packet['issue_sha256']
            or row['semantic_rule'] != 'role-aware-v2'
            or (expected_judge is not None and row['judge'] != expected_judge)):
        raise ValueError('Corrective/original judgment identity or method mismatch')
    return row


@lru_cache(maxsize=1)
def load_reviewed_data(root):
    work = root / 'subscription-full'
    packets = [load(p) for p in sorted((work / 'match-packets').glob('*.json'))
               if p.stem != 'summary']
    all_atoms = [a for p in packets for a in p['query_atoms']]
    if len(packets) != 5 or len(all_atoms) != 5003:
        raise ValueError('Frozen five-issue, 5003-query frame required')
    flags = set(load(work / 'flag-review-manifest.json')['indices'])
    if len(flags) != 280:
        raise ValueError('Complete frozen 280-query flag stratum required')
    if len({a['atom_id'] for a in all_atoms}) != len(all_atoms):
        raise ValueError('Duplicate atom identity')
    originals, selected, provenance, attribution = {}, {}, {}, {}
    byid = {a['atom_id']: (a, p) for p in packets for a in p['query_atoms']}
    # These immutable small records live on shared storage. Bounded concurrent
    # reads avoid serial network latency; validation and selection stay identical.
    required_paths = []
    for aid, (atom, _) in byid.items():
        required_paths.extend(work / 'matches' / j / (aid + '.json') for j in ('a', 'b'))
        if atom['attribution'] != 'speaker' or atom['source_id'].startswith('synthetic-control-'):
            required_paths.append(work / 'matches/attribution' / (aid + '.json'))
        if atom['index'] in flags:
            required_paths.append(work / 'matches/flag_review' / (aid + '.json'))
    with ThreadPoolExecutor(max_workers=16) as pool:
        prefetched = dict(zip(required_paths, pool.map(load, required_paths)))
    actual_non_speaker = 0
    selected_flags = 0
    for aid, (atom, packet) in byid.items():
        rows = []
        for j in ('a', 'b'):
            row = check_record(prefetched[work / 'matches' / j / (aid + '.json')], atom, packet, j)
            originals[j, aid] = row
            rows.append(row)
        synthetic = atom['source_id'].startswith('synthetic-control-')
        needs_attribution = atom['attribution'] != 'speaker' or synthetic
        if needs_attribution:
            correction = check_record(prefetched[work / 'matches/attribution' / (aid + '.json')], atom, packet, 'attribution')
            attribution[aid] = correction
            if not synthetic:
                actual_non_speaker += 1
        if atom['index'] in flags:
            if synthetic:
                raise ValueError('Controls cannot be iteratively adjudicated as flagged real queries')
            selected[aid] = [check_record(prefetched[work / 'matches/flag_review' / (aid + '.json')], atom, packet, 'flag_review')]
            provenance[aid] = 'single_blind_flag_adjudication'
            selected_flags += 1
        elif atom['attribution'] != 'speaker':
            selected[aid] = [attribution[aid]]
            provenance[aid] = 'single_blind_attribution_audit'
        else:
            selected[aid] = rows
            provenance[aid] = 'original_two_contexts_same_atom'
    if actual_non_speaker != 690 or len(attribution) != 705 or selected_flags != 280:
        raise ValueError('Corrective strata incomplete or changed')
    # Controls are assessed once in the bounded corrective pass, not rejudged
    # until passing. Passing these simple controls does not certify accuracy.
    keys = load(work / 'matching-control-keys.json')
    if len(keys) != 15 or {r['atom_id'] for r in keys} != {
            a['atom_id'] for a in all_atoms if a['source_id'].startswith('synthetic-control-')}:
        raise ValueError('Frozen control frame differs')
    for key in keys:
        aid = key['atom_id']
        atom, packet = byid[aid]
        row = attribution[aid]
        if key.get('expected_panel_status') and row['panel_status'] != key['expected_panel_status']:
            raise ValueError('Corrective control failed: panel status')
        if key.get('expected_relevant') and row['relevant'] != key['expected_relevant']:
            raise ValueError('Corrective control failed: relevance')
        if key.get('required_no_coverage') and row['covers']:
            raise ValueError('Corrective irrelevant control matched')
        if 'required_covered_group_id' in key:
            target = next(g['index'] for g in packet['human_groups']
                          if g['group_id'] == key['required_covered_group_id'])
            if target not in row['covers']:
                raise ValueError('Corrective identity control missed')
    return packets, originals, selected, provenance


def selected_hits(rows, allowed):
    """Common same-atom positives; annotation-choice union preserves ambiguity."""
    if not rows or len(rows) > 2:
        raise ValueError('Expected one corrective context or two original contexts')
    definite = set(allowed)
    possible = set()
    for row in rows:
        if row['grounded'] != 'yes' and row['covers']:
            raise ValueError('Ungrounded positive coverage')
        definite &= set(row['covers'])
        if row['grounded'] != 'no':
            possible |= set(row['covers']) | set(row['unclear_covers'])
    return definite & set(allowed), possible & set(allowed)


def scope_sets(atoms, originals, selected, provenance, groups, source_ids, targets,
               within_role=False, speaker_only=False, clear_only=False):
    target_set = {i for i in targets if not clear_only or groups[i]['uncertainty'] == 'clear'}
    channels = {k: set() for k in ['original_same_atom', 'reviewed_all_expression',
                                  'reviewed_speaker_expression', 'reviewed_annotation_choices']}
    witnesses = defaultdict(list)
    witness_provenance = defaultdict(set)
    sids = set(source_ids)
    for atom in atoms:
        if atom['source_id'] not in sids or (speaker_only and atom['attribution'] != 'speaker'):
            continue
        aid = atom['atom_id']
        allowed = {i for i in target_set if not within_role or groups[i]['axis'] == atom['axis']}
        original, _ = selected_hits([originals[j, aid] for j in ['a', 'b']], allowed)
        channels['original_same_atom'].update(original)
        definite, possible = selected_hits(selected[aid], allowed)
        channels['reviewed_all_expression'].update(definite)
        channels['reviewed_annotation_choices'].update(possible)
        if atom['attribution'] == 'speaker':
            channels['reviewed_speaker_expression'].update(definite)
        for i in definite:
            witnesses[i].append(aid)
            witness_provenance[i].add(provenance[aid])
    return {'denominator': sorted(target_set),
            'channel_sets': {k: sorted(v) for k, v in channels.items()},
            'reviewed_witness_atoms': dict(witnesses),
            'reviewed_witness_provenance': {k: sorted(v) for k, v in witness_provenance.items()}}


def run(root, output):
    packets, originals, selected, provenance = load_reviewed_data(root)
    work = root / 'subscription-full'
    source_atoms = {}
    for p in packets:
        h = load(work / 'catalogue-packets' / (p['issue_sha256'] + '.json'))
        source_atoms.update({a['atom_id']: a['source_id'] for a in h['atoms']})
    reference_sources = set(load(root / 'prepared/reference-sources.json').values())
    altpath = root.parent / 'completeness-investigation-20261015-01/audited/alternative-reference-frame.jsonl'
    if digest(altpath) != 'f775c90957c85038fc4f29cc20a590147e28c64269dc5484352604dab9393c2a':
        raise ValueError('Frozen alternate reference changed')
    alternative_sources = {hashlib.sha256(json.dumps(
        [r['issue_sha256'], r['alternative'] or r['original']], ensure_ascii=False).encode()).hexdigest()
        for r in map(json.loads, altpath.read_text().splitlines())}
    if not alternative_sources <= set(source_atoms.values()):
        raise ValueError('Alternate reference not in reviewed participant source frame')
    scopes = [json.loads(s) for s in (root / 'prepared/scopes.jsonl').read_text().splitlines()]
    if len(scopes) != 240:
        raise ValueError('All frozen scopes required')
    packet_map = {p['issue_sha256']: p for p in packets}
    records = []
    for scope in scopes:
        p = packet_map[scope['issue']]
        groups = p['human_groups']
        ref = {g['index'] for g in groups if any(source_atoms[aid] in reference_sources for aid in g['member_atom_ids'])}
        alt = {g['index'] for g in groups if any(source_atoms[aid] in alternative_sources for aid in g['member_atom_ids'])}
        for axis in ('position', 'consideration'):
            indices = {g['index'] for g in groups if g['axis'] == axis}
            for frame, targets in [('participant', indices), ('medoid', indices & ref), ('alternative_medoid', indices & alt)]:
                for sensitivity, options in [('role_aware', {}), ('within_role', {'within_role': True}),
                                             ('speaker_only', {'speaker_only': True}), ('clear_frame', {'clear_only': True})]:
                    result = scope_sets(p['query_atoms'], originals, selected, provenance, groups,
                                        scope['source_ids'], targets, **options)
                    records.append({**{k: v for k, v in scope.items() if k != 'source_ids'},
                                    'axis': axis, 'frame': frame, 'sensitivity': sensitivity, **result})
    output.mkdir(exist_ok=False)
    with (output / 'scope-coverage.jsonl').open('w') as f:
        for row in records:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    paths = set((work / 'matches').glob('*/*.json'))
    paths.update([work / 'flag-review-manifest.json', work / 'matching-control-keys.json'])
    paths.update(work / 'match-packets' / (p['issue_sha256'] + '.json') for p in packets)
    manifest = {'records': len(records), 'scopes': len(scopes), 'semantic_decisions_generated': 0,
                'corrective_controls_passed': 15,
                'provenance_atom_counts': {k: sum(v == k for v in provenance.values()) for k in sorted(set(provenance.values()))},
                'interpretation': 'Expression conditional on reference granularity and automated judges. Original attributed controls failed. Repaired rows are single-context reviews, not independent consensus. Annotation-choice union is not a truth bound or confidence interval.',
                'input_sha256': {str(p.relative_to(root)): digest(p) for p in sorted(paths)},
                'code_sha256': digest(Path(__file__))}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return {k: v for k, v in manifest.items() if k != 'input_sha256'}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Raw-data processing remains remote')
    print(json.dumps(run(args.root, args.output)))

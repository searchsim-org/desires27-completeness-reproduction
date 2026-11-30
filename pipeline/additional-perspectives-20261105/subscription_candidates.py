#!/usr/bin/env python3
"""Condition-blinded native candidate grouping. No automatic novelty labels."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from subscription_work import ROOT, WORK
from subscription_match import paths, load, status
from scoped_measurement import candidate_state


def prepare():
    progress = status()
    if any(n != progress['planned_atoms_per_judge'] for n in progress['judges'].values()):
        raise ValueError('Finish both full matching passes before candidate grouping')
    out = WORK / 'candidate-packets'
    out.mkdir(exist_ok=False)
    flagged = set()
    flag_paths = sorted(set(WORK.glob('match-*-audit-flags*.json')) |
                        set(ROOT.glob('match-*-audit-flags*.json')))
    for path in flag_paths:
        record = load(path)
        if not isinstance(record, list) and not (isinstance(record, dict) and 'flags' in record):
            raise ValueError('Unrecognized audit flag format; do not omit flagged cases')
        for row in record if isinstance(record, list) else record['flags']:
            if 'index' in row:
                flagged.add(row['index'])
            elif 'indices' in row:
                flagged.update(row['indices'])
            else:
                raise ValueError('Audit flag has no explicit query indices')
    counts = {}
    for path in paths():
        p = load(path)
        queries = []
        for a in p['query_atoms']:
            if a['source_id'].startswith('synthetic-control-'):
                continue
            rows = [load(WORK / 'matches' / j / (a['atom_id'] + '.json')) for j in ['a', 'b']]
            state = candidate_state(rows)
            if state == 'both_panel_present' and a['index'] not in flagged:
                continue
            # Earlier votes are not supplied to the distinctness reviewer.
            queries.append(a)
        packet = {'issue_sha256': p['issue_sha256'], 'question': p['question'],
                  'human_groups': p['human_groups'], 'participant_texts': p['participant_texts'],
                  'candidates': [{**a, 'candidate_index': i} for i, a in enumerate(queries)],
                  'selection': 'union of absent/disputed/uncertain candidates and explicit reviewer flags, including single-judge rejection; no condition labels or previous votes supplied'}
        (out / path.name).write_text(json.dumps(packet, ensure_ascii=False) + '\n')
        counts[p['issue_sha256']] = len(queries)
    return counts


def prepare_inclusive():
    """Expand after attribution-control failure; preserve v1 and its indices."""
    out = WORK / 'candidate-packets-attribution-inclusive'
    out.mkdir(exist_ok=False)
    counts = {}
    for path in paths():
        match_packet = load(path)
        original_path = WORK / 'candidate-packets' / path.name
        packet = load(original_path)
        old = list(packet['candidates'])
        existing = {a['atom_id'] for a in old}
        extra = [a for a in match_packet['query_atoms']
                 if a['attribution'] != 'speaker'
                 and not a['source_id'].startswith('synthetic-control-')
                 and a['atom_id'] not in existing]
        packet['candidates'] = old + [{**a, 'candidate_index': len(old) + i}
                                      for i, a in enumerate(extra)]
        packet['selection'] = 'Original complete candidate pool plus EVERY non-speaker/unclear atom, independent of earlier novelty votes and experimental condition'
        packet['initial_packet_sha256'] = hashlib.sha256(original_path.read_bytes()).hexdigest()
        (out / path.name).write_text(json.dumps(packet, ensure_ascii=False) + '\n')
        counts[packet['issue_sha256']] = {'initial': len(old), 'added': len(extra),
                                        'total': len(packet['candidates'])}
    return counts


def packet_directory(version):
    return WORK / ('candidate-packets' if version == 'initial' else 'candidate-packets-attribution-inclusive')


def validate(groups, packet):
    byidx = {a['candidate_index']: a for a in packet['candidates']}
    humans = {s['index']: s['text'] for s in packet['participant_texts']}
    seen = set()
    required = {'claim', 'members', 'panel_status', 'panel_evidence', 'relevant',
                'empirical_status', 'empirical_claims', 'uncertainty', 'notes'}
    for group in groups:
        if set(group) != required or not isinstance(group['claim'], str) or not group['claim']:
            raise ValueError('Group claim/schema invalid')
        if group['panel_status'] not in ['present', 'absent', 'unclear']:
            raise ValueError('Invalid panel state')
        if group['relevant'] not in ['yes', 'no', 'unclear']:
            raise ValueError('Invalid relevance')
        if group['empirical_status'] not in ['not_required', 'needs_verification', 'unclear']:
            raise ValueError('Grouping cannot certify empirical truth')
        if group['uncertainty'] not in ['clear', 'ambiguous']:
            raise ValueError('Invalid uncertainty')
        if not isinstance(group['members'], list) or not group['members']:
            raise ValueError('Empty group')
        for idx in group['members']:
            if idx not in byidx or idx in seen:
                raise ValueError('Missing/duplicate candidate assignment')
            seen.add(idx)
        for evidence in group['panel_evidence']:
            if set(evidence) != {'source_index', 'quote'} or evidence['source_index'] not in humans:
                raise ValueError('Unknown participant evidence')
            if not evidence['quote'] or evidence['quote'] not in humans[evidence['source_index']]:
                raise ValueError('Invented participant evidence')
        if group['panel_status'] == 'present' and not group['panel_evidence']:
            raise ValueError('Present idea needs source evidence')
        if group['panel_status'] == 'absent' and group['panel_evidence']:
            raise ValueError('Contradictory absence')
        if not isinstance(group['empirical_claims'], list) or not all(isinstance(c, str) and c for c in group['empirical_claims']):
            raise ValueError('Empirical premise list invalid')
        if group['empirical_status'] == 'needs_verification' and not group['empirical_claims']:
            raise ValueError('State the actual empirical claim needing evidence')
    if seen != set(byidx):
        raise ValueError('Every candidate must be assigned; no discarded inconvenient cases')


def save(issue, groups, reviewer='native-separate-context', version='initial', reviewed=False):
    if reviewed and version != 'attribution_inclusive':
        raise ValueError('Final independent audit must use attribution-inclusive packet')
    path = packet_directory(version) / (issue + '.json')
    packet = load(path)
    validate(groups, packet)
    rows = []
    for group in groups:
        aids = sorted(packet['candidates'][i]['atom_id'] for i in group['members'])
        gid = hashlib.sha256(json.dumps([issue, group['claim'], aids], ensure_ascii=False).encode()).hexdigest()
        rows.append({**group, 'class_id': gid, 'member_atom_ids': aids})
    out = WORK / ('candidate-catalogue-reviewed' if reviewed else
                  'candidate-catalogue' if version == 'initial' else 'candidate-catalogue-attribution-inclusive')
    out.mkdir(exist_ok=True)
    record = {'issue_sha256': issue, 'groups': rows,
              'reviewer': reviewer,
              'packet_version': version,
              'packet_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'annotation_source': 'native_codex_condition_blinded_distinctness_review',
              'human_validated': False, 'empirical_validation_complete': False}
    if reviewed:
        prior = WORK / 'candidate-catalogue-attribution-inclusive' / (issue + '.json')
        record['independent_alias_audit_complete'] = True
        record['prior_catalogue_sha256'] = hashlib.sha256(prior.read_bytes()).hexdigest()
        record['annotation_source'] = 'native_codex_independent_alias_and_full_panel_review'
    dest = out / (issue + '.json')
    with dest.open('x') as f:
        json.dump(record, f, ensure_ascii=False)
        f.write('\n')
    return {'groups_saved': len(rows), 'candidates_assigned': sum(len(g['members']) for g in rows)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['prepare', 'prepare-inclusive', 'show', 'save', 'save-reviewed'])
    ap.add_argument('--issue')
    ap.add_argument('--context-only', action='store_true')
    ap.add_argument('--start', type=int, default=0)
    ap.add_argument('--count', type=int, default=24)
    ap.add_argument('--reviewer', default='native-separate-context')
    ap.add_argument('--source-view', action='store_true')
    ap.add_argument('--version', choices=['initial', 'attribution_inclusive'], default='initial')
    args = ap.parse_args()
    if args.mode == 'prepare':
        print(json.dumps(prepare()))
    elif args.mode == 'prepare-inclusive':
        print(json.dumps(prepare_inclusive()))
    elif not args.issue:
        ap.error('issue required')
    elif args.mode in ['save', 'save-reviewed']:
        print(json.dumps(save(args.issue, json.load(sys.stdin), args.reviewer, args.version,
                              args.mode == 'save-reviewed')))
    else:
        packet = load(packet_directory(args.version) / (args.issue + '.json'))
        if args.context_only:
            packet.pop('candidates')
            packet['human_groups'] = [{k: v for k, v in g.items()
                                       if k in ['index', 'axis', 'stance', 'reason', 'uncertainty', 'notes']}
                                      for g in packet['human_groups']]
        elif args.source_view:
            grouped = {}
            for atom in packet['candidates']:
                source = grouped.setdefault(atom['source_id'], {'source_id': atom['source_id'],
                                           'text': atom['source_text'], 'atoms': []})
                source['atoms'].append({k: v for k, v in atom.items()
                                        if k in ['candidate_index', 'axis', 'stance', 'reason',
                                                 'attribution', 'extraction_audit_state']})
            ordered = [grouped[sid] for sid in sorted(grouped)]
            packet = {'issue_sha256': args.issue, 'question': packet['question'],
                      'candidate_count': len(packet['candidates']), 'source_count': len(ordered),
                      'sources': ordered[args.start:args.start + args.count]}
        else:
            packet = {'issue_sha256': args.issue, 'question': packet['question'],
                      'candidate_count': len(packet['candidates']),
                      'candidates': packet['candidates'][args.start:args.start + args.count]}
        print(json.dumps(packet, ensure_ascii=False))

#!/usr/bin/env python3
"""One blind raw-source review of all explicitly flagged set-audit targets."""
import argparse
import hashlib
import json
import sys
from collections import defaultdict
from subscription_work import ROOT, WORK
from subscription_set_audit import validate_rows


def load(path):
    return json.loads(path.read_text())


def h(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    if len(list((WORK / 'set-audit').glob('*.json'))) != 30:
        raise ValueError('Complete all 30 direct audits before final flag collection')
    files = sorted(set(WORK.glob('set-audit-flags*.json')) |
                   set((WORK / 'set-audit-correction-flags').glob('*.json')))
    targets = defaultdict(set)
    for path in files:
        record = load(path)
        case = record['case_id']
        indices = record.get('target_indices', [])
        targets[case].update(indices)
        targets[case].update(row['target_index'] for row in record.get('flags', []) if 'target_index' in row)
    out = WORK / 'set-flag-review-packets'
    out.mkdir(exist_ok=False)
    for case, indices in targets.items():
        original = WORK / 'set-audit-packets' / (case + '.json')
        packet = load(original)
        valid = {g['index'] for g in packet['human_groups']}
        if not indices <= valid:
            raise ValueError('Unknown flagged target')
        packet['human_groups'] = [g for g in packet['human_groups'] if g['index'] in indices]
        packet['original_packet_sha256'] = h(original)
        with (out / (case + '.json')).open('x') as f:
            json.dump(packet, f, ensure_ascii=False)
            f.write('\n')
    manifest = {'cases': {case: sorted(indices) for case, indices in targets.items()},
                'flag_files_sha256': {str(p.relative_to(ROOT)): h(p) for p in files},
                'selection': 'All explicit self-review concerns, independent of condition scores; review all five collections for each selected target, old decisions and proposals hidden.'}
    with (WORK / 'set-flag-review-manifest.json').open('x') as f:
        json.dump(manifest, f, indent=2)
        f.write('\n')
    return {'cases': len(targets), 'target_rows': sum(map(len, targets.values()))}


def save(case, rows, reviewer):
    packet = load(WORK / 'set-flag-review-packets' / (case + '.json'))
    validate_rows(rows, packet)
    previous = WORK / 'set-audit' / (case + '.json')
    record = load(previous)
    replacements = {row['target_index']: row for row in rows}
    record['rows'] = [replacements.get(row['target_index'], row) for row in record['rows']]
    validate_rows(record['rows'], load(WORK / 'set-audit-packets' / (case + '.json')))
    record['flag_review'] = {'reviewer': reviewer, 'original_sha256': h(previous),
                             'target_indices': sorted(replacements),
                             'unflagged_rows_reused_without_new_annotation': True}
    record['annotation_source'] = 'native_direct_raw_set_with_single_independent_flag_adjudication'
    out = WORK / 'set-audit-reviewed'
    out.mkdir(exist_ok=True)
    with (out / (case + '.json')).open('x') as f:
        json.dump(record, f, ensure_ascii=False)
        f.write('\n')
    return {'saved_case': case, 'reviewed_targets': len(rows)}


def finalize():
    manifest = load(WORK / 'set-flag-review-manifest.json')
    out = WORK / 'set-audit-reviewed'
    out.mkdir(exist_ok=True)
    if any(not (out / (case + '.json')).exists() for case in manifest['cases']):
        raise ValueError('All flagged cases need their one source review')
    for previous in (WORK / 'set-audit').glob('*.json'):
        dest = out / previous.name
        if dest.exists():
            continue
        record = load(previous)
        record['flag_review'] = {'target_indices': [], 'original_sha256': h(previous),
                                'unflagged_rows_reused_without_new_annotation': True}
        with dest.open('x') as f:
            json.dump(record, f, ensure_ascii=False)
            f.write('\n')
    return {'cases_finalized': len(list(out.glob('*.json')))}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['prepare', 'show', 'save', 'status', 'finalize'])
    ap.add_argument('--case')
    ap.add_argument('--partition', type=int, choices=[0, 1, 2], default=0)
    ap.add_argument('--reviewer', default='native-blind-set-flag-review')
    args = ap.parse_args()
    if args.mode == 'prepare':
        print(json.dumps(prepare()))
    elif args.mode == 'finalize':
        print(json.dumps(finalize()))
    elif args.mode == 'save':
        print(json.dumps(save(args.case, json.load(sys.stdin), args.reviewer)))
    else:
        paths = sorted((WORK / 'set-flag-review-packets').glob('*.json'))
        if args.mode == 'status':
            print(json.dumps({'planned_cases': len(paths), 'reviewed_cases': sum((WORK / 'set-audit-reviewed' / p.name).exists() for p in paths)}))
        else:
            path = next((p for i, p in enumerate(paths) if i % 3 == args.partition
                         and not (WORK / 'set-audit-reviewed' / p.name).exists()), None)
            print(path.read_text() if path else '[]')

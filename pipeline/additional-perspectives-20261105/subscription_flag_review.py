#!/usr/bin/env python3
"""One blind source adjudication of every explicitly flagged real query.

Old judgments and proposed corrections are hidden from the reviewer. Synthetic
controls are excluded: no repeated control judging until a preferred answer.
"""
import argparse
import hashlib
import json
import sys
from subscription_work import ROOT, WORK
from subscription_match import paths, load, put

JUDGE = 'flag_review'


def prepare():
    packets = [load(p) for p in paths()]
    atoms = {a['index']: a for p in packets for a in p['query_atoms']}
    # Corrective stratum must finish before collecting its final immutable flags.
    required = [a for a in atoms.values() if a['attribution'] != 'speaker'
                or a['source_id'].startswith('synthetic-control-')]
    if any(not (WORK / 'matches/attribution' / (a['atom_id'] + '.json')).exists() for a in required):
        raise ValueError('Finish complete attribution audit before final flag collection')
    files = sorted({p for folder in [ROOT, WORK]
                    for pattern in ['match-*-audit-flags*.json', 'attribution-audit-flags*.json']
                    for p in folder.glob(pattern)})
    indices = set()
    for path in files:
        record = load(path)
        rows = record if isinstance(record, list) else record.get('flags')
        if not isinstance(rows, list):
            raise ValueError('Unrecognized explicit flag format')
        for row in rows:
            selected = [row['index']] if 'index' in row else row.get('indices')
            if not isinstance(selected, list):
                raise ValueError('Flag lacks explicit global query indices')
            for i in selected:
                if i not in atoms:
                    raise ValueError('Unknown flagged query index')
                if not atoms[i]['source_id'].startswith('synthetic-control-'):
                    indices.add(i)
    manifest = {'indices': sorted(indices),
                'reason': 'Complete collection of explicit annotator concerns before condition scores; one blind source review, not outcome-selected relabeling.',
                'flag_files_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    with (WORK / 'flag-review-manifest.json').open('x') as f:
        json.dump(manifest, f, indent=2)
        f.write('\n')
    return {'queries': len(indices), 'by_issue': {p['issue_sha256']: sum(a['index'] in indices for a in p['query_atoms']) for p in packets}}


def pending(packet):
    indices = set(load(WORK / 'flag-review-manifest.json')['indices'])
    return [a for a in packet['query_atoms'] if a['index'] in indices
            and not (WORK / 'matches' / JUDGE / (a['atom_id'] + '.json')).exists()]


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['prepare', 'show', 'save', 'status'])
    ap.add_argument('--issue')
    ap.add_argument('--count', type=int, default=24)
    ap.add_argument('--context-only', action='store_true')
    ap.add_argument('--queries-only', action='store_true')
    ap.add_argument('--reviewer', default='native-blind-flag-adjudication')
    args = ap.parse_args()
    if args.mode == 'prepare':
        print(json.dumps(prepare()))
        sys.exit(0)
    if args.mode == 'status':
        manifest = load(WORK / 'flag-review-manifest.json')
        print(json.dumps({'planned': len(manifest['indices']), 'completed': len(list((WORK / 'matches' / JUDGE).glob('*.json')))}))
        sys.exit(0)
    if not args.issue:
        ap.error('issue required')
    packet = load(WORK / 'match-packets' / (args.issue + '.json'))
    if args.mode == 'show':
        atoms = pending(packet)
        if not atoms:
            print('[]')
            sys.exit(0)
        out = {'issue_sha256': args.issue, 'question': packet['question'],
               'human_groups': [{k: v for k, v in g.items() if k in ['index', 'axis', 'stance', 'reason', 'uncertainty']} for g in packet['human_groups']],
               'participant_texts': [{k: v for k, v in s.items() if k in ['index', 'text']} for s in packet['participant_texts']],
               'query_atoms': [{k: v for k, v in a.items() if k in ['index', 'axis', 'stance', 'reason', 'attribution', 'extraction_audit_state', 'source_text']} for a in atoms[:args.count]]}
        if args.context_only:
            out.pop('query_atoms')
        if args.queries_only:
            out.pop('human_groups')
            out.pop('participant_texts')
        print(json.dumps(out, ensure_ascii=False))
    else:
        indices = set(load(WORK / 'flag-review-manifest.json')['indices'])
        allowed = {a['index'] for a in packet['query_atoms']} & indices
        fields = ['index', 'covers', 'unclear_covers', 'panel_contains', 'panel_status', 'panel_evidence', 'relevant', 'factual_review', 'grounded', 'complete', 'considered_group_count', 'notes']
        count = 0
        for row in json.load(sys.stdin):
            if isinstance(row, list):
                if len(row) != len(fields):
                    raise ValueError('Expected twelve fields')
                row = dict(zip(fields, row))
            if row['index'] not in allowed:
                raise ValueError('Not a flagged query in this issue')
            count += put(row, packet, JUDGE, args.reviewer)
        print(json.dumps({'saved': count}))

#!/usr/bin/env python3
"""Control-triggered complete non-speaker audit, with original votes hidden.

No semantic labels are computed here. Every non-speaker/unclear atom is reviewed,
plus the fixed blinded controls. Original A/B records are never overwritten.
"""
import argparse
import json
import sys
from subscription_work import ROOT, WORK
from subscription_match import load, paths, put

JUDGE = 'attribution'


def selected(atom):
    return atom['attribution'] != 'speaker' or atom['source_id'].startswith('synthetic-control-')


def status():
    output = {}
    for path in paths():
        packet = load(path)
        atoms = [a for a in packet['query_atoms'] if selected(a)]
        output[packet['issue_sha256']] = {
            'planned': len(atoms),
            'completed': sum((WORK / 'matches' / JUDGE / (a['atom_id'] + '.json')).exists() for a in atoms)}
    return output


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['show', 'save', 'status'])
    ap.add_argument('--issue')
    ap.add_argument('--count', type=int, default=24)
    ap.add_argument('--context-only', action='store_true')
    ap.add_argument('--queries-only', action='store_true')
    ap.add_argument('--reviewer', default='native-attribution-audit')
    args = ap.parse_args()
    if args.mode == 'status':
        print(json.dumps(status()))
        sys.exit(0)
    if not args.issue:
        ap.error('issue required')
    packet = load(WORK / 'match-packets' / (args.issue + '.json'))
    if args.mode == 'show':
        atoms = [a for a in packet['query_atoms'] if selected(a)
                 and not (WORK / 'matches' / JUDGE / (a['atom_id'] + '.json')).exists()]
        if not atoms:
            print('[]')
            sys.exit(0)
        output = {'issue_sha256': args.issue, 'question': packet['question'],
                  'human_groups': [{k: v for k, v in g.items()
                                    if k in ['index', 'axis', 'stance', 'reason', 'uncertainty']}
                                   for g in packet['human_groups']],
                  'participant_texts': [{k: v for k, v in s.items() if k in ['index', 'text']}
                                        for s in packet['participant_texts']],
                  'query_atoms': [{k: v for k, v in a.items()
                                   if k in ['index', 'axis', 'stance', 'reason', 'attribution',
                                            'extraction_audit_state', 'source_text']}
                                  for a in atoms[:args.count]]}
        if args.context_only:
            output.pop('query_atoms')
        if args.queries_only:
            output.pop('human_groups')
            output.pop('participant_texts')
        print(json.dumps(output, ensure_ascii=False))
    else:
        rows = json.load(sys.stdin)
        byindex = {a['index']: a for a in packet['query_atoms']}
        fields = ['index', 'covers', 'unclear_covers', 'panel_contains', 'panel_status',
                  'panel_evidence', 'relevant', 'factual_review', 'grounded', 'complete',
                  'considered_group_count', 'notes']
        count = 0
        for row in rows:
            if isinstance(row, list):
                if len(row) != len(fields):
                    raise ValueError('Expected twelve fields')
                row = dict(zip(fields, row))
            if row['index'] not in byindex or not selected(byindex[row['index']]):
                raise ValueError('Outside the complete prespecified attribution stratum')
            count += put(row, packet, JUDGE, args.reviewer)
        print(json.dumps({'saved': count, 'issues': status()}))

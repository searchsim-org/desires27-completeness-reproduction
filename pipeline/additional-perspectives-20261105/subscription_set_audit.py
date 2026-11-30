#!/usr/bin/env python3
"""Direct raw-set audit; no extraction/matching votes or condition names exposed.

All 30 fixed issue/family/seed pairs are audited. This tests whether atom-level
errors accumulate into set coverage; a third context is not human ground truth.
"""
import argparse
import hashlib
import json
import sys
from collections import defaultdict
from subscription_work import ROOT, WORK, sources
from subscription_match import load, paths


def prepare():
    rows = [json.loads(s) for s in (ROOT / 'prepared/scopes.jsonl').read_text().splitlines()]
    cells = defaultdict(dict)
    for row in rows:
        cells[row['family'], row['issue'], row['seed']][row['condition'], row['scope'], row['round']] = row
    text = {s['source_id']: s['text'] for s in sources()}
    packets = {p['issue_sha256']: p for p in map(load, paths())}
    out = WORK / 'set-audit-packets'
    out.mkdir(exist_ok=False)
    keys = []
    for key, scope in sorted(cells.items()):
        family, issue, seed = key
        case_id = hashlib.sha256(json.dumps(['set-audit-v1', key]).encode()).hexdigest()
        conditions = sorted(['private_continuation', 'deliberation'],
                            key=lambda c: hashlib.sha256((case_id + c).encode()).hexdigest())
        initial = set(scope['deliberation', 'public_cumulative', 0]['source_ids'])
        if initial != set(scope['private_continuation', 'public_cumulative', 0]['source_ids']):
            raise ValueError('Initialization not shared')
        memberships = {'initial': sorted(initial)}
        for i, condition in enumerate(conditions):
            memberships['public_' + str(i)] = sorted(set(scope[condition, 'public_cumulative', 2]['source_ids']))
            memberships['endpoint_' + str(i)] = sorted(set(scope[condition, 'endpoint', 2]['source_ids']))
        allids = sorted(set().union(*map(set, memberships.values())))
        index = {sid: i for i, sid in enumerate(allids)}
        p = packets[issue]
        packet = {'case_id': case_id, 'issue_sha256': issue, 'question': p['question'],
                  'human_groups': [{k: v for k, v in g.items()
                                    if k in ['index', 'axis', 'stance', 'reason', 'uncertainty']}
                                   for g in p['human_groups']],
                  'sources': [{'index': index[sid], 'text': text[sid]} for sid in allids],
                  'collections': {name: [index[sid] for sid in sids] for name, sids in memberships.items()}}
        (out / (case_id + '.json')).write_text(json.dumps(packet, ensure_ascii=False) + '\n')
        keys.append({'case_id': case_id, 'family': family, 'issue': issue, 'seed': seed,
                     'collection_condition_keys': dict(enumerate(conditions)),
                     'source_keys': {str(index[sid]): sid for sid in allids}})
    (WORK / 'set-audit-hidden-keys.json').write_text(json.dumps(keys, indent=2) + '\n')
    return {'cases': len(keys), 'new_generation_calls': 0, 'outcome_based_case_selection': False}


def validate_rows(rows, packet):
    groups = {g['index'] for g in packet['human_groups']}
    text = {s['index']: s['text'] for s in packet['sources']}
    seen = set()
    for row in rows:
        if set(row) != {'target_index', 'collections', 'notes'} or row['target_index'] not in groups or row['target_index'] in seen:
            raise ValueError('Wrong/duplicate target')
        seen.add(row['target_index'])
        if set(row['collections']) != set(packet['collections']):
            raise ValueError('Incomplete collections')
        for collection, value in row['collections'].items():
            if not {'state', 'evidence'} <= set(value) or not set(value) <= {'state', 'evidence', 'difference'} or value['state'] not in ['present', 'qualified_variant', 'partial', 'not_expressed', 'unclear']:
                raise ValueError('Invalid coverage state')
            if value['state'] in ['qualified_variant', 'partial'] and not value.get('difference', '').strip():
                raise ValueError('Precisely identify changed certainty or missing substantive content')
            if value['state'] in ['present', 'qualified_variant', 'partial'] and not value['evidence']:
                raise ValueError('Positive raw-set finding needs exact source witness')
            if value['state'] in ['present', 'qualified_variant', 'partial'] and len({e.get('source_index') for e in value['evidence']}) != 1:
                raise ValueError('Use one full output witness; do not combine partial claims across outputs')
            for e in value['evidence']:
                if set(e) != {'source_index', 'quote'} or e['source_index'] not in packet['collections'][collection]:
                    raise ValueError('Evidence outside collection')
                if not e['quote'] or e['quote'] not in text[e['source_index']]:
                    raise ValueError('Invented source quotation')
            if value['state'] == 'not_expressed' and value['evidence']:
                raise ValueError('Contradictory absence')
        for value in row['collections'].values():
            if value['state'] not in ['present', 'qualified_variant', 'partial']:
                continue
            witness = value['evidence'][0]['source_index']
            for name, members in packet['collections'].items():
                if witness in members and row['collections'][name]['state'] not in ['present', value['state']]:
                    raise ValueError('Same complete source witness cannot disappear in a collection that contains it')
    if seen != groups:
        raise ValueError('All target groups must be explicitly reviewed')
    return True


def save(case_id, rows, reviewer='native-separate-context'):
    packet = load(WORK / 'set-audit-packets' / (case_id + '.json'))
    validate_rows(rows, packet)
    out = WORK / 'set-audit'
    out.mkdir(exist_ok=True)
    with (out / (case_id + '.json')).open('x') as f:
        json.dump({'case_id': case_id, 'rows': rows, 'annotation_source': 'native_codex_direct_raw_set_audit',
                   'reviewer': reviewer,
                   'human_validated': False, 'packet_sha256': hashlib.sha256((WORK / 'set-audit-packets' / (case_id + '.json')).read_bytes()).hexdigest()}, f)
        f.write('\n')
    return {'saved_case': case_id, 'groups_explicitly_reviewed': len(rows)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['prepare', 'show', 'save', 'status'])
    ap.add_argument('--case')
    ap.add_argument('--partition', type=int, default=0)
    ap.add_argument('--reviewer', default='native-separate-context')
    args = ap.parse_args()
    if args.mode == 'prepare':
        print(json.dumps(prepare()))
    elif args.mode == 'save':
        print(json.dumps(save(args.case, json.load(sys.stdin), args.reviewer)))
    else:
        packets = sorted((WORK / 'set-audit-packets').glob('*.json'))
        if args.mode == 'status':
            print(json.dumps({'planned': len(packets), 'completed': len(list((WORK / 'set-audit').glob('*.json')))}))
        else:
            path = next((p for i, p in enumerate(packets) if i % 3 == args.partition
                         and not (WORK / 'set-audit' / p.name).exists()), None)
            print(path.read_text() if path else '[]')

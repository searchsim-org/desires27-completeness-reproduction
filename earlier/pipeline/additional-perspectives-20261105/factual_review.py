#!/usr/bin/env python3
"""Remote evidence packets and immutable factual-scope decisions.

This never decides semantic validity or verifies truth automatically. Excluded
semantic classes receive explicitly unassessed status, not a truth judgment.
"""
import argparse
import hashlib
import json
import sys
from subscription_work import ROOT, WORK


def load(path):
    return json.loads(path.read_text())


def prepare(issue):
    bank_path = WORK / 'candidate-catalogue-reviewed' / (issue + '.json')
    bank = load(bank_path)
    if not bank.get('independent_alias_audit_complete') or bank.get('packet_version') != 'attribution_inclusive':
        raise ValueError('Complete attribution-inclusive independent class review first')
    packet = load(WORK / 'candidate-packets-attribution-inclusive' / (issue + '.json'))
    atoms = {a['atom_id']: a for a in packet['candidates']}
    out = WORK / 'factual-review'
    out.mkdir(exist_ok=True)
    rows, excluded = [], 0
    for group in bank['groups']:
        cid = group['class_id']
        if group['panel_status'] != 'absent' or group['relevant'] != 'yes' or group['uncertainty'] != 'clear':
            record = {'class_id': cid, 'status': 'unresolved', 'sources': [],
                      'rationale': 'Factual truth not assessed: class is not a clear, relevant, panel-absent addition. This is procedural exclusion, not evidence that its claim is false.',
                      'reviewer': 'procedural-unassessed-semantic-exclusion',
                      'catalogue_sha256': hashlib.sha256(bank_path.read_bytes()).hexdigest()}
            path = out / (cid + '.json')
            if not path.exists():
                with path.open('x') as f:
                    json.dump(record, f)
                    f.write('\n')
            excluded += 1
            continue
        examples = {}
        for aid in group['member_atom_ids']:
            atom = atoms[aid]
            examples.setdefault(atom['source_id'], {'source_id': atom['source_id'],
                                'source_text': atom['source_text'], 'atoms': []})['atoms'].append(
                {k: atom[k] for k in ['atom_id', 'axis', 'stance', 'reason', 'attribution']})
        rows.append({'class_id': cid, 'claim': group['claim'],
                     'empirical_status_proposal': group['empirical_status'],
                     'empirical_claims_proposal': group['empirical_claims'],
                     'semantic_review_notes': group['notes'],
                     'source_examples': list(examples.values())})
    directory = WORK / 'factual-review-packets'
    directory.mkdir(exist_ok=True)
    with (directory / (issue + '.json')).open('x') as f:
        json.dump({'issue_sha256': issue, 'question': packet['question'], 'classes': rows,
                   'catalogue_sha256': hashlib.sha256(bank_path.read_bytes()).hexdigest()}, f, ensure_ascii=False)
        f.write('\n')
    return {'issue': issue, 'classes_requiring_scope_review': len(rows), 'procedurally_unassessed_excluded_classes': excluded}


def save(issue, rows, reviewer):
    packet = load(WORK / 'factual-review-packets' / (issue + '.json'))
    allowed = {g['class_id'] for g in packet['classes']}
    for row in rows:
        if set(row) != {'class_id', 'status', 'sources', 'rationale'} or row['class_id'] not in allowed:
            raise ValueError('Unknown factual class or fields')
        if row['status'] not in ['not_required', 'verified', 'unresolved', 'contradicted']:
            raise ValueError('Invalid factual status')
        if not isinstance(row['rationale'], str) or not row['rationale'].strip() or not isinstance(row['sources'], list):
            raise ValueError('Explicit scoped rationale and sources array required')
        if row['status'] in ['verified', 'contradicted'] and not row['sources']:
            raise ValueError('Model confidence is not independent factual evidence')
        for source in row['sources']:
            if not {'url', 'title', 'locator', 'scope'} <= set(source) or not source['url'].startswith('https://'):
                raise ValueError('Need primary-source URL, title, location and precise support/limitation')
        record = {**row, 'reviewer': reviewer, 'catalogue_sha256': packet['catalogue_sha256']}
        with (WORK / 'factual-review' / (row['class_id'] + '.json')).open('x') as f:
            json.dump(record, f, ensure_ascii=False)
            f.write('\n')
    return {'saved': len(rows)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['prepare', 'show', 'save'])
    ap.add_argument('--issue', required=True)
    ap.add_argument('--start', type=int, default=0)
    ap.add_argument('--count', type=int, default=3)
    ap.add_argument('--reviewer', default='source-grounded-primary-evidence-review')
    args = ap.parse_args()
    if args.mode == 'prepare':
        print(json.dumps(prepare(args.issue)))
    elif args.mode == 'save':
        print(json.dumps(save(args.issue, json.load(sys.stdin), args.reviewer)))
    else:
        packet = load(WORK / 'factual-review-packets' / (args.issue + '.json'))
        packet['class_count'] = len(packet['classes'])
        packet['classes'] = packet['classes'][args.start:args.start + args.count]
        print(json.dumps(packet, ensure_ascii=False))

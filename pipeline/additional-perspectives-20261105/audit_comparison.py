#!/usr/bin/env python3
"""Compare complete atomic judgments with independent direct raw-set audit.

Disagreement is not automatically an error by one party. Concordance is an
automated sensitivity, never a truth bound. Original records remain untouched.
"""
import argparse
import json
import platform
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def run(root, coverage_directory, output, set_audit_directory=None, atomic_channel=None):
    work = root / 'subscription-full'
    keys = load(work / 'set-audit-hidden-keys.json')
    if len(keys) != 30:
        raise ValueError('All 30 fixed development pairs required')
    audits = {}
    for key in keys:
        path = (set_audit_directory or work / 'set-audit') / (key['case_id'] + '.json')
        if not path.exists():
            raise ValueError('Full raw-set audit must finish before aggregate comparison')
        record = load(path)
        audits[key['family'], key['issue'], key['seed']] = (key, record)
    original = [json.loads(s) for s in (coverage_directory / 'scope-coverage.jsonl').read_text().splitlines()]
    records, comparisons = [], []
    for r in original:
        if r['sensitivity'] not in ['role_aware', 'clear_frame']:
            continue
        if r['scope'] == 'public_cumulative' and r['round'] == 1:
            continue
        key, audit = audits[r['family'], r['issue'], r['seed']]
        collection_index = next(i for i, c in key['collection_condition_keys'].items() if c == r['condition'])
        if r['scope'] == 'public_cumulative' and r['round'] == 0:
            collection = 'initial'
        else:
            prefix = 'public' if r['scope'] == 'public_cumulative' else 'endpoint'
            collection = prefix + '_' + str(collection_index)
        targets = set(r['denominator'])
        states = {row['target_index']: row['collections'][collection]['state'] for row in audit['rows']}
        if not targets <= set(states):
            raise ValueError('Unreviewed target cannot become absence')
        raw = {i for i in targets if states[i] == 'present'}
        raw_unclear = {i for i in targets if states[i] == 'unclear'}
        qualified = {i for i in targets if states[i] == 'qualified_variant'}
        partial = {i for i in targets if states[i] == 'partial'}
        not_expressed = {i for i in targets if states[i] == 'not_expressed'}
        if 'channel_sets' in r:
            if atomic_channel is None:
                raise ValueError('Corrected multi-channel coverage requires explicit --atomic-channel')
            atomic = set(r['channel_sets'][atomic_channel])
        else:
            if atomic_channel not in [None, 'same_witness']:
                raise ValueError('Requested atomic channel not present')
            atomic = set(r['same_witness'])
        concordant = atomic & raw
        metadata = {k: r[k] for k in ['scope_id', 'family', 'issue', 'seed', 'condition',
                                      'round', 'scope', 'axis', 'frame']}
        metadata['sensitivity'] = 'raw_set_audit' + ('_clear_frame' if r['sensitivity'] == 'clear_frame' else '')
        records.append({**metadata, 'denominator': r['denominator'],
                        'channel_sets': {('atomic_expression' if 'channel_sets' in r else 'atomic_consensus'): sorted(atomic),
                                         'direct_raw_set': sorted(raw),
                                         'epistemic_tolerance': sorted(raw | qualified),
                                         'concordant': sorted(concordant)}})
        comparisons.append({**metadata, 'denominator_count': len(targets),
                            ('atomic_expression_count' if 'channel_sets' in r else 'atomic_consensus_count'): len(atomic), 'raw_set_count': len(raw),
                            'concordant_count': len(concordant),
                            'atomic_hit_raw_not_expressed': len(atomic & not_expressed),
                            'atomic_hit_qualified_variant': len(atomic & qualified),
                            'atomic_hit_partial': len(atomic & partial),
                            'atomic_hit_raw_unclear': len(atomic & raw_unclear),
                            ('raw_hit_atomic_not_matched' if 'channel_sets' in r else 'raw_hit_atomic_not_consensus'): len(raw - atomic),
                            'raw_unclear_count': len(raw_unclear),
                            'raw_qualified_variant_count': len(qualified),
                            'raw_partial_count': len(partial)})
    output.mkdir(exist_ok=False)
    with (output / 'scope-coverage.jsonl').open('w') as f:
        for r in records:
            f.write(json.dumps(r) + '\n')
    with (output / 'set-audit-disagreements.json').open('w') as f:
        json.dump({'records': comparisons,
                   'atomic_channel': atomic_channel or 'same_witness',
                   'set_audit_directory': str(set_audit_directory or work / 'set-audit'),
                   'interpretation': 'Raw-set disagreement is not certified pair-label error. Same-family independent contexts cannot establish human or factual ground truth.'}, f, indent=2)
        f.write('\n')
    return {'complete_cases': len(keys), 'compared_scope_frames': len(records)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--coverage-directory', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--set-audit-directory', type=Path)
    ap.add_argument('--atomic-channel')
    a = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Raw-data processing remains remote')
    print(json.dumps(run(a.root, a.coverage_directory, a.output, a.set_audit_directory, a.atomic_channel)))

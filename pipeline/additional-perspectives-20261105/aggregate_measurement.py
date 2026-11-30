#!/usr/bin/env python3
"""Descriptive paired summaries. No agent-level tests or semantic judgments."""
import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from scoped_measurement import transitions


def average(values):
    values = list(values)
    if any(v is None for v in values):
        return None
    return statistics.mean(values)


def describe(values):
    values = list(values)
    valid = [v for v in values if v is not None]
    return {'cells': len(values), 'defined_cells': len(valid),
            'mean': statistics.mean(valid) if valid else None,
            'median': statistics.median(valid) if valid else None,
            'min': min(valid) if valid else None, 'max': max(valid) if valid else None,
            'positive': sum(v > 0 for v in valid), 'zero': sum(v == 0 for v in valid),
            'negative': sum(v < 0 for v in valid)}


def project(record, judge):
    if 'channel_sets' in record:
        return record['channel_sets'][judge]
    return record['same_witness'] if judge == 'same_witness' else record['covered'][judge]


def run(directory):
    rows = [json.loads(s) for s in (directory / 'scope-coverage.jsonl').read_text().splitlines()]
    bycell = defaultdict(dict)
    for r in rows:
        key = tuple(r[k] for k in ['family', 'issue', 'seed', 'frame', 'axis', 'sensitivity'])
        stage = (r['condition'], r['scope'], r['round'])
        if stage in bycell[key]:
            raise ValueError('Duplicate condition scope')
        bycell[key][stage] = r
    details = []
    for key, scopes in bycell.items():
        family, issue, seed, frame, axis, sensitivity = key
        metadata = dict(zip(['family', 'issue', 'seed', 'frame', 'axis', 'sensitivity'], key))
        channels = next(iter(scopes.values())).get('channel_sets', {'a': [], 'b': [], 'same_witness': []})
        for judge in channels:
            initial = {c: scopes[c, 'public_cumulative', 0] for c in ['private_continuation', 'deliberation']}
            if initial['private_continuation']['denominator'] != initial['deliberation']['denominator']:
                raise ValueError('Mismatched initial target frame')
            if project(initial['private_continuation'], judge) != project(initial['deliberation'], judge):
                raise ValueError('Shared initialization must yield identical coverage')
            n = len(initial['private_continuation']['denominator'])
            sides = {}
            for condition in ['private_continuation', 'deliberation']:
                i = project(initial[condition], judge)
                p = project(scopes[condition, 'public_cumulative', 2], judge)
                e = project(scopes[condition, 'endpoint', 2], judge)
                t = transitions(i, p, e)
                values = {'initial_count': len(i), 'public_count': len(p), 'endpoint_count': len(e),
                          **{k + '_count': len(v) for k, v in t.items()},
                          'initial_retention_fraction': len(t['initial_retained']) / len(i) if i else None,
                          'public_new_retention_fraction': len(t['public_new_retained']) / len(t['public_new']) if t['public_new'] else None}
                values['endpoint_coverage'] = len(e) / n if n else None
                values['public_coverage'] = len(p) / n if n else None
                if 'unresolved_candidate_class_ids' in initial[condition]:
                    values['initial_unresolved_candidate_count'] = len(initial[condition]['unresolved_candidate_class_ids'])
                    values['public_unresolved_candidate_count'] = len(scopes[condition, 'public_cumulative', 2]['unresolved_candidate_class_ids'])
                    values['endpoint_unresolved_candidate_count'] = len(scopes[condition, 'endpoint', 2]['unresolved_candidate_class_ids'])
                sides[condition] = values
            difference = {k: sides['deliberation'][k] - sides['private_continuation'][k]
                          if sides['deliberation'][k] is not None and sides['private_continuation'][k] is not None else None
                          for k in sides['deliberation']}
            details.append({**metadata, 'judge': judge, 'denominator': n,
                            'private': sides['private_continuation'], 'discussion': sides['deliberation'],
                            'discussion_minus_private': difference})
    groups = defaultdict(list)
    for r in details:
        group = tuple(r[k] for k in ['frame', 'axis', 'sensitivity', 'judge'])
        groups[group].append(r)
    summaries = []
    for key, records in groups.items():
        byissue = defaultdict(list)
        for r in records:
            byissue[r['issue']].append(r)
        # Equal topic weight; within-topic averaging over the six fixed family/seed settings.
        issue_means = {issue: {m: average(r['discussion_minus_private'][m] for r in rs)
                               for m in rs[0]['discussion_minus_private']}
                       for issue, rs in byissue.items()}
        summaries.append({**dict(zip(['frame', 'axis', 'sensitivity', 'judge'], key)),
                          'issue_means': issue_means,
                          'equal_issue_summary': {m: describe(x[m] for x in issue_means.values())
                                                  for m in records[0]['discussion_minus_private']},
                          'fixed_setting_cell_summary': {m: describe(r['discussion_minus_private'][m] for r in records)
                                                         for m in records[0]['discussion_minus_private']}})
    return {'paired_cells': details, 'summaries': summaries,
            'interpretation': 'Descriptive five-issue development comparison. Positive difference favors discussion for coverage/count/retention; positive missing-count means more omissions. No independent-agent, cell-level, or population inference. Fractions with empty denominators remain undefined.'}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--directory', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    result = run(args.directory)
    with args.output.open('x') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
    print(json.dumps({'paired_records': len(result['paired_cells']), 'summary_records': len(result['summaries'])}))

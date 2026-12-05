"""Independently reconcile the completed aggregate; never read raw cases."""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'results/parallel-rq-closure-20261120'


def close(a, b):
    assert math.isclose(a, b, abs_tol=1e-9), (a, b)


def main():
    path = ROOT / 'corrected-hosted-results.json'
    report = json.loads(path.read_text())
    assert report['status'] == 'complete corrected replay-v3 BASIC hosted review'
    assert report['logical_natural_pairs'] == 1674
    assert report['logical_controls'] == 21
    assert report['unique_annotation_cases'] == 1693
    assert sum(report['natural_grade_counts'].values()) == 1674
    assert sum(report['unique_case_grade_counts'].values()) == 1693
    assert not any(report[k] for k in ['old_zero_pooled', 'measurement_gate_released',
                                       'reserved_questions_opened', 'manuscript_modified', 'overleaf_synced'])
    controls = report['controls']
    control_ids = {r['case_id'] for r in controls}
    assert len(control_ids) == 19
    for cid in control_ids:
        assert len({(r['expected'], r['observed']) for r in controls if r['case_id'] == cid}) == 1
    summary = {
        'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'natural_grade_counts': report['natural_grade_counts'],
        'logical_controls': {'n': len(controls), 'exact': sum(r['exact_pass'] for r in controls),
                             'false_full': sum(r['false_full'] for r in controls)},
        'unique_controls': {'n': len(control_ids),
                            'exact': sum(next(r for r in controls if r['case_id'] == cid)['exact_pass'] for cid in control_ids)},
        'frames': {},
        'interpretation': 'Equal-question descriptive development effects; U ranges are not confidence intervals or truth bounds.'
    }
    for key in ['original_reference_frame', 'known_map_flag_sensitivity']:
        frame = report[key]
        assert frame['questions'] == 5 and frame['repetitions'] == [1, 2]
        frame_summary = {'reference_count': frame['reference_count'], 'coverage': [], 'contrasts': []}
        for metric in ['full', 'substantive']:
            for condition in ['private', 'ordinary', 'direct']:
                rows = [r for r in frame['coverage'] if r['metric'] == metric and r['condition'] == condition]
                assert {r['fold'] for r in rows} == set(range(5))
                assert sum(r['reference_count'] for r in rows) == frame['reference_count']
                frame_summary['coverage'].append({'metric': metric, 'condition': condition,
                    'lower_percent': sum(r['lower_percent'] for r in rows)/5,
                    'upper_percent': sum(r['upper_percent'] for r in rows)/5})
        for contrast in frame['contrasts']:
            rows = [r for r in frame['paired_question_means']
                    if r['metric'] == contrast['metric'] and r['comparison'] == contrast['comparison']]
            assert {r['fold'] for r in rows} == set(range(5))
            for bound in ['lower_pp', 'upper_pp']:
                close(sum(r[bound] for r in rows)/5, contrast[bound])
                for loo in contrast['leave_one_question_out']:
                    close(sum(r[bound] for r in rows if r['fold'] != loo['excluded_fold'])/4, loo[bound])
            rep_means = []
            for repetition in [1, 2]:
                rep_rows = [r for r in contrast['per_question_run'] if r['repetition'] == repetition]
                assert {r['fold'] for r in rep_rows} == set(range(5))
                rep_means.append({'repetition': repetition,
                                  'lower_pp': sum(r['lower_pp'] for r in rep_rows)/5,
                                  'upper_pp': sum(r['upper_pp'] for r in rep_rows)/5})
            # Aggregating canonical unknown cases before bounding may narrow ranges.
            assert contrast['lower_pp'] >= sum(r['lower_pp'] for r in rep_means)/2 - 1e-9
            assert contrast['upper_pp'] <= sum(r['upper_pp'] for r in rep_means)/2 + 1e-9
            frame_summary['contrasts'].append({k: contrast[k] for k in ['metric', 'comparison', 'lower_pp', 'upper_pp']} |
                {'per_run': rep_means,
                 'positive_questions': sum(r['lower_pp'] > 1e-9 for r in rows),
                 'negative_questions': sum(r['upper_pp'] < -1e-9 for r in rows),
                 'loo_min_lower_pp': min(r['lower_pp'] for r in contrast['leave_one_question_out']),
                 'loo_max_upper_pp': max(r['upper_pp'] for r in contrast['leave_one_question_out'])})
        summary['frames'][key] = frame_summary
    target = ROOT / 'corrected-summary.json'
    target.write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()

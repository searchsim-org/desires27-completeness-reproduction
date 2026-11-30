#!/usr/bin/env python3
"""Remote-only, fail-closed fixed analysis after every source review finishes.

No new generations or annotation calls; no outcome-based branch selection.
Output directory must be new. All output families are retained regardless of sign.
"""
import argparse
import hashlib
import json
import platform
from pathlib import Path


def run(root, output):
    from review_integrity import run as integrity
    from reviewed_expression import load_reviewed_data, run as expression
    from scoped_measurement import run as original
    from pair_sensitivity import run as pairs
    from additional_outcomes import run as additions
    from audit_comparison import run as compare
    from aggregate_measurement import run as aggregate

    if output.exists():
        raise ValueError('Use a new immutable analysis directory')
    # Both gates precede creation of an output directory or any effect scores.
    verified = integrity(root, require_sets=True)
    _, original_rows, _, _ = load_reviewed_data(root)
    code = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(__file__).parent.glob('*.py'))}
    output.mkdir()
    (output / 'pre-score-integrity.json').write_text(json.dumps(verified, indent=2) + '\n')
    (output / 'analysis-code-sha256.json').write_text(json.dumps(code, indent=2) + '\n')
    work = root / 'subscription-full'
    reports = {}

    def execute(name, fn):
        directory = output / name
        reports[name] = fn(directory)
        result = aggregate(directory)
        (output / (name + '-aggregate.json')).write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps({'completed': name, 'paired_records': len(result['paired_cells'])}), flush=True)

    execute('original-instrument', lambda d: original(root, d, prefetched_matches=original_rows))
    execute('reviewed-expression', lambda d: expression(root, d))
    execute('original-parent-conjunction', lambda d: pairs(root, d, reviewed=False, prefetched_matches=original_rows))
    execute('reviewed-parent-conjunction', lambda d: pairs(root, d, reviewed=True))
    execute('original-additional-claims', lambda d: additions(root, d, reviewed=False, prefetched_matches=original_rows))
    execute('reviewed-additional-claims', lambda d: additions(root, d, reviewed=True))
    for label, directory in [('original', work / 'set-audit'), ('reviewed', work / 'set-audit-reviewed')]:
        execute(label + '-raw-set-comparison', lambda d, directory=directory:
                compare(root, output / 'reviewed-expression', d,
                        set_audit_directory=directory, atomic_channel='reviewed_all_expression'))
    (output / 'completed.json').write_text(json.dumps({
        'status': 'all_fixed_analyses_completed', 'analyses': reports,
        'new_generations': 0, 'new_paid_API_calls': 0,
        'untouched_issue_outcomes_evaluated': False,
        'interpretation': 'Descriptive development results. Original failed-control judgments remain diagnostics. '
                          'Corrective reviews are single contexts. No human validation or truth bounds claimed.'}, indent=2) + '\n')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Raw-data processing must remain remote')
    run(a.root, a.output)

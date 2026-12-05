"""Close the pilot from saved responses only; no new API or primary score changes."""
import hashlib, json, pathlib
from recovery import recover

OUT = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118/component-measurement-gate-v2')
MODELS = ['deepseek-flash', 'claude-sonnet-5-5']


def main():
    packet = json.loads((OUT / 'controls.remote.json').read_text()); results = []
    for model in MODELS:
        errors = []
        for case in packet['public']:
            raw = json.loads((OUT / ('controls-' + case['id'] + '-' + model + '.raw.remote.json')).read_text())
            row = recover(raw['text'], case); gold = packet['expected'][case['id']]
            for c, expected in gold['components'].items():
                if row['components'][c] is not expected: errors.append({'case': gold['name'], 'unit': c, 'observed': row['components'][c]})
            if row['whole'] is not gold['whole']: errors.append({'case': gold['name'], 'unit': 'whole', 'observed': row['whole']})
        results.append({'model': model, 'cases': len(packet['public']), 'all_judgments_correct_after_envelope_recovery': not errors, 'errors': errors})
    summary = {'results': results, 'new_API_calls': 0, 'original_strict_summary_preserved': True,
               'frozen_gate_result_replaced': False, 'no_natural_scoring_triggered': True,
               'recovery_scope': 'Remove surrounding prose, or collapse identical atomic component/whole votes. Reject conflicting votes or nonexact evidence.'}
    (OUT / 'control-envelope-recovery-summary.json').write_text(json.dumps(summary, indent=2))
    audit = json.loads((OUT / 'reference-audit.remote.json').read_text())
    flags = [{k: v for k, v in r.items() if k != 'reason'} for r in audit]
    (OUT / 'reference-audit-flags.json').write_text(json.dumps({'references': flags, 'raw_reason_text_exported': False}, indent=2))
    names = ['preparation-summary.json', 'progress.json', 'control-summary.json', 'reference-summary.json', 'gate-summary.json',
             'control-envelope-recovery-summary.json', 'reference-audit-flags.json']
    receipt = {'artifact_sha256': {n: hashlib.sha256((OUT / n).read_bytes()).hexdigest() for n in names},
               'raw_processing_remote': True, 'no_new_API_calls_for_closure': True,
               'post_gate_code_sha256': {n: hashlib.sha256((pathlib.Path(__file__).parent / n).read_bytes()).hexdigest() for n in ['close.py', 'recovery.py']}}
    (OUT / 'aggregate-receipt.json').write_text(json.dumps(receipt, indent=2)); print(json.dumps(summary))


if __name__ == '__main__': main()

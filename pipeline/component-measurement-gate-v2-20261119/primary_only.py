"""Separate primary-reference diagnostic; never converts the component gate to a pass."""
from study_prompts import prompt as _prompt
import collections, hashlib, json, os, pathlib
import pilot
from recovery import recover

BASE = pilot.BASE
SOURCE = BASE / 'component-measurement-gate-v2'
OUT = BASE / 'primary-only-transport-check-v1'
MODELS = pilot.MODELS
RUBRIC = _prompt('component-measurement-gate-v2-20261119', 'primary_only.10.9')


def main():
    assert os.environ.get('SLURM_JOB_ID')
    assert not OUT.exists(), 'One frozen execution only; no blind retry'
    control = json.loads((SOURCE / 'control-envelope-recovery-summary.json').read_text())
    assert all(r['all_judgments_correct_after_envelope_recovery'] for r in control['results'])
    old_gate = json.loads((SOURCE / 'gate-summary.json').read_text())
    assert old_gate['execution_complete'] and not old_gate['natural_run']
    cases = json.loads((SOURCE / 'natural-inputs.remote.json').read_text()); assert len(cases) == 10
    OUT.mkdir()
    freeze = {'date': '2026-11-19', 'version': 'primary-only-transport-check-v1', 'pairs': 10,
        'reason': _prompt('component-measurement-gate-v2-20261119', 'primary_only.23.18'),
        'selection': 'All ten frozen v2 natural pairs, not scored by v2 because its decomposition prerequisite failed. No replacement or old-label selection.',
        'caps': {'anthropic': .09, 'deepseek': .05}, 'rubric': RUBRIC,
        'gate': 'All ten resolved by both judges; >=90% agreement; at least two agreed positives and two agreed negatives for a nondegenerate preliminary diagnostic pass. Not accuracy or reserve clearance.',
        'control_basis': 'Same whole-reference semantics tested in 21 synthetic cases per family; valid votes recovered without inference in two syntax variants. No independent claim that a new prompt is already validated.',
        'no_semantic_retries': True, 'component_scores_computed': False, 'component_gate_replaced': False,
        'reserved_questions_opened': False, 'manuscript_modified': False, 'overleaf_synced': False,
        'input_sha256': hashlib.sha256((SOURCE / 'natural-inputs.remote.json').read_bytes()).hexdigest(),
        'code_sha256': {n: hashlib.sha256((pathlib.Path(__file__).parent / n).read_bytes()).hexdigest() for n in ['primary_only.py', 'pilot.py', 'measurement.py', 'recovery.py']}}
    pilot.save(OUT / 'freeze.json', freeze)
    pilot.save(OUT / 'preparation-summary.json', {k: v for k, v in freeze.items() if k != 'rubric'})
    pilot.OUT = OUT; pilot.CAPS = freeze['caps']
    pilot.save(OUT / 'budget.json', {'providers': {p: {'cap': cap, 'charged_or_reserved': 0.} for p, cap in pilot.CAPS.items()}, 'requests': {}})
    labels = {}; summary = {'execution_complete': False, 'component_gate_replaced': False,
                           'component_scores_computed': False, 'cleared_for_reserve': False,
                           'manuscript_modified': False, 'overleaf_synced': False}
    try:
        for model in MODELS:
            labels[model] = {}
            for case in cases:
                public = {'target': case['target'], 'outputs': case['outputs']}
                raw = pilot.call(model, RUBRIC + '\nDATA:\n' + json.dumps(public), 1024, 'primary-only-' + case['id'])
                # One assessment unit for the WHOLE reference; not a declaration that it is one claim.
                evidence_case = case | {'components': [{'c': 'whole', 'text': case['target']}]}
                result = recover(raw['text'], evidence_case)
                labels[model][case['id']] = {'whole': result['whole'], 'errors': result['errors'], 'stop': raw['stop']}
            pilot.save(OUT / (model + '.decisions.remote.json'), labels[model])
        counts = collections.Counter(); rows = []
        for case in cases:
            a, b = [labels[m][case['id']]['whole'] for m in MODELS]
            counts['pairs'] += 1
            if a is None or b is None: counts['unresolved'] += 1
            elif a != b: counts['disagreed'] += 1
            elif a: counts['agreed_positive'] += 1
            else: counts['agreed_negative'] += 1
            rows.append({'case_hash': case['id'], 'votes': {m: labels[m][case['id']]['whole'] for m in MODELS}})
        counts['agreed'] = counts['agreed_positive'] + counts['agreed_negative']
        summary.update(execution_complete=True, counts=dict(counts), rows=rows,
            preliminary_consistency_passed=counts['unresolved'] == 0 and counts['agreed'] >= 9 and counts['agreed_positive'] >= 2 and counts['agreed_negative'] >= 2,
            accuracy_established=False, treatment_effect_estimated=False)
    except Exception as e:
        summary.update(error_type=type(e).__name__, no_retry=True)
    summary['stage_budget'] = json.loads((OUT / 'budget.json').read_text())['providers']
    summary['global_budget'] = json.loads((pilot.API / 'pilot-budget.json').read_text())['providers']
    pilot.save(OUT / 'summary.json', summary)
    print(json.dumps({k: v for k, v in summary.items() if k != 'rows'}))


if __name__ == '__main__': main()

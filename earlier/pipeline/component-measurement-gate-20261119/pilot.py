"""Remote-only, one-shot component gate; no manuscript or reserve access."""
from study_prompts import prompt as _prompt
import collections, hashlib, json, os, pathlib, sqlite3, sys

BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
OLD = BASE / 'five-milestone-measurement-v3'
OUT = BASE / 'component-measurement-gate-v1'
API = BASE.parent / 'frontier-followup-20261117'
sys.path.insert(1, str(API / 'code'))
from run import Client, reserve, digest, provider, parse_json
from rubric import RUBRIC, DECOMPOSE, AUDIT, controls
from scoring import project

MODELS = ['deepseek-flash', 'claude-sonnet-5-5']
CAPS = {'anthropic': .24, 'deepseek': .25}


def save(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2))
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def body_for(model, prompt, cap):
    body = {'model': model, 'max_tokens': cap, 'messages': [{'role': 'user', 'content': prompt}]}
    if provider(model) == 'anthropic':
        body['output_config'] = {'effort': 'low'}
    else:
        body['thinking'] = {'type': 'disabled'}
    return body


def call(model, prompt, cap, phase):
    p = OUT / (phase + '-' + model + '.raw.remote.json')
    if p.exists():
        return json.loads(p.read_text())
    client = Client()
    tag = 'component-measurement-gate-v1:' + phase + ':' + model
    body = body_for(model, prompt, cap)
    request_key = digest([tag, body])
    global_ledger = json.loads(client.ledger.read_text())
    cached = global_ledger['calls'].get(request_key, {}).get('status') == 'completed'
    amount = 0 if cached else reserve(body, model)
    prov = provider(model)
    budget_path = OUT / 'budget.json'
    budget = json.loads(budget_path.read_text())
    assert request_key not in budget['requests'], 'Previous uncertain request retained; no blind retry'
    if budget['providers'][prov]['charged_or_reserved'] + amount > CAPS[prov]:
        raise RuntimeError('Local gate budget reservation refused')
    budget['providers'][prov]['charged_or_reserved'] += amount
    budget['requests'][request_key] = {'phase': phase, 'model': model, 'amount': amount, 'state': 'reserved'}
    save(budget_path, budget)
    response = client.call(model, prompt, cap, tag)
    actual = 0 if cached else response['cost_upper_usd']
    assert actual <= amount or cached
    budget['providers'][prov]['charged_or_reserved'] += actual - amount
    budget['requests'][request_key].update(amount=actual, state='completed')
    save(budget_path, budget)
    save(p, response)
    return response


def prepare():
    if (OUT / 'freeze.json').exists():
        freeze = json.loads((OUT / 'freeze.json').read_text())
        for name, expected in freeze['code_sha256'].items():
            assert sha(pathlib.Path(__file__).parent / name) == expected
        return
    OUT.mkdir(exist_ok=False)
    plan = json.loads((OLD / 'plan.remote.json').read_text())
    frame_index = {(f['metadata']['fold'], f['metadata']['selector'], f['metadata']['stage']): f
                   for f in plan['frames'] if f['metadata']['kind'] == 'primary'}
    primary = {}
    for task in plan['tasks']:
        d = json.loads((OLD / 'decisions' / (task['task_id'] + '.json')).read_text())
        for row in d['decisions']:
            primary[task['frame_id'], row['id']] = row
    ledger = json.loads((API / 'pilot-budget.json').read_text())
    keys = [k for k, v in ledger['calls'].items() if v.get('tag') == 'five-milestones:blinded-contrast-audit-v1']
    assert len(keys) == 1
    old_response = json.loads((API / 'calls' / (keys[0] + '.json')).read_text())
    old_public = json.loads(old_response['prompt'].split('\nDATA:\n', 1)[1])
    old_tids = {t['id'] for source in old_public for t in source['targets']}
    reviewed = json.loads((OLD / 'contrast-audit-recovered-decisions.remote.json').read_text())
    gen = json.loads((BASE / 'facilitator-replay-v3/plan.json').read_text())
    choices = collections.defaultdict(list)
    for cell in gen['cells']:
        for ref in plan['references'][cell['issue']]['references']:
            has_disagreement = False
            sampled = False
            for condition in ['ordinary', 'facilitated']:
                tid = digest(['audit-target', cell['fold'], cell['selector'], condition, ref['id']])[:24]
                if tid not in old_tids:
                    continue
                sampled = True
                old = primary.get((frame_index[cell['fold'], cell['selector'], 'final_' + condition]['frame_id'], ref['id']))
                if old and not old['unresolved'] and not old['full'] and reviewed.get(tid, {}).get('verdict') == 'faithful':
                    has_disagreement = True
            if sampled:
                choices[cell['fold']].append((not has_disagreement, digest(['gate-unit', cell['fold'], cell['selector'], ref['id']]), cell, ref))
    assert set(choices) == set(range(5))
    database = sqlite3.connect('file:' + str(BASE / 'facilitator-replay-v3/outputs/final-qwen.sqlite') + '?mode=ro', uri=True)
    outputs = {key: json.loads(payload) for key, payload in database.execute('select request_key,payload from events')}
    database.close()
    references, natural, metadata = [], [], []
    for fold in range(5):
        no_disagreement, _, cell, ref = min(choices[fold], key=lambda x: x[:2])
        rid = digest(['gate-reference', fold, cell['selector'], ref['id']])[:16]
        references.append({'id': rid, 'text': ref['text']})
        for condition in ['ordinary', 'facilitated']:
            event_id = digest({'stage': 'final', 'issue': cell['issue'], 'candidate': None,
                               'selector': cell['selector'], 'condition': condition})
            response = outputs[event_id]
            assert response['identity']['issue'] == cell['issue'] and not response['references_used']
            cid = digest(['gate-case', fold, cell['selector'], condition, ref['id']])[:16]
            natural.append({'id': cid, 'reference_id': rid, 'outputs': {'0': response['text']}, 'target': ref['text']})
            metadata.append({'id': cid, 'fold': fold, 'selector': cell['selector'], 'condition': condition,
                             'reference_id': rid, 'reference_disagreement_enriched': not no_disagreement,
                             'source_payload_sha256': digest(response)})
    public, expected = controls()
    public.sort(key=lambda x: x['id'])
    natural.sort(key=lambda x: x['id'])
    save(OUT / 'references.remote.json', references)
    save(OUT / 'natural-inputs.remote.json', natural)
    save(OUT / 'natural-metadata.remote.json', metadata)
    save(OUT / 'controls.remote.json', {'public': public, 'expected': expected})
    freeze = {'version': 'component-measurement-gate-v1', 'date': '2026-11-19',
              'hypotheses_changed': False, 'reserved_questions_opened': False,
              'models': MODELS, 'local_budget_caps': CAPS,
              'selection': _prompt('component-measurement-gate-20261119', 'pilot.133.27'),
              'references': 5, 'natural_pairs': 10, 'synthetic_cases': len(public),
              'reference_disagreement_questions': sum(any(m['reference_disagreement_enriched'] for m in metadata if m['fold'] == f) for f in range(5)),
              'component_construction': 'DeepSeek reference-only decomposition; one Sonnet entailment/completeness/nonredundancy audit, without source outputs or old labels.',
              'gates': {'synthetic': 'Both judges: every expected whole/component decision resolved and correct, with exact evidence for yes.',
                        'reference': 'All five decompositions structurally valid; Sonnet accepts all components, completeness and nonredundancy.',
                        'natural': 'Only if synthetic/reference gates pass. All ten pairs resolved; component agreement >=90%; whole agreement >=90%. This is a preliminary consistency check, not accuracy or reserve clearance.'},
              'no_semantic_retries': True, 'no_primary_labels_replaced': True,
              'raw_processing_remote': True, 'manuscript_modified': False, 'overleaf_synced': False,
              'code_sha256': {name: sha(pathlib.Path(__file__).parent / name) for name in ['pilot.py', 'rubric.py', 'scoring.py']},
              'input_sha256': {name: sha(OUT / name) for name in ['references.remote.json', 'natural-inputs.remote.json', 'natural-metadata.remote.json', 'controls.remote.json']},
              'rubric': RUBRIC, 'decomposition_rubric': DECOMPOSE, 'audit_rubric': AUDIT}
    save(OUT / 'freeze.json', freeze)
    save(OUT / 'budget.json', {'providers': {k: {'cap': cap, 'charged_or_reserved': 0.} for k, cap in CAPS.items()}, 'requests': {}})
    save(OUT / 'preparation-summary.json', {k: v for k, v in freeze.items() if k not in ['rubric', 'decomposition_rubric', 'audit_rubric']})


def score_controls():
    packet = json.loads((OUT / 'controls.remote.json').read_text())
    summary = []
    for model in MODELS:
        raw = call(model, RUBRIC + '\nDATA:\n' + json.dumps(packet['public']), 4096, 'controls')
        decisions = project(raw['text'], packet['public'])
        errors = []
        for cid, gold in packet['expected'].items():
            result = decisions[cid]
            for component, expected in gold['components'].items():
                if result['components'][component] is not expected:
                    errors.append({'case': gold['name'], 'unit': component, 'expected': expected, 'observed': result['components'][component]})
            if result['whole'] is not gold['whole']:
                errors.append({'case': gold['name'], 'unit': 'whole', 'expected': gold['whole'], 'observed': result['whole']})
        save(OUT / ('controls-' + model + '.decisions.remote.json'), decisions)
        summary.append({'model': model, 'cases': len(decisions), 'errors': errors, 'passed': not errors,
                        'stop': raw['stop'], 'cost_upper_usd': raw['cost_upper_usd']})
    save(OUT / 'control-summary.json', {'results': summary, 'passed': all(s['passed'] for s in summary)})
    return all(s['passed'] for s in summary)


def construct_references():
    refs = json.loads((OUT / 'references.remote.json').read_text())
    ref_index = {r['id']: r for r in refs}
    raw = call(MODELS[0], DECOMPOSE + '\nDATA:\n' + json.dumps(refs), 2048, 'decompose')
    result = parse_json(raw['text'])['references']
    assert len(result) == len(refs) and {r['id'] for r in result} == set(ref_index)
    for r in result:
        assert 1 <= len(r['components']) <= 4
        assert [c['c'] for c in r['components']] == ['c' + str(i) for i in range(len(r['components']))]
        for c in r['components']:
            assert isinstance(c['text'], str) and c['text']
            assert isinstance(c['quote'], str) and c['quote'] and c['quote'] in ref_index[r['id']]['text']
    save(OUT / 'components.remote.json', result)
    audit_input = [{'id': r['id'], 'reference': ref_index[r['id']]['text'], 'components': r['components']} for r in result]
    audit_raw = call(MODELS[1], AUDIT + '\nDATA:\n' + json.dumps(audit_input), 1536, 'decomposition-audit')
    audit = parse_json(audit_raw['text'])['references']
    byid = {r['id']: r for r in audit}
    assert len(audit) == len(byid) == len(refs) and set(byid) == set(ref_index)
    flags = []
    for r in result:
        a = byid[r['id']]
        assert len(a['components']) == len(r['components']) and {c['c'] for c in a['components']} == {c['c'] for c in r['components']}
        valid = all(a.get(k) is True for k in ['complete', 'nonredundant', 'valid'])
        valid = valid and all(c.get('faithful') is True and c.get('self_contained') is True for c in a['components'])
        if not valid:
            flags.append({'reference_hash': r['id'], 'valid': False})
    save(OUT / 'decomposition-audit.remote.json', audit)
    summary = {'references': len(refs), 'components': sum(len(r['components']) for r in result),
               'components_per_reference': [len(r['components']) for r in result],
               'passed': not flags, 'flagged_references': flags,
               'human_validated': False, 'no_automatic_rewrites': True}
    save(OUT / 'reference-summary.json', summary)
    return not flags


def natural_check():
    inputs = json.loads((OUT / 'natural-inputs.remote.json').read_text())
    component_index = {r['id']: r['components'] for r in json.loads((OUT / 'components.remote.json').read_text())}
    public = [{k: v for k, v in case.items() if k != 'reference_id'} |
              {'components': [{'c': c['c'], 'text': c['text']} for c in component_index[case['reference_id']]]}
              for case in inputs]
    decisions = {}
    for model in MODELS:
        raw = call(model, RUBRIC + '\nDATA:\n' + json.dumps(public), 4096, 'natural')
        decisions[model] = project(raw['text'], public)
        save(OUT / ('natural-' + model + '.decisions.remote.json'), decisions[model])
    component_agree = whole_agree = component_n = whole_n = component_unknown = whole_unknown = 0
    rows = []
    for case in public:
        a, b = [decisions[m][case['id']] for m in MODELS]
        for c in case['components']:
            x, y = a['components'][c['c']], b['components'][c['c']]
            component_n += 1
            component_unknown += x is None or y is None
            component_agree += x is not None and y is not None and x == y
        whole_n += 1
        whole_unknown += a['whole'] is None or b['whole'] is None
        whole_agree += a['whole'] is not None and b['whole'] is not None and a['whole'] == b['whole']
        rows.append({'case_hash': case['id'], 'component_bounds': {m: [decisions[m][case['id']]['component_lower'], decisions[m][case['id']]['component_upper']] for m in MODELS},
                     'whole': {m: decisions[m][case['id']]['whole'] for m in MODELS}})
    passed = component_unknown == whole_unknown == 0 and component_agree / component_n >= .9 and whole_agree / whole_n >= .9
    save(OUT / 'natural-summary.json', {'pairs': whole_n, 'component_decisions': component_n, 'component_agreement': component_agree,
         'whole_agreement': whole_agree, 'component_unresolved_pairs': component_unknown, 'whole_unresolved_pairs': whole_unknown,
         'preliminary_consistency_passed': passed, 'rows': rows, 'accuracy_established': False,
         'population_accuracy_estimate': False, 'no_treatment_effect_estimated': True})
    return passed


def main():
    assert os.environ.get('SLURM_JOB_ID'), 'Raw processing runs only as a remote Slurm job'
    prepare()
    status = {'synthetic_passed': False, 'reference_passed': False, 'natural_run': False,
              'natural_preliminary_consistency_passed': False, 'cleared_for_reserve': False,
              'manuscript_modified': False, 'overleaf_synced': False, 'no_semantic_retries': True}
    try:
        status['synthetic_passed'] = score_controls()
        status['reference_passed'] = construct_references()
        if status['synthetic_passed'] and status['reference_passed']:
            status['natural_run'] = True
            status['natural_preliminary_consistency_passed'] = natural_check()
        else:
            status['natural_skip_reason'] = 'Frozen prerequisite gate failed; saved treatment outputs were not scored under this rule.'
        status['execution_complete'] = True
    except Exception as e:
        status.update(execution_complete=False, error_type=type(e).__name__, no_retry=True)
    status['stage_budget'] = json.loads((OUT / 'budget.json').read_text())['providers']
    status['global_budget'] = json.loads((API / 'pilot-budget.json').read_text())['providers']
    save(OUT / 'gate-summary.json', status)
    print(json.dumps(status))


if __name__ == '__main__':
    main()

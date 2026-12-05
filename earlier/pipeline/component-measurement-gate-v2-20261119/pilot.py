"""Frozen, single-case component validation on disjoint development references."""
from study_prompts import prompt as _prompt
import collections, hashlib, json, os, pathlib, re, sqlite3, sys
BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
OUT = BASE / 'component-measurement-gate-v2'
API = BASE.parent / 'frontier-followup-20261117'
sys.path.insert(1, str(API / 'code'))
from run import Client, reserve, digest, provider, parse_json
from measurement import RUBRIC, controls, project
from prior_rubric import DECOMPOSE, AUDIT
MODELS = ['deepseek-flash', 'claude-sonnet-5-5']
CAPS = {'anthropic': .17, 'deepseek': .20}


def save(p, o):
    tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(o, indent=2)); tmp.replace(p)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def call(model, prompt, cap, phase):
    p = OUT / (phase + '-' + model + '.raw.remote.json')
    if p.exists(): return json.loads(p.read_text())
    client = Client(); tag = 'component-gate-v2:' + phase + ':' + model
    body = {'model': model, 'max_tokens': cap, 'messages': [{'role': 'user', 'content': prompt}]}
    body['output_config' if provider(model) == 'anthropic' else 'thinking'] = {'effort': 'low'} if provider(model) == 'anthropic' else {'type': 'disabled'}
    key = digest([tag, body]); ledger = json.loads(client.ledger.read_text())
    cached = ledger['calls'].get(key, {}).get('status') == 'completed'
    amount = 0 if cached else reserve(body, model); prov = provider(model)
    b = json.loads((OUT / 'budget.json').read_text())
    assert key not in b['requests'], 'Uncertain earlier request retained; no blind retry'
    if b['providers'][prov]['charged_or_reserved'] + amount > CAPS[prov]: raise RuntimeError('Local reservation cap')
    b['providers'][prov]['charged_or_reserved'] += amount
    b['requests'][key] = {'state': 'reserved', 'phase': phase, 'model': model, 'amount': amount}
    save(OUT / 'budget.json', b)
    raw = client.call(model, prompt, cap, tag); actual = 0 if cached else raw['cost_upper_usd']
    assert actual <= amount or cached
    b['providers'][prov]['charged_or_reserved'] += actual - amount
    b['requests'][key].update(state='completed', amount=actual)
    save(OUT / 'budget.json', b); save(p, raw)
    save(OUT / 'progress.json', {'completed_calls': sum(r['state'] == 'completed' for r in b['requests'].values()),
                               'last_phase': phase, 'last_model': model, 'providers': b['providers']})
    return raw


def prepare():
    if (OUT / 'freeze.json').exists():
        f = json.loads((OUT / 'freeze.json').read_text())
        for name, expected in f['code_sha256'].items(): assert sha(pathlib.Path(__file__).parent / name) == expected
        return
    OUT.mkdir(exist_ok=False)
    plan = json.loads((BASE / 'five-milestone-measurement-v3/plan.remote.json').read_text())
    gen = json.loads((BASE / 'facilitator-replay-v3/plan.json').read_text())
    excluded = {r['text'] for r in json.loads((BASE / 'component-measurement-gate-v1/references.remote.json').read_text())}
    db = sqlite3.connect('file:' + str(BASE / 'facilitator-replay-v3/outputs/final-qwen.sqlite') + '?mode=ro', uri=True)
    events = {k: json.loads(v) for k, v in db.execute('select request_key,payload from events')}; db.close()
    refs, cases, metadata = [], [], []
    for fold, issue in enumerate(sorted(plan['references'])):
        options = [r for r in plan['references'][issue]['references'] if r['text'] not in excluded]
        complex_options = [r for r in options if len(r['text'].split()) >= 16 and re.search(r'\b(and|but|because|if|while|although)\b|;', r['text'], re.I)]
        ref = min(complex_options or options, key=lambda r: digest(['v2-reference', fold, r['id']]))
        cell = min([c for c in gen['cells'] if c['fold'] == fold], key=lambda c: digest(['v2-roster', fold, c['selector']]))
        rid = 'r' + str(fold); refs.append({'id': rid, 'text': ref['text']})
        for cond in ['ordinary', 'facilitated']:
            key = digest({'stage': 'final', 'issue': issue, 'candidate': None, 'selector': cell['selector'], 'condition': cond})
            response = events[key]; assert not response['references_used'] and response['identity']['issue'] == issue
            cid = digest(['v2-case', fold, cell['selector'], cond, ref['id']])[:16]
            cases.append({'id': cid, 'reference_id': rid, 'target': ref['text'], 'outputs': {'0': response['text']}})
            metadata.append({'case_hash': cid, 'fold': fold, 'selector': cell['selector'], 'condition': cond,
                             'reference_id': rid, 'source_sha256': digest(response), 'complexity_pool_used': bool(complex_options)})
    public, expected = controls()
    save(OUT / 'references.remote.json', refs); save(OUT / 'natural-inputs.remote.json', sorted(cases, key=lambda c: c['id']))
    save(OUT / 'natural-metadata.remote.json', metadata); save(OUT / 'controls.remote.json', {'public': public, 'expected': expected})
    freeze = {'date': '2026-11-19', 'version': 'component-gate-v2', 'synthetic_cases': len(public), 'references': 5, 'natural_pairs': 10,
        'selection': _prompt('component-measurement-gate-v2-20261119', 'pilot.76.21'),
        'transport': 'One case per API request. Trusted request envelope binds response to case; no model-copied case IDs. No retries or record imputation.',
        'atomic_rule': 'One-component references are copied verbatim before audit and judged once. One vote supplies both scores; consistency is enforced by definition, not independently validated.',
        'controls': 'Previous 17 regression cases plus four new atomic controls.',
        'gates': {'synthetic': 'Both judges: all component/whole expected decisions resolved and correct.', 'reference': 'All five decompositions accepted by independent reference-only audit.',
                  'natural': 'Only if prerequisites pass. All ten pairs resolved, component agreement >=90%, whole agreement >=90%. Preliminary consistency only; no accuracy or reserve clearance.'},
        'caps': CAPS, 'models': MODELS, 'old_labels_hidden': True, 'no_semantic_retries': True, 'reserved_questions_opened': False,
        'manuscript_modified': False, 'overleaf_synced': False,
        'code_sha256': {n: sha(pathlib.Path(__file__).parent / n) for n in ['pilot.py', 'measurement.py', 'prior_rubric.py']},
        'input_sha256': {n: sha(OUT / n) for n in ['references.remote.json', 'natural-inputs.remote.json', 'natural-metadata.remote.json', 'controls.remote.json']}}
    save(OUT / 'freeze.json', freeze); save(OUT / 'preparation-summary.json', freeze)
    save(OUT / 'budget.json', {'providers': {p: {'cap': cap, 'charged_or_reserved': 0.} for p, cap in CAPS.items()}, 'requests': {}})


def score(cases, phase):
    labels = {}; stops = collections.Counter()
    for model in MODELS:
        labels[model] = {}
        for case in cases:
            public = {k: v for k, v in case.items() if k not in ['id', 'reference_id']}
            cap = 768 if len(case['components']) == 1 else 1536
            raw = call(model, RUBRIC + '\nDATA:\n' + json.dumps(public), cap, phase + '-' + case['id'])
            labels[model][case['id']] = project(raw['text'], case); stops[model + ':' + str(raw['stop'])] += 1
        save(OUT / (phase + '-' + model + '.decisions.remote.json'), labels[model])
    return labels, dict(stops)


def control_gate():
    packet = json.loads((OUT / 'controls.remote.json').read_text()); labels, stops = score(packet['public'], 'controls')
    results = []
    for model in MODELS:
        errors = []
        for cid, expected in packet['expected'].items():
            r = labels[model][cid]
            for c, v in expected['components'].items():
                if r['components'][c] is not v: errors.append({'case': expected['name'], 'unit': c, 'expected': v, 'observed': r['components'][c]})
            if r['whole'] is not expected['whole']: errors.append({'case': expected['name'], 'unit': 'whole', 'expected': expected['whole'], 'observed': r['whole']})
        results.append({'model': model, 'cases': len(packet['public']), 'passed': not errors, 'errors': errors})
    passed = all(r['passed'] for r in results); save(OUT / 'control-summary.json', {'results': results, 'passed': passed, 'stops': stops}); return passed


def reference_gate():
    refs = json.loads((OUT / 'references.remote.json').read_text()); index = {r['id']: r['text'] for r in refs}
    prompt = DECOMPOSE + _prompt('component-measurement-gate-v2-20261119', 'pilot.119.25') + json.dumps(refs)
    raw = call(MODELS[0], prompt, 3072, 'decompose'); rows = parse_json(raw['text'])['references']
    assert len(rows) == len(index) and {r['id'] for r in rows} == set(index)
    atomic = 0
    for r in rows:
        cs = r['components']; assert 1 <= len(cs) <= 4
        if len(cs) == 1:
            atomic += 1; r['components'] = [{'c': 'c0', 'text': index[r['id']], 'quote': index[r['id']]}]
        assert [c['c'] for c in r['components']] == ['c' + str(i) for i in range(len(r['components']))]
        for c in r['components']: assert isinstance(c['text'], str) and c['text'] and c['quote'] and c['quote'] in index[r['id']]
    save(OUT / 'components.remote.json', rows)
    public = [{'id': r['id'], 'reference': index[r['id']], 'components': r['components']} for r in rows]
    raw = call(MODELS[1], AUDIT + '\nDATA:\n' + json.dumps(public), 1536, 'reference-audit'); audit = parse_json(raw['text'])['references']
    byid = {r['id']: r for r in audit}; assert len(audit) == len(byid) == len(index) and set(byid) == set(index)
    failures = []
    for r in rows:
        a = byid[r['id']]; cs = a['components']
        assert len(cs) == len(r['components']) and {c['c'] for c in cs} == {c['c'] for c in r['components']}
        good = all(a.get(k) is True for k in ['complete', 'nonredundant', 'valid']) and all(c.get('faithful') is True and c.get('self_contained') is True for c in cs)
        if not good: failures.append({'reference_id': r['id']})
    save(OUT / 'reference-audit.remote.json', audit)
    save(OUT / 'reference-summary.json', {'references': 5, 'components': sum(len(r['components']) for r in rows), 'atomic_verbatim': atomic,
         'components_per_reference': [len(r['components']) for r in rows], 'passed': not failures, 'flagged': failures, 'human_validated': False})
    return not failures


def natural_gate():
    inputs = json.loads((OUT / 'natural-inputs.remote.json').read_text()); components = {r['id']: r['components'] for r in json.loads((OUT / 'components.remote.json').read_text())}
    cases = [c | {'components': [{'c': x['c'], 'text': x['text']} for x in components[c['reference_id']]]} for c in inputs]
    labels, stops = score(cases, 'natural'); counts = collections.Counter(); rows = []
    for case in cases:
        a, b = [labels[m][case['id']] for m in MODELS]
        for c in case['components']:
            x, y = a['components'][c['c']], b['components'][c['c']]; counts['components'] += 1
            counts['component_unresolved'] += x is None or y is None
            counts['component_agreement'] += x is not None and y is not None and x == y
        x, y = a['whole'], b['whole']; counts['pairs'] += 1
        counts['whole_unresolved'] += x is None or y is None
        counts['whole_agreement'] += x is not None and y is not None and x == y
        rows.append({'case_hash': case['id'], 'component_count': len(case['components']), 'scores': {m: labels[m][case['id']] for m in MODELS}})
    passed = counts['component_unresolved'] == counts['whole_unresolved'] == 0 and counts['component_agreement'] / counts['components'] >= .9 and counts['whole_agreement'] / counts['pairs'] >= .9
    save(OUT / 'natural-summary.json', {'counts': dict(counts), 'preliminary_consistency_passed': passed, 'rows': rows, 'stops': stops,
         'accuracy_established': False, 'no_treatment_effect_estimated': True, 'atomic_consistency_enforced_not_independent_evidence': True})
    return passed


def main():
    assert os.environ.get('SLURM_JOB_ID'); prepare()
    status = {'synthetic_passed': False, 'reference_passed': False, 'natural_run': False, 'natural_preliminary_consistency_passed': False,
              'cleared_for_reserve': False, 'manuscript_modified': False, 'overleaf_synced': False}
    try:
        status['synthetic_passed'] = control_gate(); status['reference_passed'] = reference_gate()
        if status['synthetic_passed'] and status['reference_passed']:
            status['natural_run'] = True; status['natural_preliminary_consistency_passed'] = natural_gate()
        else: status['natural_skip_reason'] = 'Frozen prerequisite failed; no revision or replacement.'
        status['execution_complete'] = True
    except Exception as e: status.update(execution_complete=False, error_type=type(e).__name__, no_retry=True)
    status['stage_budget'] = json.loads((OUT / 'budget.json').read_text())['providers']
    status['global_budget'] = json.loads((API / 'pilot-budget.json').read_text())['providers']
    save(OUT / 'gate-summary.json', status); print(json.dumps(status))


if __name__ == '__main__': main()

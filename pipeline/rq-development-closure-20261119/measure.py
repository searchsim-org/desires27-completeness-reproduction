"""Remote-only, complete source incidence bank with persistent cumulative caps."""
from study_prompts import prompt as _prompt
import collections, concurrent.futures, fcntl, hashlib, json, os, pathlib, sqlite3, sys
BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
OUT = BASE / 'rq-development-closure-v1'
API = BASE.parent / 'frontier-followup-20261117'
sys.path.insert(1, str(API / 'code'))
from run import Client, reserve, digest
from core import RUBRIC, project
MODEL = 'deepseek-flash'
CAP = .98


def save(p, obj):
    tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj, indent=2)); tmp.replace(p)


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare():
    if (OUT / 'freeze.json').exists(): return
    OUT.mkdir(exist_ok=False); (OUT / 'decisions').mkdir(); (OUT / 'raw.remote').mkdir()
    old = json.loads((BASE / 'five-milestone-measurement-v3/plan.remote.json').read_text())
    generation = json.loads((BASE / 'facilitator-replay-v3/plan.json').read_text())
    references = {issue: {'question': f['question'], 'references': [{'id': 'r' + str(i).zfill(2), 'text': r['text'], 'original_id': r['id']} for i, r in enumerate(f['references'])]} for issue, f in old['references'].items()}
    sources = {}; tasks = {}; paths = []
    for stage, root, families in [('initial', BASE / 'interaction-development-v1', ['qwen', 'mistral']),
                                  ('update', BASE / 'facilitator-replay-v3', ['qwen', 'mistral']),
                                  ('final', BASE / 'facilitator-replay-v3', ['qwen'])]:
        for family in families:
            p = root / 'outputs' / (stage + '-' + family + '.sqlite'); paths.append(str(p))
            db = sqlite3.connect('file:' + str(p) + '?mode=ro', uri=True)
            for key, payload in db.execute('select request_key,payload from events'):
                e = json.loads(payload); issue = e['identity']['issue']; assert issue in references and not e['references_used']
                refs = [{'id': r['id'], 'text': r['text']} for r in references[issue]['references']]
                public = {'question': references[issue]['question'], 'source': e['text'], 'references': refs}
                tid = digest(public)
                tasks.setdefault(tid, {'task_id': tid, 'public': public, 'issue': issue, 'kind': 'bank'})
                assert key not in sources
                sources[key] = {'task_id': tid, 'stage': stage, 'family': family, 'identity': e['identity'], 'payload_sha256': hashlib.sha256(payload.encode()).hexdigest(),
                                'at_cap': e['at_cap'], 'input_tokens': e['input_tokens'], 'output_tokens': e['output_tokens'], 'seconds': e['seconds']}
            db.close()
    assert len(sources) == 639
    controls = json.loads((BASE / 'component-measurement-gate-v2/controls.remote.json').read_text()); control_tasks = []
    for case in controls['public']:
        gold = controls['expected'][case['id']]
        for oid, source in case['outputs'].items():
            if gold['name'] == 'duplicate' and oid != '0': continue
            refs = [{'id': 'r00', 'text': case['target']}]; expected = {'r00': gold['whole']}
            if len(case['components']) > 1:
                for i, component in enumerate(case['components'], 1):
                    rid = 'r' + str(i).zfill(2); refs.append({'id': rid, 'text': component['text']})
                    expected[rid] = (component['text'] in source) if gold['name'] == 'split_outputs' else gold['components'][component['c']]
            public = {'question': _prompt('rq-development-closure-20261119', 'measure.54.34'), 'source': source, 'references': refs}
            tid = digest(['control', public]); control_tasks.append({'task_id': tid, 'kind': 'control', 'public': public, 'expected': expected, 'name': gold['name']})
    stage_groups = collections.defaultdict(list)
    for key, source in sources.items():
        group = source['stage'] if source['stage'] != 'update' else 'update_' + source['identity']['condition']
        stage_groups[group].append(source['task_id'])
    preflight = sorted(set(t for group in sorted(stage_groups) for t in sorted(set(stage_groups[group]), key=lambda x: digest(['cost', x]))[:4]))
    freeze = {'date': '2026-11-19', 'version': 'rq-development-closure-v1', 'physical_sources': len(sources), 'unique_measurement_tasks': len(tasks),
        'source_stage_counts': dict(collections.Counter(s['stage'] for s in sources.values())),
        'reference_counts': [len(references[i]['references']) for i in sorted(references)], 'position_only': True,
        'local_measurement_cap_usd': CAP, 'independent_anthropic_audit_cap_usd': .08, 'audit_pairs': 12,
        'calibration': 'All previous synthetic cases projected to individual sources; compare full-frame source labels with ten previously agreed single-case development pairs, without replacing either.',
        'projection': 'One source per request, all reference IDs explicitly assigned once. Exact evidence for positives. Union incidence for all society outputs; no pooled-output judging. Missing remains unknown.',
        'budget': 'First measure fixed cost-stratified source tasks, reuse them in the bank. Complete initial/final sources before remaining updates if forecast exceeds cap. No cap increase or semantic retry.',
        'analysis': 'Five development questions, equal issue weights. RQ2 omissions, RQ3 initial accumulation and matched-family supply, RQ4 paired discovery/retention/peer re-expression/readout, RQ5 frozen complementarity versus random/top and screening costs. No generalization, new test claims, or independent-agent significance.',
        'code_sha256': {n: sha(pathlib.Path(__file__).parent / n) for n in ['measure.py', 'core.py', 'analyze.py', 'audit.py']},
        'rubric': RUBRIC, 'manuscript_modified': False, 'overleaf_synced': False, 'reserved_questions_opened': False}
    plan = {'references': references, 'generation': generation, 'sources': sources, 'tasks': list(tasks.values()), 'controls': control_tasks, 'preflight': preflight}
    save(OUT / 'plan.remote.json', plan); freeze['plan_sha256'] = sha(OUT / 'plan.remote.json')
    save(OUT / 'freeze.json', freeze); save(OUT / 'preparation-summary.json', {k: v for k, v in freeze.items() if k != 'rubric'})
    save(OUT / 'budget.json', {'cap': CAP, 'charged_or_reserved': 0., 'requests': {}})


def execute(task):
    tid = task['task_id']; dest = OUT / 'decisions' / (tid + '.json')
    if dest.exists(): return
    prompt = RUBRIC + '\nDATA:\n' + json.dumps(task['public'])
    body = {'model': MODEL, 'max_tokens': 4096, 'messages': [{'role': 'user', 'content': prompt}], 'thinking': {'type': 'disabled'}}
    amount = reserve(body, MODEL)
    with (OUT / 'budget.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX); b = json.loads((OUT / 'budget.json').read_text())
        if tid in b['requests']: return
        if b['charged_or_reserved'] + amount > b['cap']: return
        b['charged_or_reserved'] += amount; b['requests'][tid] = {'state': 'reserved', 'amount': amount}; save(OUT / 'budget.json', b)
    raw = None
    try:
        raw = Client().call(MODEL, prompt, 4096, 'rq-development-closure-v1:' + tid)
        projected = project(raw['text'], task['public']['references'], task['public']['source'])
        result = {'task_id': tid, **projected, 'state': 'measured', 'stop': raw['stop'], 'cost_upper_usd': raw['cost_upper_usd']}
        save(OUT / 'raw.remote' / (tid + '.json'), raw)
    except Exception as e:
        result = {'task_id': tid, 'state': 'unresolved', 'values': {r['id']: None for r in task['public']['references']}, 'error_type': type(e).__name__}
    with (OUT / 'budget.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX); b = json.loads((OUT / 'budget.json').read_text()); actual = raw['cost_upper_usd'] if raw else amount
        b['charged_or_reserved'] += actual - amount; b['requests'][tid] = {'state': result['state'], 'amount': actual}; save(OUT / 'budget.json', b)
    save(dest, result)


def batch(tasks, phase):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(execute, t) for t in tasks]
        for f in concurrent.futures.as_completed(futures):
            f.result(); b = json.loads((OUT / 'budget.json').read_text())
            save(OUT / 'status.json', {'phase': phase, 'decision_files': len(list((OUT / 'decisions').glob('*.json'))), 'charged_or_reserved': b['charged_or_reserved'], 'cap': b['cap']})


def main():
    assert os.environ.get('SLURM_JOB_ID'); prepare(); freeze = json.loads((OUT / 'freeze.json').read_text())
    for n, h in freeze['code_sha256'].items(): assert sha(pathlib.Path(__file__).parent / n) == h
    plan = json.loads((OUT / 'plan.remote.json').read_text()); tasks = {t['task_id']: t for t in plan['tasks']}
    batch(plan['controls'], 'controls'); batch([tasks[t] for t in plan['preflight']], 'cost_preflight')
    costs = [json.loads((OUT / 'decisions' / (t + '.json')).read_text()).get('cost_upper_usd', 0) for t in plan['preflight'] if (OUT / 'decisions' / (t + '.json')).exists()]
    average = sum(costs) / len(costs) if costs else 1.
    forecast = average * len(tasks) * 1.25 + json.loads((OUT / 'budget.json').read_text())['charged_or_reserved']
    save(OUT / 'cost-forecast.json', {'preflight_tasks': len(costs), 'mean_observed_cost': average, 'conservative_total_forecast': forecast, 'cap': CAP, 'not_a_guarantee': True})
    priority = set(s['task_id'] for s in plan['sources'].values() if s['stage'] in ['initial', 'final'])
    ordered = sorted(tasks.values(), key=lambda t: (0 if t['task_id'] in priority else 1, t['task_id']))
    batch(ordered, 'complete_bank')
    b = json.loads((OUT / 'budget.json').read_text())
    summary = {'expected_bank_tasks': len(tasks), 'completed_bank_tasks': sum((OUT / 'decisions' / (t + '.json')).exists() for t in tasks),
               'charged_or_reserved': b['charged_or_reserved'], 'cap': b['cap'], 'no_semantic_retries': True}
    save(OUT / 'measurement-summary.json', summary); print(json.dumps(summary))


if __name__ == '__main__': main()

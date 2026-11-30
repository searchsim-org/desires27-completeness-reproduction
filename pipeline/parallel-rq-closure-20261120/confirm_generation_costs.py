"""Remote deployment expenditure from closed paired generation records."""
from study_prompts import prompt as _prompt
import hashlib, json, pathlib, sqlite3, statistics, sys
sys.path.insert(0, '__COMPLETENESS_ARCHIVE__/interview-design-20261118/parallel-rq-code-v1')
from confirm_design import event_id, expected_ids

BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
ROOT = BASE / 'development-replications-v1'


def main():
    receipt = json.loads((ROOT / 'merge-receipt.json').read_text())
    plan = json.loads((ROOT / 'plan.json').read_text())
    manifest = json.loads((ROOT / 'persona-manifest.json').read_text())
    expected = expected_ids(plan, manifest)
    events = {}
    physical = {}
    for (stage, family), keys in expected.items():
        name = stage + '-' + family
        path = ROOT / 'outputs' / (name + '.sqlite')
        assert hashlib.sha256(path.read_bytes()).hexdigest() == receipt['stages'][name]['sha256']
        db = sqlite3.connect('file:' + str(path) + '?mode=ro', uri=True)
        rows = {k: json.loads(v) for k, v in db.execute('select request_key,payload from events')}
        db.close()
        assert set(rows) == keys
        events.update(rows)
        physical[name] = {'calls': len(rows), **{field: sum(r[field] for r in rows.values()) for field in ['input_tokens', 'output_tokens', 'seconds', 'empty', 'at_cap']}}
    assert len(events) == 918
    records = []
    folds = {q: i for i, q in enumerate(sorted(plan['allowed_issues']))}
    for cell in plan['cells']:
        q, selector = cell['issue'], cell['selector']
        for repetition in plan['repetitions']:
            initial = [events[event_id('initial', q, repetition, cid)] for cid in cell['candidate_ids']]
            for condition in ['private', 'ordinary', 'direct']:
                updates = [] if condition == 'direct' else [events[event_id('update', q, repetition, cid, None if condition == 'private' else selector, condition)] for cid in cell['candidate_ids']]
                final = events[event_id('final', q, repetition, selector=selector, condition=condition)]
                used = initial + updates + [final]
                records.append({'fold': folds[q], 'repetition': repetition, 'selector': selector, 'condition': condition,
                                'deployment_calls': len(used), 'final_output_tokens': final['output_tokens'], 'final_at_cap': final['at_cap'],
                                'initial_at_cap': sum(r['at_cap'] for r in initial),
                                'update_at_cap': sum(r['at_cap'] for r in updates),
                                'deployment_input_tokens': sum(r['input_tokens'] for r in used),
                                'deployment_output_tokens': sum(r['output_tokens'] for r in used),
                                'initial_tokens': sum(r['input_tokens'] + r['output_tokens'] for r in initial),
                                'update_tokens': sum(r['input_tokens'] + r['output_tokens'] for r in updates),
                                'deployment_tokens': sum(r['input_tokens'] + r['output_tokens'] for r in used),
                                'generation_seconds_excluding_load': sum(r['seconds'] for r in used)})
    summaries = []
    for selector in ['complementary', 'top_individual', 'random']:
        for condition in ['private', 'ordinary', 'direct']:
            rows = [r for r in records if r['selector'] == selector and r['condition'] == condition]
            assert len(rows) == 10
            summaries.append({'selector': selector, 'condition': condition, 'question_runs': len(rows), **{
                name: statistics.mean(r[name] for r in rows) for name in ['deployment_calls', 'final_output_tokens', 'initial_tokens', 'update_tokens', 'deployment_tokens', 'deployment_input_tokens', 'deployment_output_tokens', 'generation_seconds_excluding_load']},
                'initial_at_cap': sum(r['initial_at_cap'] for r in rows),
                'update_at_cap': sum(r['update_at_cap'] for r in rows),
                'final_at_cap': sum(r['final_at_cap'] for r in rows)})
    report = {'generation_calls': len(events), 'physical_batches': physical, 'deployment_summaries': summaries,
              'question_run_records': records, 'reserved_questions_opened': False,
              'interpretation': 'Per-deployment accounting uses the fixed ten-member roster, plus its revisions and final synthesis. All32 initial candidates and shared private calls are separately counted once in physical batch accounting. Calibration/screening training expenditure is separate; these are fixed cross-question rosters, not query-adaptive screening. Tokens sum each model tokenizer and are an expenditure proxy, not equal FLOPs/dollars. Generation seconds omit loading, queue and I/O; hardware differs from the original run. No matched-cost advantage is established.'}
    with (ROOT / 'generation-expenditure.json').open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps({'calls': len(events), 'top_deployment_summaries': [r for r in summaries if r['selector'] == 'top_individual']}))


if __name__ == '__main__':
    main()

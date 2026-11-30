"""Closed corrected-protocol expenditure; borrowed sources remain explicit."""
import json, pathlib, statistics, sys
sys.path.insert(0, '__COMPLETENESS_ARCHIVE__/interview-design-20261118/parallel-rq-code-v1')
sys.path.insert(0, '__COMPLETENESS_ARCHIVE__/interview-design-20261118/parallel-rq-closure-code-v1')
sys.path.insert(0, '__COMPLETENESS_ARCHIVE__/interview-design-20261118/parallel-rq-code-v1/explicit-protocol-code-v1')
from confirm_explicit_prepare import ROOT, A, checked_plan, initial_bank, read_db, event_id
from confirm_design import event_id as prior_event_id
from replay_hosted import closed_source_gate


def main():
    closed_source_gate(ROOT)
    plan = checked_plan()
    initial = initial_bank(plan)
    updates = {}
    for family in ['qwen', 'mistral']:
        values, _ = read_db(ROOT / 'outputs' / ('update-' + family + '.sqlite'))
        assert len(values) == 254
        updates.update(values)
    finals, _ = read_db(ROOT / 'outputs/final-qwen.sqlite')
    borrowed, _ = read_db(A / 'outputs/final-qwen.sqlite')
    assert len(finals) == 60 and len(initial) == 320
    records = []
    folds = {q: i for i, q in enumerate(sorted(plan['allowed_issues']))}
    for cell in plan['cells']:
        q, selector = cell['issue'], cell['selector']
        for rep in [1, 2]:
            starts = [initial[q, rep, cid] for cid in cell['candidate_ids']]
            for condition in ['private', 'ordinary', 'direct']:
                revisions = [] if condition == 'direct' else [updates[event_id('update', q, rep, cid, None if condition == 'private' else selector, condition)] for cid in cell['candidate_ids']]
                final = (borrowed[prior_event_id('final', q, rep, selector=selector, condition=condition)] if condition == 'direct'
                         else finals[event_id('final', q, rep, selector=selector, condition=condition)])
                rows = starts + revisions + [final]
                records.append({'fold': folds[q], 'repetition': rep, 'selector': selector, 'condition': condition,
                                'deployment_calls': len(rows), 'final_output_tokens': final['output_tokens'],
                                'deployment_input_tokens': sum(r['input_tokens'] for r in rows),
                                'deployment_output_tokens': sum(r['output_tokens'] for r in rows),
                                'deployment_tokens': sum(r['input_tokens'] + r['output_tokens'] for r in rows),
                                'generation_seconds_excluding_load': sum(r['seconds'] for r in rows),
                                'initial_at_allowance': sum(r['at_cap'] for r in starts),
                                'update_at_allowance': sum(r['at_cap'] for r in revisions),
                                'final_at_allowance': int(final['at_cap']),
                                'final_borrowed_unchanged': condition == 'direct'})
    assert len(records) == 90
    summaries = []
    fields = ['deployment_calls', 'final_output_tokens', 'deployment_input_tokens', 'deployment_output_tokens', 'deployment_tokens', 'generation_seconds_excluding_load']
    for selector in ['top_individual', 'complementary', 'random']:
        for condition in ['private', 'ordinary', 'direct']:
            rows = [r for r in records if r['selector'] == selector and r['condition'] == condition]
            assert len(rows) == 10
            summaries.append({'selector': selector, 'condition': condition,
                              **{k: statistics.mean(r[k] for r in rows) for k in fields},
                              **{k: sum(r[k] for r in rows) for k in ['initial_at_allowance', 'update_at_allowance', 'final_at_allowance']}})
    report = {'protocol': 'replay-v3-explicit-self-id', 'new_generation_calls': 568,
              'borrowed_initial_records': 320, 'borrowed_direct_records': 30, 'logical_endpoints': 90,
              'deployment_summaries': summaries, 'question_run_records': records,
              'interpretation': 'Standalone fixed-roster deployment includes its ten initial answers, ten revisions where applicable, and final readout. Physical correction reuse is reported separately. Calibration and experimental screening are separate. Tokens use each model tokenizer and are an expenditure proxy, not equal FLOPs/dollars. Generation seconds omit loading/queue/I/O. Reaching an allowance does not independently establish truncation before EOS. No matched-total-cost superiority follows.',
              'raw_processing_remote': True, 'paid_provider_API_calls': 0, 'reserved_questions_opened': False}
    with (ROOT / 'generation-expenditure.json').open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps({'complete': True, 'new_calls': 568, 'logical_endpoints': 90}))


if __name__ == '__main__':
    main()

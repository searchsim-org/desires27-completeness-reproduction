"""Inventory actual closed-stage requests separately from logical grade records."""
from study_prompts import prompt as _prompt
import collections, json, pathlib, sqlite3, subprocess

BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
OUT = BASE / 'development-replication-measurement-v1'


def main():
    submission = json.loads((BASE / 'development-replications-v1/submission.json').read_text())
    job = submission['jobs']['confirm-grade-execute']
    result = subprocess.run(['sacct', '-j', job, '--format=JobIDRaw,State', '--parsable2', '--noheader'],
                            capture_output=True, text=True, check=True).stdout
    assert job + '|COMPLETED' in result, 'Never inventory a live writer'
    summary = json.loads((OUT / 'summary.json').read_text())
    allocation = json.loads((OUT / 'allocation.json').read_text())
    plan = json.loads((OUT / 'plan.remote.json').read_text())
    decisions = json.loads((OUT / 'decisions.remote.json').read_text())
    selected_links = [r for r in plan['links'] if r['condition'] in allocation['conditions']]
    selected = {r['task_id'] for r in selected_links}
    db = sqlite3.connect('file:' + str(OUT / 'requests.sqlite') + '?mode=ro', uri=True)
    assert db.execute('pragma integrity_check').fetchone()[0] == 'ok'
    requests = {key: (state, amount, json.loads(payload) if payload else {})
                for key, state, amount, payload in db.execute('select id,state,amount,payload from requests')}
    db.close()
    assert sum(v[1] for v in requests.values()) <= .631 + 1e-9
    assert set(decisions) >= selected
    rows = [requests[k] for k in selected if k in requests]
    report = {'selected_conditions': allocation['conditions'],
              'logical_selected_pairs': len(selected_links),
              'unique_selected_queries': len(selected),
              'actual_issued_requests_all': len(requests),
              'actual_issued_selected': len(rows),
              'actual_issued_outside_selected': len(set(requests) - selected),
              'never_issued_selected': len(selected - set(requests)),
              'issued_selected_states': dict(collections.Counter(v[0] for v in rows)),
              'selected_valid_decisions': sum(bool(decisions[k].get('valid')) for k in selected),
              'selected_unknown_decisions': sum(decisions[k]['grade'] == 'U' for k in selected),
              'logical_selected_unknown_pairs': sum(decisions[r['task_id']]['grade'] == 'U' for r in selected_links),
              'selected_truncated_completions': sum(v[2].get('stop') in ['length', 'max_tokens'] for v in rows),
              'served_models': dict(collections.Counter(v[2].get('served_model', 'unresolved') for v in requests.values())),
              'charged_or_reserved_upper_usd': sum(v[1] for v in requests.values()),
              'summary_charged_or_reserved': summary['charged_or_reserved'],
              'note': 'Actual request rows are distinct from logical grade records. The frozen summary physical_unique_requests field counts grade records and may include never-issued budget unknowns. Costs use conservative peak cache-miss rates, not a reconciled provider invoice.',
              'raw_processing_remote': True, 'raw_data_exported': False}
    with (OUT / 'request-inventory.json').open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report))


if __name__ == '__main__':
    main()

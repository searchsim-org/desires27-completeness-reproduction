"""Recover intact saved audit rows; no API calls, inferred text, or label replacement."""
import collections, hashlib, json, pathlib, re

BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
ROOT = BASE / 'five-milestone-measurement-v3'


def recover_decisions(text, expected):
    grouped = collections.defaultdict(list)
    decoder = json.JSONDecoder()
    for match in re.finditer(r'\{', text):
        try:
            row, _ = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(row, dict) and row.get('id') in expected:
            grouped[row['id']].append(row)
    recovered = {}
    for tid, rows in grouped.items():
        row = rows[0]
        if any(r != row for r in rows):
            continue
        if row.get('verdict') not in ['faithful', 'not_faithful', 'unclear']:
            continue
        quote = row.get('quote')
        if quote is not None and (not isinstance(quote, str) or not quote or quote not in expected[tid]['source']):
            continue
        if row['verdict'] == 'faithful' and not quote:
            continue
        recovered[tid] = row
    return recovered


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


def main():
    api = BASE.parent / 'frontier-followup-20261117'
    ledger = json.loads((api / 'pilot-budget.json').read_text())
    keys = [k for k, v in ledger['calls'].items()
            if v.get('tag') == 'five-milestones:blinded-contrast-audit-v1']
    assert len(keys) == 1 and ledger['calls'][keys[0]]['status'] == 'completed'
    saved = json.loads((api / 'calls' / (keys[0] + '.json')).read_text())
    public = json.loads(saved['prompt'].split('\nDATA:\n', 1)[1])
    expected = {t['id']: {'source': s['source']} for s in public for t in s['targets']}
    assert len(expected) == sum(len(s['targets']) for s in public)
    plan = json.loads((ROOT / 'plan.remote.json').read_text())
    frames = {f['frame_id']: f for f in plan['frames']}
    for task in plan['tasks']:
        f = frames[task['frame_id']]
        m = f['metadata']
        if m['kind'] != 'primary' or m['stage'] not in ['final_facilitated', 'final_ordinary']:
            continue
        p = ROOT / 'decisions' / (task['task_id'] + '.json')
        decisions = {r['id']: r for r in json.loads(p.read_text())['decisions']} if p.exists() else {}
        for ref in task['references']:
            tid = digest(['audit-target', m['fold'], m['selector'], m['stage'].removeprefix('final_'), ref['id']])[:24]
            if tid not in expected:
                continue
            old = decisions.get(ref['id'])
            expected[tid].update(fold=m['fold'], selector=m['selector'], condition=m['stage'].removeprefix('final_'),
                                 primary_full=old['full'] if old and not old['unresolved'] else None)
    assert all('primary_full' in item for item in expected.values())
    rows = recover_decisions(saved['text'], expected)
    counts = collections.Counter()
    flags = []
    for tid, row in rows.items():
        old = expected[tid]['primary_full']
        counts[str(old) + ' / ' + row['verdict']] += 1
        if old is not None and (row['verdict'] == 'unclear' or (row['verdict'] == 'faithful') != old):
            flags.append({k: v for k, v in expected[tid].items() if k != 'source'})
    result = {
        'complete': len(rows) == len(expected), 'expected_pairs': len(expected),
        'recovered_intact_validated_pairs': len(rows), 'unresolved_pairs': len(expected) - len(rows),
        'agreement_table': dict(counts), 'disagreement_metadata': flags,
        'stop': saved['stop'], 'cost_upper_usd_original_call': saved['cost_upper_usd'],
        'new_API_calls': 0, 'primary_labels_replaced': False, 'human_validation': False,
        'population_accuracy_estimate': False, 'original_failed_summary_preserved': True,
        'interpretation': 'Only complete JSON records with valid IDs, verdicts, and exact source evidence are retained. Missing/truncated/invalid rows remain unresolved; no second opinion is requested.',
    }
    (ROOT / 'contrast-audit-recovered-decisions.remote.json').write_text(json.dumps(rows, indent=2))
    (ROOT / 'contrast-audit-recovery-summary.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != 'disagreement_metadata'}))


if __name__ == '__main__':
    main()

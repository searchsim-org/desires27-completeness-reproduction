"""Sharp initial-roster contrasts sharing the same uncertain individual labels."""
from study_prompts import prompt as _prompt
import collections, json, pathlib, statistics

BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
ROOT = BASE / 'five-milestone-measurement-v3'


def union_difference_bounds(bank, roster_a, roster_b, refs):
    a, b = set(roster_a), set(roster_b)
    low = high = 0
    for rid in refs:
        ak = any(rid in bank[c][0] for c in a)
        bk = any(rid in bank[c][0] for c in b)
        ap = any(rid in bank[c][1] for c in a)
        bp = any(rid in bank[c][1] for c in b)
        a_only_possible = any(rid in bank[c][1] for c in a - b)
        b_only_possible = any(rid in bank[c][1] for c in b - a)
        low += 1 if ak and not bp else -1 if not ak and b_only_possible else 0
        high += -1 if bk and not ap else 1 if not bk and a_only_possible else 0
    return low, high


def main():
    plan = json.loads((ROOT / 'plan.remote.json').read_text())
    generation = json.loads((BASE / 'facilitator-replay-v3/plan.json').read_text())
    frames = {f['frame_id']: f for f in plan['frames'] if f['metadata']['kind'] == 'individual_initial'}
    decisions = collections.defaultdict(dict)
    for task in plan['tasks']:
        if task['frame_id'] not in frames:
            continue
        p = ROOT / 'decisions' / (task['task_id'] + '.json')
        if p.exists():
            for row in json.loads(p.read_text())['decisions']:
                decisions[task['frame_id']][row['id']] = row
    banks = collections.defaultdict(dict)
    for fid, frame in frames.items():
        m = frame['metadata']
        refs = {r['id'] for r in plan['references'][m['issue']]['references']}
        rows = decisions[fid]
        known = {rid for rid, row in rows.items() if row['full']}
        unknown = (refs - set(rows)) | {rid for rid, row in rows.items() if row['unresolved']}
        banks[m['fold']][m['candidate']] = (known, known | unknown)
    rosters = {(c['fold'], c['selector']): c['candidate_ids'] for c in generation['cells']}
    comparisons = []
    for other in ['random', 'top_individual']:
        rows = []
        for fold, issue in enumerate(sorted(plan['references'])):
            refs = {r['id'] for r in plan['references'][issue]['references']}
            a, b = rosters[fold, 'complementary'], rosters[fold, other]
            lo, hi = union_difference_bounds(banks[fold], a, b, refs)
            rows.append({'fold': fold, 'shared_members': len(set(a) & set(b)),
                         'lower_pp': 100 * lo / len(refs), 'upper_pp': 100 * hi / len(refs)})
        comparisons.append({'comparator': other, 'mean_lower_pp': statistics.mean(r['lower_pp'] for r in rows),
                            'mean_upper_pp': statistics.mean(r['upper_pp'] for r in rows), 'folds': rows})
    out = {'comparisons': comparisons, 'new_API_calls': 0, 'labels_changed': False,
           'method': 'Each uncertain candidate/reference decision is one shared binary variable across both rosters. Bounds propagate OR-union dependence and are sharp for each contrast under these label uncertainties.',
           'limits': _prompt('five-milestones-20261119', 'paired_union_analysis.57.21')}
    (ROOT / 'paired-union-contrasts.json').write_text(json.dumps(out, indent=2))
    print(json.dumps(comparisons))


if __name__ == '__main__':
    main()

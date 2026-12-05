"""Remote aggregate endpoint flows; no trajectory/discovery interpretation."""
import collections, hashlib, itertools, json, pathlib, statistics
from audit_hosted_packets import ROOT, PRIVATE, RESULTS, manifest


def binary(grade, metric):
    if grade == 'U':
        return {0, 1}
    return {int(grade == 'F' if metric == 'full' else grade in ['F', 'P'])}


def main():
    public = manifest()
    assert all((RESULTS / (s['shard_id'] + '.json')).exists() for s in public['shards'])
    assert (ROOT / 'hosted-audit-results.json').exists()
    metadata = json.loads((PRIVATE / 'metadata.json').read_text())
    grouped = collections.defaultdict(dict)
    grade_counts = collections.defaultdict(collections.Counter)
    for cid, row in metadata.items():
        if row['kind'] != 'natural':
            continue
        response = json.loads((RESULTS / 'cases' / (cid + '.json')).read_text())
        row = dict(row, hosted_grade=response['grade']['grade'])
        grouped[row['fold'], row['reference_id']][row['condition']] = row
        grade_counts[row['condition']][row['primary_grade'] + '/' + row['hosted_grade']] += 1
    assert len(grouped) == 279 and all(set(v) == {'private', 'ordinary', 'direct'} for v in grouped.values())
    records = []
    for metric, mode, comparator in itertools.product(['full', 'substantive'], ['primary', 'hosted', 'agreement_only'], ['private', 'direct']):
        folds = []
        for fold in range(5):
            pairs = [v for (q, _), v in grouped.items() if q == fold]
            flows = collections.defaultdict(list)
            for pair in pairs:
                def values(condition):
                    row = pair[condition]
                    a, b = binary(row['primary_grade'], metric), binary(row['hosted_grade'], metric)
                    return a if mode == 'primary' else b if mode == 'hosted' else a if a == b and len(a) == 1 else {0, 1}
                possibilities = list(itertools.product(values('ordinary'), values(comparator)))
                for name, predicate in [('gained', lambda a, b: a == 1 and b == 0),
                                        ('lost', lambda a, b: a == 0 and b == 1),
                                        ('shared', lambda a, b: a == 1 and b == 1),
                                        ('neither', lambda a, b: a == 0 and b == 0)]:
                    bits = [int(predicate(a, b)) for a, b in possibilities]
                    flows[name].append((min(bits), max(bits)))
            folds.append({'fold': fold, 'reference_count': len(pairs), 'flows': {
                name: {'lower_count': sum(a for a, b in bits), 'upper_count': sum(b for a, b in bits),
                       'lower_fraction': statistics.mean(a for a, b in bits), 'upper_fraction': statistics.mean(b for a, b in bits)}
                for name, bits in flows.items()}})
        records.append({'metric': metric, 'mode': mode, 'comparison': 'ordinary_minus_' + comparator,
                        'folds': folds, 'question_equal_flow_percentages': {
                            name: {'lower': 100 * statistics.mean(f['flows'][name]['lower_fraction'] for f in folds),
                                   'upper': 100 * statistics.mean(f['flows'][name]['upper_fraction'] for f in folds)}
                            for name in ['gained', 'lost', 'shared', 'neither']}})
    report = {'status': 'complete', 'reference_positions': 279, 'paired_endpoint_flows': records,
              'grade_confusion_by_condition': {k: dict(v) for k, v in grade_counts.items()},
              'interpretation': 'Endpoint presence contrasts, not within-agent discovery, retention or loss over time. Counts are dependent reference units; questions receive equal weight. Marginal ranges are not jointly realizable confidence or truth bounds.',
              'source_report_sha256': hashlib.sha256((ROOT / 'hosted-audit-results.json').read_bytes()).hexdigest(),
              'code_sha256': hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
    with (ROOT / 'hosted-endpoint-flows.json').open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps({'complete': True, 'reference_positions': 279, 'aggregate_only': True}))


if __name__ == '__main__':
    main()

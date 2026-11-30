"""Remote aggregate of first proposals, procedural unknowns and shared maps."""
import collections, json, pathlib, sys
sys.path.insert(0, '__COMPLETENESS_ARCHIVE__/interview-design-20261118/parallel-rq-code-v1')
import confirm_diagnostic as d


def main():
    assert (d.ROOT / 'diagnostic-aggregate.json').exists(), 'Wait for the entire diagnostic'
    manifest = json.loads((d.PUBLIC / 'manifest.json').read_text())
    assert all((d.RESULTS / (s['shard_id'] + '.json')).exists() for s in manifest['shards'])
    metadata = json.loads((d.PRIVATE / 'metadata.json').read_text())
    rubric = d.load_original_rubric()
    transitions = collections.Counter()
    issues = collections.Counter()
    cases_with_issues = 0
    converted_unknown = collections.Counter()
    for shard in manifest['shards']:
        packet = json.loads((d.PUBLIC / (shard['shard_id'] + '.json')).read_text())
        for case in packet['cases']:
            cid = case['id']
            first = json.loads((d.RESULTS / 'proposals' / (cid + '.json')).read_text())['first_proposal']
            stored = json.loads((d.RESULTS / 'cases' / (cid + '.json')).read_text())
            final = stored['grade']['grade']
            transitions[str(first.get('v')) + '/' + final] += 1
            source = ''.join(case['source_blocks'][str(i)] for i in range(len(case['source_blocks'])))
            flags = []
            if not rubric.grade_result(json.dumps(first), source, len(case['requirements']))['valid']:
                flags.append('first_original_grade_schema_or_consistency_invalid')
            if set(first) != {'id', 'v', 'r', 'w', 'e', 'binding', 'map_flags', 'reference_issues', 'note'}:
                flags.append('first_evidence_fields_incomplete')
            states = dict(first.get('r', []))
            if any(states.get(e.get('k')) in ['M', 'U'] and not e.get('reasons') for e in first.get('e', [])):
                flags.append('first_missing_M_or_U_reason')
            if flags:
                issues.update(flags)
                cases_with_issues += 1
            if first.get('v') != 'U' and final == 'U':
                converted_unknown[metadata[cid]['stratum']] += 1
    reference_statuses = collections.Counter()
    reference_bindings = collections.Counter()
    reference_flags = collections.Counter()
    for file in (d.PRIVATE / 'reference-responses').glob('*.json'):
        row = json.loads(file.read_text())['response']
        reference_statuses.update(r['status'] for r in row['requirements'])
        reference_bindings[row['binding']] += 1
        reference_flags.update(d.reference_diagnosis(row)[0])
    report = {'cases': len(metadata), 'first_to_stored_verdict_counts': dict(transitions),
              'procedural_or_consistency_flags': dict(issues), 'cases_with_these_flags': cases_with_issues,
              'non_U_first_proposals_stored_U_by_stratum': dict(converted_unknown),
              'unique_reference_assessments': manifest['unique_references'],
              'unique_reference_requirement_statuses': dict(reference_statuses),
              'unique_reference_binding_statuses': dict(reference_bindings),
              'unique_reference_flags': dict(reference_flags),
              'interpretation': 'Mechanical consistency and required-field failures are distinct from semantic uncertainty. Original first proposals remain archived; stored U is not automatically model uncertainty about meaning. Reference counts are deduplicated, not repeated per source. The selected diagnostic frame is not an accuracy sample.',
              'no_primary_replacement': True, 'raw_data_exported': False}
    with (d.ROOT / 'diagnostic-inventory.json').open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report))


if __name__ == '__main__':
    main()

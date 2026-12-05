"""Classify completed gate failures from saved responses; no API or relabeling."""
import collections, hashlib, json, pathlib, re
from scoring import intact_cases, validate_vote

OUT = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118/component-measurement-gate-v1')
MODELS = ['deepseek-flash', 'claude-sonnet-5-5']


def reason(vote, outputs):
    if not isinstance(vote, dict):
        return 'missing_vote'
    if vote.get('v') == 'unclear':
        return 'semantic_unclear'
    if vote.get('v') not in ['yes', 'no']:
        return 'invalid_verdict'
    if vote['v'] == 'yes':
        oid, quote = vote.get('o'), vote.get('q')
        if not isinstance(oid, str) or oid not in outputs:
            return 'invalid_output_binding'
        if not isinstance(quote, str) or not quote:
            return 'missing_quote'
        if quote not in outputs[oid]:
            return 'quote_not_exact'
        return 'resolved_yes'
    if vote.get('o') is not None or vote.get('q') is not None:
        return 'negative_with_invalid_witness'
    return 'resolved_no'


def main():
    cases = json.loads((OUT / 'natural-inputs.remote.json').read_text())
    components = {r['id']: r['components'] for r in json.loads((OUT / 'components.remote.json').read_text())}
    models = {}
    for model in MODELS:
        saved = json.loads((OUT / ('natural-' + model + '.raw.remote.json')).read_text())
        grouped = collections.defaultdict(list)
        for row in intact_cases(saved['text']):
            if isinstance(row.get('id'), str):
                grouped[row['id']].append(row)
        lenient = collections.defaultdict(list)
        decoder = json.JSONDecoder(strict=False)
        for match in re.finditer(r'\{', saved['text']):
            try:
                row, _ = decoder.raw_decode(saved['text'], match.start())
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get('id'), str) and 'components' in row:
                lenient[row['id']].append(row)
        counts = collections.Counter()
        case_rows = []
        for case in cases:
            rows = grouped[case['id']]
            if not rows or any(r != rows[0] for r in rows):
                counts['missing_or_conflicting_case'] += 1
                continue
            row = rows[0]
            cs = {c['c']: c for c in row['components']}
            findings = {'case_hash': case['id'], 'component_count': len(components[case['reference_id']])}
            findings['component_reasons'] = [reason(cs.get(c['c']), case['outputs']) for c in components[case['reference_id']]]
            findings['whole_reason'] = reason(row.get('whole'), case['outputs'])
            for label in findings['component_reasons']:
                counts['component:' + label] += 1
            counts['whole:' + findings['whole_reason']] += 1
            if len(components[case['reference_id']]) == 1:
                component = components[case['reference_id']][0]
                a = validate_vote(cs.get(component['c']), case['outputs'])
                b = validate_vote(row.get('whole'), case['outputs'])
                findings['single_component_text_identical_to_reference'] = component['text'] == case['target']
                findings['resolved_single_component_whole_disagree'] = a is not None and b is not None and a != b
                counts['single_component_whole_disagreement'] += findings['resolved_single_component_whole_disagree']
            case_rows.append(findings)
        expected_ids = {c['id'] for c in cases}
        models[model] = {'stop': saved['stop'], 'counts': dict(counts), 'cases': case_rows,
                         'strict_intact_expected_cases': sum(bool(grouped[c]) for c in expected_ids),
                         'strict_expected_case_row_instances': sum(len(grouped[c]) for c in expected_ids),
                         'raw_control_character_parser_expected_cases': len(set(lenient) & expected_ids),
                         'unexpected_strict_case_ids': len(set(grouped) - expected_ids),
                         'conflicting_strict_cases': sum(any(r != rs[0] for r in rs) for rs in grouped.values())}
    result = {'models': models, 'labels_changed': False, 'new_API_calls': 0, 'raw_processing_remote': True,
              'interpretation': 'Structural missing evidence and semantic disagreements are distinguished; no invalid quote is repaired or replaced.'}
    (OUT / 'resolution-diagnosis.json').write_text(json.dumps(result, indent=2))
    files = ['preparation-summary.json', 'control-summary.json', 'reference-summary.json', 'natural-summary.json',
             'gate-summary.json', 'resolution-diagnosis.json']
    receipt = {'artifact_sha256': {name: hashlib.sha256((OUT / name).read_bytes()).hexdigest() for name in files},
               'raw_processing_remote': True, 'no_new_API_calls_for_diagnosis': True}
    (OUT / 'aggregate-receipt.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps({m: d['counts'] for m, d in models.items()}))


if __name__ == '__main__':
    main()

"""Read-only category audit of omitted/invalid measurement rows, on remote data."""
import collections, hashlib, json, pathlib, re

BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
ROOT = BASE / 'five-milestone-measurement-v3'


def objects(text):
    decoder = json.JSONDecoder()
    for m in re.finditer(r'\{', text):
        try:
            row, _ = decoder.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(row, dict) and 'id' in row:
            yield row


def main():
    plan = json.loads((ROOT / 'plan.remote.json').read_text())
    frames = {f['frame_id']: f for f in plan['frames']}
    api = BASE.parent / 'frontier-followup-20261117'
    ledger = json.loads((api / 'pilot-budget.json').read_text())
    bytag = collections.defaultdict(list)
    for key, record in ledger['calls'].items():
        bytag[record['tag']].append(key)
    groups = collections.defaultdict(list)
    for task in plan['tasks']:
        d = json.loads((ROOT / 'decisions' / (task['task_id'] + '.json')).read_text())
        if len(d['decisions']) < len(task['references']):
            groups[frames[task['frame_id']]['metadata']['stage']].append((task, d))
    stats = collections.Counter()
    stage_stats = {}
    for stage, items in groups.items():
        counts = collections.Counter()
        for task, result in sorted(items, key=lambda pair: pair[0]['task_id'])[:3]:
            saved = None
            for key in bytag['five-milestones:positions-v1:' + task['task_id']]:
                candidate = json.loads((api / 'calls' / (key + '.json')).read_text())
                if hashlib.sha256(json.dumps(candidate, sort_keys=True).encode()).hexdigest() == result['raw_response_sha256']:
                    saved = candidate
                    break
            assert saved is not None
            data = json.loads(saved['prompt'].split('\nDATA:\n', 1)[1])
            outputs = data['outputs']
            expected = {r['id'] for r in task['references']}
            valid = {r['id'] for r in result['decisions']}
            grouped = collections.defaultdict(list)
            for row in objects(saved['text']):
                if type(row['id']) is int and str(row['id']) in expected - valid:
                    counts['numeric_target_id_exact_string_match'] += 1
                if row['id'] in expected - valid:
                    grouped[row['id']].append(row)
            counts['sampled_batches'] += 1
            all_rows = list(objects(saved['text']))
            counts['intact_id_objects_total'] += len(all_rows)
            if not all_rows:
                counts['no_id_object_response_chars'] += len(saved['text'])
                decoder = json.JSONDecoder()
                for start in re.finditer(r'\{', saved['text']):
                    try:
                        node, _ = decoder.raw_decode(saved['text'], start.start())
                    except ValueError:
                        continue
                    if isinstance(node, dict):
                        counts['shape:' + ','.join(sorted(node))] += 1
            for row in all_rows:
                if row['id'] not in expected:
                    counts['unexpected_id_type:' + type(row['id']).__name__] += 1
            for rid in expected - valid:
                rows = grouped[rid]
                if not rows:
                    counts['no_intact_expected_id_row'] += 1
                    continue
                if any(r != rows[0] for r in rows):
                    counts['conflicting_duplicate_rows'] += 1
                    continue
                row = rows[0]
                oid = row.get('output_id')
                view = row.get('view_text')
                flags = []
                if oid not in outputs and not (oid is None and view == ''):
                    flags.append('invalid_output_binding_' + type(oid).__name__)
                if type(oid) is int and str(oid) in outputs and isinstance(view, str) and view in outputs[str(oid)]:
                    counts['numeric_id_has_exact_source_binding'] += 1
                if not isinstance(view, str) or (view and not any(view in s for s in outputs.values())):
                    flags.append('span_not_exact_in_any_source')
                if type(row.get('semantic_content_faithful')) is not bool:
                    flags.append('faithfulness_not_bool')
                if row.get('status') not in ['full', 'partial', 'qualified', 'absent', 'unclear']:
                    flags.append('invalid_status')
                if (row.get('status') == 'full') != row.get('semantic_content_faithful'):
                    flags.append('status_faithfulness_conflict')
                if row.get('view_form') not in ['asserted', 'reported', 'hypothetically_depicted', 'bare_denial', 'none']:
                    flags.append('invalid_view_form')
                if row.get('uncertainty_scope') not in ['none', 'holder_identity', 'holder_existence', 'proposition_content', 'unclear']:
                    flags.append('invalid_uncertainty_scope')
                if not isinstance(row.get('notes'), str):
                    flags.append('invalid_notes')
                if not flags:
                    flags.append('other_validation_failure')
                counts[' | '.join(sorted(flags))] += 1
        stage_stats[stage] = dict(counts)
        stats.update(counts)
    output = {'sample_rule': 'First three affected batches by immutable task hash per stage; no outcome-based selection.',
              'counts': dict(stats), 'by_stage': stage_stats, 'labels_changed': False,
              'new_API_calls': 0, 'source_text_exported': False}
    (ROOT / 'measurement-row-diagnosis.json').write_text(json.dumps(output, indent=2))
    print(json.dumps(output['counts']))


if __name__ == '__main__':
    main()

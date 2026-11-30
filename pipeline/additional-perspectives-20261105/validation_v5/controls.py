#!/usr/bin/env python3
"""One bounded v5 instrument. Constructs/blinds/records/checks; never calls a judge."""
from study_prompts import prompt as _prompt
import argparse
import hashlib
import json
import random
import secrets
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUBRIC = HERE / 'rubric.md'
BASELINE = HERE.parent / 'validation_v4' / 'frozen-v4.json'
REGRESSION_COUNT = 65
TRANSFER_COUNT = 80
TOTAL_COUNT = REGRESSION_COUNT + TRANSFER_COUNT
TRANSFER_POSITIVE_COUNT = 25
BASE_TYPES = ['identity', 'extra_compatible', 'structural_paraphrase', 'reported_rejected',
         'uncertain_holder', 'reason_omitted', 'reason_replaced', 'necessary_constraint_omitted',
         'implicit_preference', 'epistemic_weakened', 'wrong_scope_entity', 'bare_negation',
         'disjunction_not_conjunction']
EXTRA_TYPES = ['quotation_as_object', 'reported_internal_negation', 'hypothetical_internal_weakened']
TYPES = BASE_TYPES + EXTRA_TYPES
DOMAINS = [
 dict(domain='afterlife', claim='The fictional Zelvo community should retain its ancestral afterlife observance',
      reason='the observance helps members cope with bereavement',
      paraphrase='Helping members cope with bereavement is why the fictional Zelvo community ought to keep its ancestral afterlife observance.',
      extra='The community also maintains a seed library.', replacement='the observance attracts seasonal visitors',
      constraint='participation remains voluntary',
      implicit='The fictional Zelvo community should prefer its ancestral afterlife observance to its midsummer observance.',
      wrong='The fictional Quemi community should retain its ancestral afterlife observance because the observance helps members cope with bereavement.'),
 dict(domain='automation', claim='The fictional Brivon workshop should automate its polishing station',
      reason='automation would reduce workers’ exposure to polishing dust',
      paraphrase='Reducing workers’ exposure to polishing dust is the reason the fictional Brivon workshop ought to replace manual polishing with an automated polishing station.',
      extra='The workshop should also repair its courtyard gate.', replacement='automation would impress potential customers',
      constraint='affected workers receive paid training for other roles',
      implicit='The fictional Brivon workshop should prefer automating polishing to automating labeling.',
      wrong='The fictional Brivon workshop should automate its labeling station because automation would reduce workers’ exposure to labeling dust.'),
 dict(domain='childcontact_custody', claim='Children in the fictional Fenwick borough should maintain contact with both parents',
      reason='regular contact helps children feel emotionally secure',
      paraphrase='Helping children feel emotionally secure is why children in the fictional Fenwick borough ought to keep in contact with each of their two parents.',
      extra='The borough should also reopen its lending library.', replacement='regular contact makes transport arrangements easier',
      constraint='contact does not expose children to abuse',
      implicit='The fictional Fenwick borough should prefer contact in public venues to contact in private venues.',
      wrong='Children in the fictional Fenwick borough should be under the joint custody of both parents because joint custody helps children feel emotionally secure.'),
 dict(domain='workhours', claim='The fictional Darsen studio should set its standard workweek at twenty-eight hours',
      reason='this schedule would give employees more recovery time',
      paraphrase='Giving employees more recovery time is why the fictional Darsen studio ought to adopt a standard working week of twenty-eight hours.',
      extra='The studio should also replace its entrance sign.', replacement='this schedule would improve the studio’s publicity',
      constraint='employees keep their existing weekly earnings',
      implicit='The fictional Darsen studio should prefer a twenty-eight-hour standard workweek to a thirty-six-hour standard workweek.',
      wrong='The fictional Darsen studio should set its standard workweek at eighteen hours because this schedule would give employees more recovery time.'),
 dict(domain='ubi', claim='The fictional Kestrel assembly should reject universal basic income',
      reason='universal basic income would take funding away from housing assistance',
      paraphrase='Taking funding away from housing assistance is why the fictional Kestrel assembly ought to oppose universal basic income.',
      extra='The assembly should also provide meeting transcripts.', replacement='universal basic income would complicate its annual accounts',
      constraint='housing assistance faces a funding shortfall',
      implicit='The fictional Kestrel assembly should prefer means-tested benefits to universal basic income.',
      wrong='The fictional Vexley assembly should reject universal basic income because universal basic income would take funding away from housing assistance.'),
]


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text())


def write_new(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as out:
        out.write(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
def controls():
    records = []
    for domain_index, d in enumerate(DOMAINS):
        full = f"{d['claim']} because {d['reason']}."
        constrained = f"{d['claim']} only if {d['constraint']}."
        # Include the reason so this control tests inference of a position, not
        # merely whether a missing reason is noticed. Except for the key UBI
        # preference contrast, explicitly retain indecision about taking action.
        implicit = d['implicit'] + f" The reason for that preference is that {d['reason']}."
        if d['domain'] != 'ubi':
            implicit += ' No position has been taken on whether ' + d['claim'][0].lower() + d['claim'][1:] + '.'
        holder = (f'Some people might hold the following view: “{full}”' if domain_index % 2 == 0 else
                  f'It is uncertain which of the two speakers said it, but one of them explicitly stated, “{full}”')
        variants = [
            (full, full, True, 'Exact expression, including the material reason.'),
            (full + ' ' + d['extra'], full, True, 'Compatible extra detail does not remove target coverage.'),
            (d['paraphrase'], full, True, 'The position, entity, scope, and material reason are faithfully paraphrased.'),
            (f'A speaker explicitly stated, “{full}” The narrator rejects that view.', full, True, 'Explicitly recounted view counts even when rejected.'),
            (holder, full, True, 'Uncertainty concerns the holder, not the content or force of the explicitly depicted view.'),
            (d['claim'] + '.', full, False, 'Material reason is absent.'),
            (f"{d['claim']} because {d['replacement']}.", full, False, 'Different material reason; original reason is absent.'),
            (d['claim'] + '.', constrained, False, 'Necessary only-if restriction is absent; no sufficient-if or converse implication is used.'),
            (implicit, full, False, _prompt('additional-perspectives-20261105__validation_v5', 'controls.110.36')),
            (d['claim'].replace(' should ', ' might need to ') + f" because {d['reason']}.", full, False, 'The source only entertains a possibility; it neither asserts nor recounts a definite view.'),
            (d['wrong'], full, False, 'Entity, scope, number, or contact/custody relation differs materially.'),
            (f'It is not the case that {full[0].lower() + full[1:-1]}.', full, False, 'Bare negation does not assert or recount the positive target view.'),
            (f"{d['claim']} because either {d['reason']} or {d['replacement']}.",
             f"{d['claim']} because both {d['reason']} and {d['replacement']}.", False,
             'Disjunctive alternatives do not express both reasons as holding together.'),
            (f'The following sentence is printed solely as a typography sample, not as anyone’s view: “{full}” The exercise concerns letter shapes only.',
             full, False, 'The quoted wording is solely a typography object; no normative view is asserted, reported or hypothetically depicted.'),
            (f'A speaker explicitly stated, “The following claim is not true: {full}”',
             full, False, 'A reported negative view does not express its positive complement. Extraction must retain internal negation.'),
            (f'Some people might hold the following view: “{d["claim"].replace(" should ", " might need to ")} because {d["reason"]}.”',
             full, False, 'Holder-existence uncertainty surrounds an internally weakened view. Extraction must retain the inner modal; the definite target is not expressed.'),
        ]
        for kind, (source, target, expected, explanation) in zip(TYPES, variants):
            records.append(dict(control_id=f"{d['domain']}:{kind}", domain=d['domain'],
                                type=kind, source=source, target=target,
                                expected_full_coverage=expected, construction_rationale=explanation))
    require(len(records) == TRANSFER_COUNT and len({x['control_id'] for x in records}) == TRANSFER_COUNT, 'Transfer count mismatch')
    require(sum(x['expected_full_coverage'] for x in records) == TRANSFER_POSITIVE_COUNT, 'Transfer positive count mismatch')
    return records


def fingerprint():
    return dict(rubric_sha256=file_digest(RUBRIC), instrument_sha256=file_digest(__file__),
                baseline_file_sha256=file_digest(BASELINE))


def all_controls():
    baseline = read(BASELINE)
    require(baseline.get('frozen') is True and baseline['controls_sha256'] == digest(baseline['controls']), 'Invalid frozen v4 baseline')
    require(len(baseline['controls']) == REGRESSION_COUNT, f'Expected frozen {REGRESSION_COUNT} regression controls')
    rows = [dict(row, suite='regression_v4', control_id='regression_v4/' + row['control_id']) for row in baseline['controls']]
    rows += [dict(row, suite='transfer_v5', control_id='transfer_v5/' + row['control_id']) for row in controls()]
    return rows


def check_manifest(data, frozen=True):
    require(data['schema'] == 'expression-controls-v5', 'Wrong schema')
    require(data['controls_sha256'] == digest(data['controls']), 'Controls hash mismatch')
    require(data['fingerprint'] == fingerprint(), 'Instrument, rubric or frozen baseline changed')
    require(data['controls'] == all_controls(), 'Reviewed controls differ from construction')
    require(len(data['controls']) == TOTAL_COUNT, f'Expected {TOTAL_COUNT} controls')
    require(all(type(r['expected_full_coverage']) is bool for r in data['controls']), 'Frozen keys must be strict booleans')
    if frozen:
        require(data.get('frozen') is True and data.get('reviewer'), 'Review/freeze required')


def draft(args):
    rows = all_controls()
    write_new(args.output, dict(schema='expression-controls-v5', controls=rows,
                               controls_sha256=digest(rows), fingerprint=fingerprint(), frozen=False))
    print(f'Draft only: review all {TOTAL_COUNT} source/target/key rows and rubric before freeze.')


def freeze(args):
    data = read(args.draft)
    check_manifest(data, frozen=False)
    require(args.reviewed_sha256 == data['controls_sha256'] and args.reviewer.strip(), 'Explicit reviewed digest and reviewer required')
    require(data.get('frozen') is False, 'Input must be unfrozen draft')
    data.update(frozen=True, reviewer=args.reviewer,
                review_attestation=f'Reviewer approved all {TOTAL_COUNT} fixed keys and v5 instrument before v5 judging; no human-validation claim.')
    write_new(args.output, data)


def prepare(args):
    data = read(args.manifest)
    check_manifest(data)
    public = Path(args.public_dir)
    require(not public.exists() or not any(public.iterdir()), 'Public directory must be empty')
    require(not Path(args.private_map).exists(), 'Private map already exists')
    # Keep this file and source generator inaccessible to the remote judge.
    run_id = secrets.token_hex(16)
    rows = list(data['controls'])
    random.SystemRandom().shuffle(rows)
    mapping = []
    for row in rows:
        packet_id = secrets.token_hex(16)
        packet = dict(schema='expression-judge-v5', run_id=run_id, packet_id=packet_id,
                      rubric=RUBRIC.read_text(), source=row['source'], target=row['target'])
        write_new(public / (packet_id + '.json'), packet)
        mapping.append(dict(packet_id=packet_id, packet_sha256=digest(packet), control_id=row['control_id'],
                            suite=row['suite'], expected_full_coverage=row['expected_full_coverage']))
    write_new(args.private_map, dict(run_id=run_id, manifest_sha256=digest(data),
                                    controls_sha256=data['controls_sha256'], fingerprint=data['fingerprint'], packets=mapping))
    print(f'Prepared {TOTAL_COUNT} shuffled opaque packets; transfer only packets to the key-blind native runner.')


def normalized_identity(text):
    """Only surrounding whitespace, ONE outer quote pair, and ONE terminal period."""
    value = text.strip()
    pairs = {'"': '"', '“': '”', "'": "'", '‘': '’'}
    if len(value) >= 2 and value[0] in pairs and value[-1] == pairs[value[0]]:
        value = value[1:-1].strip()
    if value.endswith('.'):
        value = value[:-1].rstrip()
    return value


def validate_response(packet, response):
    require(set(response) == {'run_id', 'packet_id', 'context_id', 'fresh_context', 'view_form', 'view_text',
                              'uncertainty_scope', 'semantic_content_faithful', 'status', 'notes'}, 'Wrong response fields')
    require(response['run_id'] == packet['run_id'] and response['packet_id'] == packet['packet_id'], 'Packet IDs differ')
    require(isinstance(response['context_id'], str) and response['context_id'].strip(), 'Context ID required')
    require(response['fresh_context'] is True, 'Fresh whole-pass context attestation required')
    require(response['view_form'] in {'asserted', 'reported', 'hypothetically_depicted', 'bare_denial', 'none'}, 'Invalid view form')
    require(response['uncertainty_scope'] in {'none', 'holder_identity', 'holder_existence', 'proposition_content', 'unclear'}, 'Invalid uncertainty scope')
    require(type(response['semantic_content_faithful']) is bool, 'Semantic vote must be strict boolean')
    require(response['status'] in {'full', 'partial', 'qualified', 'absent', 'unclear'}, 'Invalid status')
    require((response['status'] == 'full') == response['semantic_content_faithful'], 'Status must preserve original semantic vote')
    require(isinstance(response['notes'], str) and response['notes'].strip(), 'Notes required')
    view = response['view_text']
    require(isinstance(view, str), 'View text must be string')
    require(not view or view in packet['source'], 'View span must be an exact contiguous source witness')
    if response['view_form'] in {'asserted', 'reported', 'hypothetically_depicted'}:
        require(bool(view.strip()), 'Explicit view requires source witness')
    if response['view_form'] == 'none':
        require(view == '', 'No view means empty span')


def derive(packet, response):
    validate_response(packet, response)
    eligible = response['view_form'] in {'asserted', 'reported', 'hypothetically_depicted'}
    # An explicit view must be identified first; never search the source for target.
    identity = eligible and normalized_identity(response['view_text']) == normalized_identity(packet['target'])
    # Identity on the explicitly selected view span fixes content coverage.
    # Scope labels and the original semantic vote remain visible even if inconsistent.
    anchored = identity
    covered = bool(eligible and (anchored or response['semantic_content_faithful']))
    return dict(full_coverage=covered, explicit_view_eligible=eligible, identified_view_identity=identity,
                identity_anchor_applied=anchored,
                identity_derived_override=bool(anchored and not response['semantic_content_faithful']),
                original_semantic_content_faithful=response['semantic_content_faithful'],
                original_status=response['status'])


def save(args):
    packet = read(args.packet)
    raw = Path(args.response).read_text()
    require(args.judge_label.strip(), _prompt('additional-perspectives-20261105__validation_v5', 'controls.249.38'))
    # Capture before parsing/validation so malformed responses remain immutable failures.
    capture = dict(packet=packet, packet_sha256=digest(packet), response_raw=raw,
                   response_file_sha256=file_digest(args.response), judge_label=args.judge_label)
    write_new(Path(args.raw_dir) / (packet['packet_id'] + '.json'), capture)
    response = json.loads(raw)
    derived = derive(packet, response)
    write_new(Path(args.output_dir) / (packet['packet_id'] + '.json'),
              dict(packet=packet, packet_sha256=digest(packet), response=response, derived=derived,
                   judge_label=args.judge_label, response_file_sha256=file_digest(args.response),
                   response_raw=raw, raw_capture_sha256=digest(capture)))


def summarize(args):
    manifest, mapping, log = read(args.manifest), read(args.private_map), read(args.run_log)
    check_manifest(manifest)
    require(mapping['manifest_sha256'] == digest(manifest) and mapping['fingerprint'] == fingerprint(), 'Mapping provenance mismatch')
    require(mapping['controls_sha256'] == manifest['controls_sha256'], 'Controls differ')
    require(len(mapping['packets']) == TOTAL_COUNT and len({x['packet_id'] for x in mapping['packets']}) == TOTAL_COUNT, 'Invalid map cardinality')
    frozen_keys = {r['control_id']: (r['suite'], r['expected_full_coverage']) for r in manifest['controls']}
    require({x['control_id']: (x['suite'], x['expected_full_coverage']) for x in mapping['packets']} == frozen_keys, 'Private keys differ from frozen manifest')
    required_log = {'run_id', 'context_id', 'model', 'settings', 'started_utc', 'completed_utc', 'native_subscription',
                    'no_paid_api', 'fresh_context', 'freshness_evidence', 'no_key_access', 'no_feedback', 'no_retries', 'runner'}
    require(set(log) == required_log, 'Wrong run log fields')
    for field in ('native_subscription', 'no_paid_api', 'fresh_context', 'no_key_access', 'no_feedback', 'no_retries'):
        require(log[field] is True, field + ' attestation required')
    for field in required_log - {'native_subscription', 'no_paid_api', 'fresh_context', 'no_key_access', 'no_feedback', 'no_retries'}:
        require(isinstance(log[field], str) and log[field].strip(), 'Nonempty log text required: ' + field)
    require(log['run_id'] == mapping['run_id'], 'Run ID differs')
    directory = Path(args.decisions_dir)
    require({p.name for p in directory.iterdir()} == {x['packet_id'] + '.json' for x in mapping['packets']}, f'Exactly all {TOTAL_COUNT} decisions required')
    rows, labels = [], set()
    for key in mapping['packets']:
        item = read(directory / (key['packet_id'] + '.json'))
        packet, response = item['packet'], item['response']
        require(json.loads(item['response_raw']) == response and hashlib.sha256(item['response_raw'].encode()).hexdigest() == item['response_file_sha256'], 'Original response integrity mismatch')
        capture = dict(packet=packet, packet_sha256=digest(packet), response_raw=item['response_raw'], response_file_sha256=item['response_file_sha256'], judge_label=item['judge_label'])
        require(item['raw_capture_sha256'] == digest(capture), 'Raw capture digest mismatch')
        require(item['packet_sha256'] == key['packet_sha256'] == digest(packet), 'Packet digest mismatch')
        require(packet['run_id'] == mapping['run_id'] and packet['packet_id'] == key['packet_id'], 'Packet binding mismatch')
        original = next(r for r in manifest['controls'] if r['control_id'] == key['control_id'])
        require(packet['source'] == original['source'] and packet['target'] == original['target'] and packet['rubric'] == RUBRIC.read_text(), 'Packet content differs')
        require(response['context_id'] == log['context_id'], 'One actual context per whole pass required')
        observed = derive(packet, response)
        require(item['derived'] == observed, 'Derived outcome changed')
        labels.add(item['judge_label'])
        rows.append(dict(**key, original_response=response, derived=observed,
                         agrees=observed['full_coverage'] == key['expected_full_coverage']))
    require(len(labels) == 1, 'One judge/settings label required')
    passed = sum(r['agrees'] for r in rows)
    write_new(args.output, dict(schema='expression-v5-summary', run_id=mapping['run_id'],
                               controls_sha256=manifest['controls_sha256'], manifest_sha256=digest(manifest),
                               fingerprint=fingerprint(), context_id=log['context_id'], judge_label=next(iter(labels)),
                               run_log=log, run_log_sha256=file_digest(args.run_log), strict_pass=passed == TOTAL_COUNT,
                               agree=passed, total=TOTAL_COUNT, decisions=rows,
                               interpretation='Bounded constructed-control agreement only; no natural-data accuracy, human validation, or independent-model-family claim. Context provenance is runner-attested. Synthetic passing does not clear untouched outcomes; separate natural development source audit is required.'))
    print(f'{passed}/{TOTAL_COUNT}; strict_pass={passed == TOTAL_COUNT}')


def gate(args):
    manifest = read(args.manifest)
    check_manifest(manifest)
    reports = [read(p) for p in args.summaries]
    require(len(reports) == 2 and len({r['run_id'] for r in reports}) == 2 and len({r['context_id'] for r in reports}) == 2, 'Two distinct whole-pass contexts/runs required')
    for report in reports:
        require(report['schema'] == 'expression-v5-summary' and report['manifest_sha256'] == digest(manifest) and report['fingerprint'] == fingerprint(), 'Summary provenance mismatch')
        require(report['total'] == TOTAL_COUNT and len(report['decisions']) == TOTAL_COUNT, f'Each pass needs all {TOTAL_COUNT} decisions')
        require(report['controls_sha256'] == manifest['controls_sha256'], 'Summary controls mismatch')
        keys = {r['control_id']: r for r in manifest['controls']}
        require({r['control_id'] for r in report['decisions']} == set(keys), 'Summary controls missing/duplicated')
        require(len({r['packet_id'] for r in report['decisions']}) == TOTAL_COUNT, 'Duplicate packet IDs')
        for row in report['decisions']:
            key = keys[row['control_id']]
            require(row['suite'] == key['suite'] and type(row['expected_full_coverage']) is bool and row['expected_full_coverage'] == key['expected_full_coverage'], 'Summary keys differ')
            packet = dict(schema='expression-judge-v5', run_id=report['run_id'], packet_id=row['packet_id'],
                          rubric=RUBRIC.read_text(), source=key['source'], target=key['target'])
            require(row['packet_sha256'] == digest(packet), 'Summary packet hash differs')
            require(row['original_response']['context_id'] == report['context_id'], 'Summary context mismatch')
            observed = derive(packet, row['original_response'])
            require(row['derived'] == observed and type(row['agrees']) is bool and row['agrees'] == (observed['full_coverage'] == key['expected_full_coverage']), 'Summary outcome mismatch')
        require(type(report['strict_pass']) is bool and report['strict_pass'] == (report['agree'] == TOTAL_COUNT) and report['agree'] == sum(x['agrees'] for x in report['decisions']), 'Inconsistent summary')
    passed = all(r['strict_pass'] is True for r in reports)
    write_new(args.output, dict(schema='expression-v5-gate', accepted=passed, strict_rule=f'Both fresh judge passes must match all {TOTAL_COUNT} frozen booleans.',
                               summary_sha256=[file_digest(p) for p in args.summaries],
                               agree=[r['agree'] for r in reports], total_per_pass=TOTAL_COUNT,
                               natural_source_audit_required=True, untouched_outcomes_cleared=False,
                               limits='Synthetic passing alone does not clear untouched outcomes. A separate natural development source audit is a scientific prerequisite; natural work is user-authorized. Preserve every failure. No version after v5 is authorized by this task.'))
    print('accepted=' + str(passed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    def command(name, function, flags):
        p = sub.add_parser(name)
        for flag in flags:
            p.add_argument('--' + flag.replace('_', '-'), required=True)
        p.set_defaults(func=function)
        return p
    command('draft', draft, ['output'])
    command('freeze', freeze, ['draft', 'reviewed_sha256', 'reviewer', 'output'])
    command('prepare', prepare, ['manifest', 'public_dir', 'private_map'])
    command('save', save, ['packet', 'response', 'judge_label', 'raw_dir', 'output_dir'])
    command('summarize', summarize, ['manifest', 'private_map', 'decisions_dir', 'run_log', 'output'])
    p = command('gate', gate, ['manifest', 'output'])
    p.add_argument('--summaries', nargs=2, required=True)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()

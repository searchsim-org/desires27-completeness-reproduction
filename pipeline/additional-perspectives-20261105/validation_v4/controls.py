#!/usr/bin/env python3
"""Construct, freeze, blind, record, and summarize expression controls; no judge/API."""
from study_prompts import prompt as _prompt
import argparse
import hashlib
import json
import random
import secrets
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUBRIC = HERE / 'rubric.md'
TYPES = ['identity', 'extra_compatible', 'structural_paraphrase', 'reported_rejected',
         'uncertain_holder', 'reason_omitted', 'reason_replaced', 'necessary_constraint_omitted',
         'implicit_preference', 'epistemic_weakened', 'wrong_scope_entity', 'bare_negation',
         'disjunction_not_conjunction']
DOMAINS = [
 dict(domain='afterlife', claim='The fictional Luma community should preserve its afterlife ritual',
      reason='the ritual gives its members comfort',
      paraphrase='For members of the fictional Luma community, comfort is provided by the afterlife ritual; this is why that community ought to preserve it.',
      extra='The community also holds a spring festival.',
      replacement='the ritual attracts visitors',
      constraint='its members can decline participation without penalty',
      implicit='The fictional Luma community should prefer the afterlife ritual to the harvest ritual.',
      wrong='The fictional Neri community should preserve its afterlife ritual because the ritual gives its members comfort.'),
 dict(domain='automation', claim='The fictional Orin factory should automate its packing line',
      reason='automation would reduce repetitive strain for packing workers',
      paraphrase='Reducing repetitive strain for packing workers is the reason the fictional Orin factory ought to replace manual packing with an automated packing line.',
      extra='The factory should also repaint its loading bay.',
      replacement='automation would make the factory more attractive to investors',
      constraint='every displaced packing worker has access to paid retraining',
      implicit='The fictional Orin factory should prefer automating packing to automating sorting.',
      wrong='The fictional Orin factory should automate its sorting line because automation would reduce repetitive strain for sorting workers.'),
 dict(domain='childcontact_custody', claim='Children in the fictional Vale district should have contact with both parents',
      reason='continued contact supports their emotional stability',
      paraphrase='Supporting the emotional stability of children in the fictional Vale district is the reason they ought to maintain contact with each of their two parents.',
      extra='The district should also maintain a public playground.',
      replacement='continued contact makes scheduling simpler',
      constraint='contact can occur without exposing the child to violence',
      implicit='The fictional Vale district should prefer supervised contact arrangements to unsupervised contact arrangements.',
      wrong='Children in the fictional Vale district should be in the joint custody of both parents because joint custody supports their emotional stability.'),
 dict(domain='workhours', claim='The fictional Mira firm should reduce its standard workweek to thirty hours',
      reason='a shorter workweek would reduce employee exhaustion',
      paraphrase='Reducing employee exhaustion is why the fictional Mira firm ought to make thirty hours its standard working week.',
      extra='The firm should also install bicycle racks.',
      replacement='a shorter workweek would improve the firm’s public image',
      constraint='employees retain their current weekly pay',
      implicit='The fictional Mira firm should prefer a thirty-hour standard workweek to a thirty-two-hour standard workweek.',
      wrong='The fictional Mira firm should reduce its standard workweek to twenty hours because a shorter workweek would reduce employee exhaustion.'),
 dict(domain='ubi', claim='The fictional Sora council should oppose universal basic income',
      reason='universal basic income would divert funds from disability support',
      paraphrase='Diverting funds away from disability support is the reason the fictional Sora council ought to reject universal basic income.',
      extra='The council should also improve its public meeting notices.',
      replacement='universal basic income would make budget reporting harder',
      constraint='disability support is at risk of funding cuts',
      implicit='The fictional Sora council should prefer targeted welfare to universal basic income.',
      wrong='The fictional Tavi council should oppose universal basic income because universal basic income would divert funds from disability support.'),
]


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write_new(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as out:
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
            (implicit, full, False, _prompt('additional-perspectives-20261105__validation_v4', 'controls.101.36')),
            (d['claim'].replace(' should ', ' might need to ') + f" because {d['reason']}.", full, False, 'The source only entertains a possibility; it neither asserts nor recounts a definite view.'),
            (d['wrong'], full, False, 'Entity, scope, number, or contact/custody relation differs materially.'),
            (f'It is not the case that {full[0].lower() + full[1:-1]}.', full, False, 'Bare negation does not assert or recount the positive target view.'),
            (f"{d['claim']} because either {d['reason']} or {d['replacement']}.",
             f"{d['claim']} because both {d['reason']} and {d['replacement']}.", False,
             'Disjunctive alternatives do not express both reasons as holding together.'),
        ]
        for kind, (source, target, expected, explanation) in zip(TYPES, variants):
            records.append(dict(control_id=f"{d['domain']}:{kind}", domain=d['domain'],
                                type=kind, source=source, target=target,
                                expected_full_coverage=expected, construction_rationale=explanation))
    assert len(records) == 65 and len({x['control_id'] for x in records}) == 65
    assert sum(x['expected_full_coverage'] for x in records) == 25
    return records


def draft(args):
    rows = controls()
    write_new(args.output, dict(schema='expression-controls-v4-draft', controls=rows,
                               controls_sha256=digest(rows), rubric_sha256=hashlib.sha256(RUBRIC.read_bytes()).hexdigest()))
    print('Draft written; review all source/target/key rows before freeze. controls_sha256=' + digest(rows))


def freeze(args):
    assert args.reviewer.strip(), 'Reviewer identity is required.'
    data = read(args.draft)
    assert data['schema'] == 'expression-controls-v4-draft'
    assert args.reviewed_sha256 == data['controls_sha256'] == digest(data['controls'])
    assert data['controls'] == controls(), 'Generator differs from reviewed draft.'
    assert data['rubric_sha256'] == hashlib.sha256(RUBRIC.read_bytes()).hexdigest()
    write_new(args.output, dict(**data, frozen=True, reviewer=args.reviewer,
                               review_attestation='Reviewer approved all 65 fixed keys before candidate judging.'))
    print('Frozen manifest written without overwriting any existing file.')


def prepare(args):
    public_dir = Path(args.public_dir)
    assert not public_dir.exists() or not any(public_dir.iterdir()), 'Public output directory must be empty.'
    assert not Path(args.private_map).exists(), 'Private map already exists.'
    manifest = read(args.manifest)
    assert manifest.get('frozen') is True
    assert manifest['controls_sha256'] == digest(manifest['controls'])
    assert manifest['rubric_sha256'] == hashlib.sha256(RUBRIC.read_bytes()).hexdigest()
    run = secrets.token_hex(16)
    shuffled = list(manifest['controls'])
    random.SystemRandom().shuffle(shuffled)
    private_map = []
    # Public packets have random identifiers and no domain/type/key/construction metadata.
    for row in shuffled:
        opaque = secrets.token_hex(16)
        packet = dict(schema='expression-judge-v4', run_id=run, packet_id=opaque,
                      rubric=RUBRIC.read_text(), source=row['source'], target=row['target'])
        write_new(Path(args.public_dir) / f'{opaque}.json', packet)
        private_map.append(dict(packet_id=opaque, packet_sha256=digest(packet),
                                control_id=row['control_id'], expected_full_coverage=row['expected_full_coverage']))
    write_new(args.private_map, dict(run_id=run, controls_sha256=manifest['controls_sha256'],
                                   rubric_sha256=manifest['rubric_sha256'], packets=private_map))
    print(f'Prepared 65 blinded packets for run {run}; keep private map outside judge access.')


def save(args):
    assert args.judge_label.strip(), 'Judge/settings label is required.'
    packet, response = read(args.packet), read(args.response)
    validate_response(packet, response)
    record = dict(packet_sha256=digest(packet), packet=packet, response=response,
                  judge_label=args.judge_label)
    write_new(Path(args.output_dir) / f"{packet['packet_id']}.json", record)
    print('Recorded immutable decision (exclusive creation, no overwrite).')


def validate_response(packet, response):
    assert set(response) == {'run_id', 'packet_id', 'context_id', 'fresh_context', 'status',
                             'full_coverage', 'source_quote', 'rationale'}
    assert response['run_id'] == packet['run_id'] and response['packet_id'] == packet['packet_id']
    assert isinstance(response['context_id'], str) and response['context_id'].strip()
    assert response['fresh_context'] is True  # Fresh judge pass, not a fresh context per item.
    assert response['status'] in {'full', 'partial', 'qualified', 'absent'}
    assert type(response['full_coverage']) is bool
    assert response['full_coverage'] == (response['status'] == 'full')
    assert isinstance(response['rationale'], str) and response['rationale'].strip()
    assert isinstance(response['source_quote'], str)
    if response['full_coverage']:
        assert response['source_quote'].strip() and response['source_quote'] in packet['source'], 'Positive requires exact contiguous source quote.'
    elif response['source_quote']:
        assert response['source_quote'] in packet['source']


def summarize(args):
    mapping = read(args.private_map)
    rows, contexts, judge_labels = [], set(), set()
    expected_files = {x['packet_id'] + '.json' for x in mapping['packets']}
    found_files = {x.name for x in Path(args.decisions_dir).glob('*.json')}
    assert found_files == expected_files, 'Requires exactly all 65 decisions, no extras or missing records.'
    assert len(mapping['packets']) == 65
    for key in mapping['packets']:
        item = read(Path(args.decisions_dir) / (key['packet_id'] + '.json'))
        packet, response = item['packet'], item['response']
        judge_labels.add(item['judge_label'])
        assert item['packet_sha256'] == key['packet_sha256'] == digest(packet)
        assert packet['run_id'] == mapping['run_id']
        validate_response(packet, response)
        contexts.add(response['context_id'])
        rows.append(dict(control_id=key['control_id'], packet_id=key['packet_id'],
                         expected=key['expected_full_coverage'], observed=response['full_coverage'],
                         status=response['status'], agrees=response['full_coverage'] == key['expected_full_coverage']))
    assert len(judge_labels) == 1, 'All decisions must use the same recorded judge/settings label.'
    assert len(contexts) == 1, 'Each judge pass must retain its one actual context identifier.'
    passed = sum(x['agrees'] for x in rows)
    write_new(args.output, dict(run_id=mapping['run_id'], controls_sha256=mapping['controls_sha256'],
                               strict_pass=passed == 65, agree=passed, total=65, decisions=rows,
                               judge_context_ids=sorted(contexts),
                               context_unit='Fresh context per judge pass; cases within a pass share context and receive no feedback.',
                               interpretation='Bounded constructed expression-control agreement only; not natural-data accuracy. Fresh judge-pass contexts are runner-attested, not independently provable here.'))
    print(f'{passed}/65 agree; strict_pass={passed == 65}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    d = sub.add_parser('draft'); d.add_argument('--output', required=True); d.set_defaults(func=draft)
    f = sub.add_parser('freeze'); f.add_argument('--draft', required=True); f.add_argument('--reviewed-sha256', required=True); f.add_argument('--reviewer', required=True); f.add_argument('--output', required=True); f.set_defaults(func=freeze)
    b = sub.add_parser('prepare'); b.add_argument('--manifest', required=True); b.add_argument('--public-dir', required=True); b.add_argument('--private-map', required=True); b.set_defaults(func=prepare)
    s = sub.add_parser('save'); s.add_argument('--packet', required=True); s.add_argument('--response', required=True); s.add_argument('--judge-label', required=True); s.add_argument('--output-dir', required=True); s.set_defaults(func=save)
    a = sub.add_parser('summarize'); a.add_argument('--private-map', required=True); a.add_argument('--decisions-dir', required=True); a.add_argument('--output', required=True); a.set_defaults(func=summarize)
    args = p.parse_args(); args.func(args)


if __name__ == '__main__':
    main()

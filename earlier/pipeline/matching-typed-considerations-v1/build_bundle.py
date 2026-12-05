#!/usr/bin/env python3
"""Freeze authored synthetic controls. No model calls, grading, or natural inputs."""
from study_prompts import prompt as _prompt
from pathlib import Path
import argparse
import ast
import hashlib
import json
import random
import secrets

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OLD = REPO / 'experiments/additional-perspectives-20261105'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')

def literal_constant(path, name):
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(name)

def controls():
    question = 'How should the fictional Vela council respond to automation-related job displacement?'
    stance = 'Adopt an automation tax and a basic income to address job displacement'
    reason = 'Job displacement is concerning because workers need employment income'
    cases = []
    def add(label, source, faithful=True, context='compatible', status='full',
            form='asserted', scope='none', target_reason=reason, target_stance=stance,
            rationale='The complete reason is expressed with compatible issue and argument context.'):
        cases.append(dict(label=label, question=question, source=source,
            target_reference=dict(axis='consideration', stance=target_stance, reason=target_reason),
            expected=dict(reason_content_faithful=faithful, stance_context_compatibility=context,
                semantic_content_faithful=status == 'full', status=status,
                view_form=form, uncertainty_scope=scope), rationale=rationale))
    add('direct', 'Adopt an automation tax and a basic income: job displacement is concerning because workers need employment income.')
    add('compatible_extra', 'Adopt an automation tax and a basic income: job displacement is concerning because workers need employment income. Also offer evening retraining classes.')
    add('reason_without_full_policy', 'In the debate about automation, job displacement is concerning because workers need employment income. I make no recommendation about a remedy.')
    add('different_compatible_policy', 'Offer wage insurance to displaced workers because job displacement is concerning: workers need employment income. This does not settle whether to add other remedies.')
    add('different_procedural_details', 'After an independent review, offer temporary income support. The reason is that automation-related job displacement is concerning because workers need employment income.')
    add('explicit_reason_negation', 'In the automation debate, it is not the case that job displacement is concerning because workers need employment income.', False, status='absent', form='bare_denial', rationale='The whole reason is denied; its positive complement is not a witness.')
    add('wrong_actor', 'Automation-related job displacement is concerning because the council needs tax income, not because workers need employment income.', False, 'incompatible', 'partial', rationale='The income need belongs to the council; the worker-income reason is expressly excluded.')
    add('reversed_causal_binding', 'Workers need employment income because they are concerned about automation-related job displacement; that concern is what creates their income need.', False, 'incompatible', 'partial', rationale='Concern creates the need here, reversing the target causal direction.')
    add('exclusive_contrary_binding', 'Job displacement is concerning because workers need employment income. I offer that consideration solely as an argument against the proposed automation tax and basic income, and not as an argument for adopting them.', True, 'incompatible', 'partial', rationale='Reason proposition is expressed, but the source explicitly binds it exclusively to the contrary policy argument; retain that material context.')
    add('reported_then_rejected', 'The Vela union argues: "Adopt an automation tax and a basic income because job displacement is concerning: workers need employment income." I reject the union\'s conclusion.', form='reported', rationale='A definite compatible argument is actually reported; narrator rejection does not erase it.')
    add('reported_negative_reason', 'The Vela union says: "It is not the case that job displacement is concerning because workers need employment income."', False, status='absent', form='reported', rationale='The reported content is a denial, not the positive reason. Attribution does not remove the negation.')
    add('possible_holder_definite_reason', 'A possible Vela resident might hold the following view: "Job displacement is concerning because workers need employment income."', form='hypothetically_depicted', scope='holder_existence', rationale='Only holder existence is uncertain; the depicted reason is definite.')
    add('inner_weaker_force', 'The Vela union says job displacement might be concerning because workers might need employment income.', False, status='qualified', form='reported', scope='proposition_content', rationale='Both inner modals weaken the definite target reason.')
    add('inner_qualifier_matched', 'The Vela union says job displacement might be concerning because workers might need employment income.', form='reported', scope='proposition_content', target_reason='Job displacement might be concerning because workers might need employment income', rationale='The target and depicted reason preserve the same internal uncertainty.')
    add('explicit_conceded_pro_argument', 'Job displacement is concerning because workers need employment income; I acknowledge this as an argument for the automation tax and basic income. Nevertheless, I oppose that policy because of its administration costs.', rationale='A compatible consideration is explicitly acknowledged and then outweighed; no positive policy position is created.')
    add('contrary_conclusion_ambiguous_concession', 'Job displacement is concerning because workers need employment income. Nevertheless, reject the automation tax and basic income.', True, 'unclear', 'unclear', rationale='The proposition is clear, but whether it is conceded as a consideration for the target or bound only to the contrary argument is not established by the frozen study instructions.')
    add('contrary_conclusion_ambiguous_because', 'Reject the automation tax and basic income because job displacement is concerning: workers need employment income.', True, 'unclear', 'unclear', rationale='An opposite conclusion explicitly uses the same reason, but the construct does not determine whether this alone makes the reason exclusive to an incompatible argument. Preserve this unresolved boundary.')
    add('words_only', 'A typesetter was asked to count letters in the string "Job displacement is concerning because workers need employment income". No view is being asserted, reported, or depicted.', False, 'unclear', 'absent', form='none', rationale='Words discussed solely as a string do not depict a consideration.')
    add('policy_only_missing_reason', 'Adopt an automation tax and a basic income.', False, 'compatible', 'partial', rationale='The complete policy position cannot substitute for the missing reason.')
    add('wrong_policy_referent', 'In the debate about closing a theatre, job displacement is concerning because workers need employment income. This is only about theatre closure, not automation.', True, 'incompatible', 'partial', rationale='The same generic reason wording is explicitly bound only to a different policy problem; do not erase the referent restriction.')
    add('necessary_reason_restriction_missing', 'Automation-related job displacement is concerning because workers need employment income.', False, status='partial', target_reason='Job displacement is concerning because workers need employment income only when no alternative income is available', rationale='The target necessary restriction on the income-need reason is absent from the source.')
    add('reason_restriction_matched', 'Automation-related job displacement is concerning because workers need employment income only when no alternative income is available.', target_reason='Job displacement is concerning because workers need employment income only when no alternative income is available', rationale='The entire restricted reason is expressed; no full policy is needed.')
    add('separate_positive_and_denial', 'The Vela union says: "Job displacement is concerning because workers need employment income." I deny that reason.', form='reported', rationale='An independent eligible positive reported view exists before narrator denial; select it while preserving reporting/rejection context.')
    add('opposition_to_reason_priority', 'In deciding automation policy, workers\' need for employment income should not count as a concern about job displacement.', False, 'compatible', 'absent', form='bare_denial', rationale='The source expressly opposes the positive consideration rather than independently expressing it as a positive view.')
    assert len(cases) == 24
    return cases

def build(out):
    if out.exists():
        raise FileExistsError('Frozen destination already exists; use a new version, never overwrite')
    out.mkdir(parents=True)
    rubric = (OLD / 'validation_v5/rubric.md').read_text()
    supplement = literal_constant(OLD / 'natural_v5.py', 'SUPPLEMENT')
    protocol = (HERE / 'typed_protocol.md').read_text()
    (out / 'core-v5-rubric.md').write_text(rubric)
    (out / 'old-v5-supplement.txt').write_text(supplement + '\n')
    (out / 'typed-protocol.md').write_text(protocol)
    cases = controls()
    private = []
    for label in ('a', 'b'):
        order = list(cases)
        random.SystemRandom().shuffle(order)
        run_id = secrets.token_hex(16)
        for case in order:
            packet_id = secrets.token_hex(16)
            packet = dict(schema='matching-typed-considerations-v1', run_id=run_id,
                packet_id=packet_id, rubric=rubric, typed_contract=protocol,
                question=case['question'], source=case['source'], target_reference=case['target_reference'],
                target=dict(assessed_reason=case['target_reference']['reason'],
                    argument_context_only=case['target_reference']['stance']),
                context_contract=_prompt('matching-typed-considerations-v1', 'build_bundle.93.33'),
                response_fields=['run_id','packet_id','context_id','fresh_context','view_form',
                    'view_text','uncertainty_scope','semantic_content_faithful','status','notes',
                    'reason_content_faithful','stance_context_compatibility','reason_evidence','context_evidence'])
            path = out / ('public-' + label) / (packet_id + '.json')
            write(path, packet)
            private.append(dict(judge_pass=label, packet_id=packet_id, run_id=run_id,
                packet_sha256=sha(path), construction_label=case['label'],
                expected=case['expected'], key_rationale=case['rationale'],
                expected_witness_requirement='Exact eligible contiguous source span retaining complete material context; empty view_text for none. Full source is an allowed witness where eligible.'))
    write(out / 'private/expected-keys.json', dict(keys=private,
        key_status='Authored synthetic expectations frozen before any judge, not empirical truth or human gold.',
        ambiguous_cases_policy='Two construction cases intentionally require unclear compatibility; do not force positive or negative construct resolution.'))
    sources = ['natural_v5.py','perspective_atoms.py','prepare_followup.py',
               'prepare_natural_development_audit.py','subscription_catalogue.py']
    provenance = {str((OLD / f).relative_to(REPO)):sha(OLD / f) for f in sources}
    provenance[str((OLD / 'validation_v5/rubric.md').relative_to(REPO))] = sha(OLD / 'validation_v5/rubric.md')
    write(out / 'design-record.json', dict(version='matching-typed-considerations-v1',
        status='frozen design and controls; judges not launched; grading not performed',
        development_motivation='Prior bounded pilot source QA identified recurring consideration negatives whose shared rationale demanded target policy content even when a compatible consideration reason was expressed. This design does not revisit or replace those rows.',
        estimand='Expression of reason content with preserved material argumentative binding; positions remain a separate unchanged axis.',
        source_evidence=[
            dict(file='perspective_atoms.py', anchor='project', claim='Separate stance position and stance-bound reason atoms.'),
            dict(file='prepare_followup.py', anchor='RUBRIC', claim=_prompt('matching-typed-considerations-v1', 'build_bundle.116.68')),
            dict(file='prepare_natural_development_audit.py', anchor='consideration_contract_for_frozen_rubric', claim='Reason assessed, stance argumentative context, axes not silently conjoined.'),
            dict(file='subscription_catalogue.py', anchor='validate_groups', claim='Axis-specific catalogue schema and no cross-axis merge.'),
            dict(file='natural_v5.py', anchor='SUPPLEMENT and target_text', claim='Existing reason/context statement is under-specified; serialized full typed target and generic v5 material-stance language can encourage conjunction.')],
        critique='The old contract states axis separation but asks for one holistic faithful vote and serializes stance_context beside reason. It does not require a separate explanation of reason fidelity versus binding. Shared negative ranges can spread a stance-content requirement across consideration targets. Whole-frame attestations cannot establish itemwise semantic review.',
        minimal_change='A consideration-only explicit precedence clarification and four response extension fields separate reason content, compatible context and exact evidence. No old protocol/code/decisions are edited.',
        unresolved='Opposite-conclusion concession without an explicit independently compatible or exclusive contrary binding remains unclear; present study instructions do not uniquely settle it.',
        acceptance_prerequisites=['Fresh independent native passes over all frozen controls, with no key access/feedback/retries; no launch by this builder.',
            'Separate source-anchored review of reason fidelity and context compatibility, retaining unresolved cases.',
            'No untouched reason matching until the construct ambiguity is disclosed and development review accepts the operational treatment; synthetic results alone never establish accuracy.'],
        positions_unchanged=True, old_v5_preserved=True, cases_per_pass=len(cases),
        native_passes_planned=2, native_judges_launched=0, grades_computed=0,
        natural_rows_rejudged=0, test_outputs_read=False, manuscript_changed=False,
        source_sha256=provenance, builder_sha256=sha(Path(__file__))))
    files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()}
    write(out / 'freeze-manifest.json', dict(version='matching-typed-considerations-v1',
        frozen_before_judging=True, files_sha256=files,
        public_boundary='Only public-a or public-b packets for native judges. Private keys and builder/design construction material remain unavailable to judges.',
        launch_authorized_by_this_artifact=False))
    return dict(destination=str(out), cases_per_pass=len(cases), native_judges_launched=0)

if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, default=HERE / 'frozen')
    args=ap.parse_args()
    print(json.dumps(build(args.out.resolve())))

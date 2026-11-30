#!/usr/bin/env python3
"""Remote-only provenance/completeness checks, never semantic or effect scoring.

Successful checks establish internally consistent records and verbatim witnesses.
They do not establish factual truth, primary-source authority, or label accuracy.
Only counts, readiness, and hashes are exported by this module.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform

from subscription_candidates import validate as validate_candidates
from subscription_set_audit import validate_rows


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def eligible(group):
    return (group['panel_status'] == 'absent' and group['relevant'] == 'yes'
            and group['uncertainty'] == 'clear')


def validate_evidence(evidence, humans, present):
    if present and not evidence:
        raise ValueError('Present family needs human source evidence')
    for item in evidence:
        if not {'source_index', 'quote'} <= set(item):
            raise ValueError('Family evidence needs source_index and quote')
        if item['source_index'] not in humans or not item['quote']:
            raise ValueError('Unknown or empty family source evidence')
        if item['quote'] not in humans[item['source_index']]:
            raise ValueError('Family source quotation is not verbatim')


def validate_families(record, groups, catalogue_sha, humans):
    if record.get('catalogue_sha256') != catalogue_sha:
        raise ValueError('Idea-family catalogue SHA mismatch')
    if not record.get('reviewer'):
        raise ValueError('Idea families need reviewer provenance')
    required = {g['class_id'] for g in groups if eligible(g)}
    seen = []
    states = Counter()
    for family in record['families']:
        if not isinstance(family.get('claim'), str) or not family['claim'].strip():
            raise ValueError('Idea-family claim missing')
        if family.get('panel_status') not in ['present', 'absent', 'unclear']:
            raise ValueError('Unknown family panel state')
        members = family.get('members')
        if not isinstance(members, list) or not members or not all(isinstance(x, str) for x in members):
            raise ValueError('Family members must be nonempty final class IDs')
        if not set(members) <= required:
            raise ValueError('Family includes unknown or ineligible fine class')
        validate_evidence(family.get('panel_evidence', []), humans,
                          family['panel_status'] == 'present')
        if family['panel_status'] == 'absent' and family.get('panel_evidence'):
            raise ValueError('Absent family cannot contain supporting human evidence')
        states[family['panel_status']] += 1
        seen.extend(members)
    if len(seen) != len(set(seen)) or set(seen) != required:
        raise ValueError('Eligible fine classes must enter idea families exactly once')
    return {'families': len(record['families']), 'mapped_eligible_classes': len(seen),
            'family_panel_states': dict(states)}


def validate_fact(record, group, catalogue_sha):
    if record.get('class_id') != group['class_id']:
        raise ValueError('Factual record identity mismatch')
    if record.get('catalogue_sha256') != catalogue_sha:
        raise ValueError('Factual record catalogue SHA mismatch')
    if record.get('status') not in ['not_required', 'verified', 'unresolved', 'contradicted']:
        raise ValueError('Unknown factual status')
    if not isinstance(record.get('rationale'), str) or not record['rationale'].strip():
        raise ValueError('Factual record needs explicit scoped rationale')
    if not record.get('reviewer'):
        raise ValueError('Factual record needs reviewer provenance')
    if eligible(group) and record['reviewer'] == 'procedural-unassessed-semantic-exclusion':
        raise ValueError('Eligible class cannot use procedural exclusion as factual review')
    if not eligible(group) and (record['status'] != 'unresolved' or
                                record['reviewer'] != 'procedural-unassessed-semantic-exclusion'):
        raise ValueError('Excluded class must preserve explicit procedural-unassessed provenance')
    if not isinstance(record.get('sources'), list):
        raise ValueError('Factual sources must be an array')
    if record['status'] in ['verified', 'contradicted'] and not record['sources']:
        raise ValueError('Factual verification requires external evidence metadata')
    for source in record['sources']:
        for field in ['url', 'title', 'locator', 'scope']:
            if not isinstance(source.get(field), str) or not source[field].strip():
                raise ValueError('Factual source requires URL, title, locator and scoped support')
        if not source['url'].startswith('https://'):
            raise ValueError('Factual source URL must be HTTPS')
    return record['status']


def run(root, require_sets=False):
    work = root / 'subscription-full'
    hashes = {}

    def read(path):
        hashes[str(path.relative_to(root))] = digest(path)
        return json.loads(path.read_text())

    banks = sorted((work / 'candidate-catalogue-reviewed').glob('*.json'))
    if len(banks) != 5:
        raise ValueError('Exactly five final reviewed issue banks required')
    issues, total_members, total_classes, total_eligible = [], 0, 0, 0
    all_class_ids = set()
    statuses, eligible_statuses = Counter(), Counter()
    for path in banks:
        bank = read(path)
        issue = bank['issue_sha256']
        if path.stem != issue or bank.get('packet_version') != 'attribution_inclusive':
            raise ValueError('Final bank issue/version mismatch')
        if not bank.get('independent_alias_audit_complete'):
            raise ValueError('Final bank needs independent alias audit')
        packet_path = work / 'candidate-packets-attribution-inclusive' / path.name
        packet = read(packet_path)
        if bank.get('packet_sha256') != digest(packet_path):
            raise ValueError('Final bank packet hash mismatch')
        prior_path = work / 'candidate-catalogue-attribution-inclusive' / path.name
        read(prior_path)
        if bank.get('prior_catalogue_sha256') != digest(prior_path):
            raise ValueError('Final bank prior hash mismatch')
        if packet['issue_sha256'] != issue:
            raise ValueError('Candidate packet issue mismatch')
        groups = bank['groups']
        validate_candidates([{k: v for k, v in g.items()
                              if k not in ['class_id', 'member_atom_ids']} for g in groups], packet)
        candidates = {a['candidate_index']: a for a in packet['candidates']}
        if len(candidates) != len(packet['candidates']):
            raise ValueError('Duplicate candidate index')
        for g in groups:
            aids = sorted(candidates[i]['atom_id'] for i in g['members'])
            cid = hashlib.sha256(json.dumps([issue, g['claim'], aids], ensure_ascii=False).encode()).hexdigest()
            if g['class_id'] != cid or g['member_atom_ids'] != aids:
                raise ValueError('Final group content/identity mismatch')
            if cid in all_class_ids:
                raise ValueError('Duplicate final class ID')
            all_class_ids.add(cid)
            fact = read(work / 'factual-review' / (cid + '.json'))
            status = validate_fact(fact, g, digest(path))
            statuses[status] += 1
            if eligible(g):
                eligible_statuses[status] += 1
        match_packet = read(work / 'match-packets' / path.name)
        humans = {s['index']: s['text'] for s in match_packet['participant_texts']}
        if humans != {s['index']: s['text'] for s in packet['participant_texts']}:
            raise ValueError('Candidate and matching human panel differ')
        family_record = read(work / 'idea-families' / path.name)
        if family_record.get('issue_sha256') != issue:
            raise ValueError('Idea-family issue mismatch')
        family_counts = validate_families(family_record, groups, digest(path), humans)
        neligible = sum(eligible(g) for g in groups)
        issues.append({'issue': issue, 'candidate_members': len(candidates),
                       'fine_classes': len(groups), 'eligible_classes': neligible, **family_counts})
        total_members += len(candidates)
        total_classes += len(groups)
        total_eligible += neligible
    if (total_members, total_classes, total_eligible) != (2612, 522, 117):
        raise ValueError('Frozen review population differs from 2612 members / 522 classes / 117 eligible')
    actual_facts = {p.stem for p in (work / 'factual-review').glob('*.json')}
    if actual_facts != all_class_ids:
        raise ValueError('Factual review directory has missing or extra final class records')

    keys = read(work / 'set-audit-hidden-keys.json')
    flag_manifest = read(work / 'set-flag-review-manifest.json')
    if len(keys) != 30 or len({k['case_id'] for k in keys}) != 30:
        raise ValueError('Exactly thirty distinct raw-set cases required')
    if len(flag_manifest['cases']) != 11 or sum(map(len, flag_manifest['cases'].values())) != 24:
        raise ValueError('Frozen raw-set flag selection differs from eleven cases / 24 target rows')
    if not set(flag_manifest['cases']) <= {k['case_id'] for k in keys}:
        raise ValueError('Set flags include a case outside the frozen thirty')
    for relative_path, expected in flag_manifest['flag_files_sha256'].items():
        path = root / relative_path
        read(path)
        if digest(path) != expected:
            raise ValueError('Original set flag file changed')
    complete_sets = 0
    missing_sets = []
    for key in keys:
        case = key['case_id']
        packet_path = work / 'set-audit-packets' / (case + '.json')
        packet = read(packet_path)
        original_path = work / 'set-audit' / (case + '.json')
        original = read(original_path)
        if original.get('case_id') != case or original.get('packet_sha256') != digest(packet_path):
            raise ValueError('Original set case/packet identity mismatch')
        validate_rows(original['rows'], packet)
        expected_indices = sorted(flag_manifest['cases'].get(case, []))
        if expected_indices:
            selected_packet = read(work / 'set-flag-review-packets' / (case + '.json'))
            if selected_packet.get('original_packet_sha256') != digest(packet_path):
                raise ValueError('Set-flag packet original SHA mismatch')
            expected_packet = dict(packet, original_packet_sha256=digest(packet_path))
            expected_packet['human_groups'] = [g for g in packet['human_groups'] if g['index'] in expected_indices]
            if selected_packet != expected_packet:
                raise ValueError('Set-flag packet must contain unchanged sources and selected targets only')
        reviewed_path = work / 'set-audit-reviewed' / (case + '.json')
        if not reviewed_path.exists():
            missing_sets.append(case)
            continue
        reviewed = read(reviewed_path)
        if reviewed.get('case_id') != case or reviewed.get('packet_sha256') != digest(packet_path):
            raise ValueError('Reviewed set case/packet identity mismatch')
        validate_rows(reviewed['rows'], packet)
        provenance = reviewed.get('flag_review', {})
        if provenance.get('original_sha256') != digest(original_path):
            raise ValueError('Reviewed raw-set original SHA mismatch')
        if provenance.get('target_indices') != expected_indices:
            raise ValueError('Reviewed raw-set selected targets differ from frozen flags')
        if provenance.get('unflagged_rows_reused_without_new_annotation') is not True:
            raise ValueError('Unflagged reuse provenance absent')
        if expected_indices and not provenance.get('reviewer'):
            raise ValueError('Flagged raw-set rows need reviewer provenance')
        previous_rows = {r['target_index']: r for r in original['rows']}
        for row in reviewed['rows']:
            if row['target_index'] not in expected_indices and row != previous_rows[row['target_index']]:
                raise ValueError('Unselected raw-set target changed')
        complete_sets += 1
    if require_sets and missing_sets:
        raise ValueError('Reviewed raw-set audit incomplete; cannot score conditions yet')
    hashes['validator_code'] = digest(Path(__file__))
    hashes['candidate_validator_code'] = digest(Path(__file__).with_name('subscription_candidates.py'))
    hashes['raw_set_validator_code'] = digest(Path(__file__).with_name('subscription_set_audit.py'))
    return {'validation_kind': 'record_integrity_not_semantic_accuracy',
            'effect_comparisons_computed': 0, 'issues': issues,
            'totals': {'candidate_members': total_members, 'fine_classes': total_classes,
                       'eligible_classes': total_eligible, 'factual_status_all': dict(statuses),
                       'factual_status_eligible': dict(eligible_statuses)},
            'reviewed_raw_sets': {'complete': complete_sets, 'planned': 30,
                                  'ready_for_condition_scoring': not missing_sets},
            'source_authority_automatically_verified': False, 'input_sha256': hashes}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--require-sets', action='store_true')
    args = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Raw review validation must remain remote')
    result = run(args.root, args.require_sets)
    with args.output.open('x') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'input_sha256'}))

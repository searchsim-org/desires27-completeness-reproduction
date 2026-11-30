#!/usr/bin/env python3
"""Count independently reviewed, source-supported additional claim classes.

No semantic grouping or factual truth is decided here. Native reviewed banks and
explicit factual-review records are mandatory. Unresolved is never zero novelty.
"""
from study_prompts import prompt as _prompt
import argparse
import json
import platform
from collections import defaultdict
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def class_sets(atoms, matches, groups, facts, source_ids, axis):
    selected = {a['atom_id']: a for a in atoms if a['source_id'] in set(source_ids)
                and (axis == 'all_distinct_claims' or a['axis'] == axis)}
    sets = {'a': set(), 'b': set(), 'same_atom_consensus': set(), 'unresolved_candidate': set()}
    for group in groups:
        cid = group['class_id']
        status = facts[cid]['status']
        if status not in ['not_required', 'verified', 'unresolved', 'contradicted']:
            raise ValueError('Invalid final factual status')
        valid = (group['panel_status'] == 'absent' and group['relevant'] == 'yes'
                 and group['uncertainty'] == 'clear' and status in ['not_required', 'verified'])
        witnesses = set(group['member_atom_ids']) & set(selected)
        for aid in witnesses:
            rows = {j: matches[j, aid] for j in ['a', 'b']}
            qualifies = {j: (valid and row['panel_status'] == 'absent'
                             and row['relevant'] == 'yes' and row['grounded'] == 'yes')
                         for j, row in rows.items()}
            for j in ['a', 'b']:
                if qualifies[j]:
                    sets[j].add(cid)
            if all(qualifies.values()):
                sets['same_atom_consensus'].add(cid)
            elif (group['panel_status'] != 'present' and group['relevant'] != 'no'
                  and status != 'contradicted'
                  and any(row['grounded'] != 'no' and row['relevant'] != 'no' for row in rows.values())):
                sets['unresolved_candidate'].add(cid)
    sets['unresolved_candidate'] -= sets['same_atom_consensus']
    return {k: sorted(v) for k, v in sets.items()}


def reviewed_class_sets(atoms, corrected, groups, facts, families, source_ids, axis):
    """Mechanical projection of scoped reviews, with no new semantic decisions.

    Fine claims, new underlying ideas and refinements are separate outcomes.
    The parent gate requires a scoped independent support decision for EVERY
    extracted component. A missing review means unassessed, never false. It is
    deliberately stricter than own-claim support and does not certify that the
    complete argument is sound or that its policy conclusion is correct.
    """
    byatom = {a['atom_id']: a for a in atoms}
    groupof = {aid: g for g in groups for aid in g['member_atom_ids']}
    parents = defaultdict(list)
    for a in atoms:
        if not a['source_id'].startswith('synthetic-control-'):
            parents[a['parent_unit_id']].append(a)
    familyof = {cid: f for f in families for cid in f['members']}
    source_ids = set(source_ids)
    result = {k: set() for k in [
        'reviewed_own_claim', 'reviewed_speaker_own_claim',
        'all_parent_components_supported', 'new_underlying_family',
        'known_family_refinement', 'new_family_parent_components_supported',
        'unresolved_candidate']}

    def qualified(aid, require_absence=True):
        rows = corrected[aid]
        if not rows:
            raise ValueError('Missing corrected judgment')
        return all(r['grounded'] == 'yes' and r['relevant'] == 'yes'
                   and (not require_absence or r['panel_status'] == 'absent')
                   for r in rows)

    def parent_supported(parent):
        has_flagged_premise = any(a.get('factual_premises') for a in parents[parent])
        verified_component = False
        for a in parents[parent]:
            g = groupof.get(a['atom_id'])
            if (g is None or facts[g['class_id']]['status'] not in ['verified', 'not_required']
                    or not qualified(a['atom_id'], require_absence=False)):
                return False
            verified_component |= facts[g['class_id']]['status'] == 'verified'
        # A normative proposal alone cannot clear an explicitly flagged premise.
        # This proxy still does not certify exhaustive premise-level verification.
        return not has_flagged_premise or verified_component

    for g in groups:
        cid = g['class_id']
        valid = (g['panel_status'] == 'absent' and g['relevant'] == 'yes'
                 and g['uncertainty'] == 'clear'
                 and facts[cid]['status'] in ['verified', 'not_required'])
        selected = [aid for aid in g['member_atom_ids']
                    if byatom[aid]['source_id'] in source_ids
                    and (axis == 'all_distinct_claims' or byatom[aid]['axis'] == axis)]
        for aid in selected:
            rows = corrected[aid]
            if valid and qualified(aid):
                result['reviewed_own_claim'].add(cid)
                if byatom[aid]['attribution'] == 'speaker':
                    result['reviewed_speaker_own_claim'].add(cid)
                supported_parent = parent_supported(byatom[aid]['parent_unit_id'])
                if supported_parent:
                    result['all_parent_components_supported'].add(cid)
                f = familyof[cid]
                # Hashing a sorted member list is identity bookkeeping only.
                fid = f.get('family_id') or __import__('hashlib').sha256(
                    json.dumps(sorted(f['members'])).encode()).hexdigest()
                if f['panel_status'] == 'absent':
                    result['new_underlying_family'].add(fid)
                    if supported_parent:
                        result['new_family_parent_components_supported'].add(fid)
                elif f['panel_status'] == 'present':
                    result['known_family_refinement'].add(fid)
            elif (g['panel_status'] != 'present' and g['relevant'] != 'no'
                  and facts[cid]['status'] != 'contradicted'
                  and any(r['grounded'] != 'no' and r['relevant'] != 'no' for r in rows)):
                result['unresolved_candidate'].add(cid)
    result['unresolved_candidate'] -= result['reviewed_own_claim']
    return {k: sorted(v) for k, v in result.items()}


def run(root, output, reviewed=False, prefetched_matches=None):
    work = root / 'subscription-full'
    selected = None
    originals = prefetched_matches
    if reviewed:
        from reviewed_expression import load_reviewed_data
        packets, originals, selected, _ = load_reviewed_data(root)
    else:
        packets = [load(p) for p in sorted((work / 'match-packets').glob('*.json')) if p.stem != 'summary']
    issue_data = {}
    for packet in packets:
        issue = packet['issue_sha256']
        catalogue = load(work / 'candidate-catalogue-reviewed' / (issue + '.json'))
        if not catalogue.get('independent_alias_audit_complete'):
            raise ValueError('Independent grouping/alias audit required before additional counts')
        if catalogue.get('packet_version') != 'attribution_inclusive':
            raise ValueError('Attribution-inclusive candidate review required after control failure')
        groups = catalogue['groups']
        facts = {}
        for g in groups:
            review = load(work / 'factual-review' / (g['class_id'] + '.json'))
            if review['class_id'] != g['class_id']:
                raise ValueError('Factual review identity mismatch')
            if review['status'] == 'verified' and not review.get('sources'):
                raise ValueError('Model certainty cannot substitute for external factual evidence')
            if not review.get('rationale'):
                raise ValueError('Factual/normative review needs an explicit scope rationale')
            facts[g['class_id']] = review
        candidate_packet = load(work / 'candidate-packets-attribution-inclusive' / (issue + '.json'))
        expected = {a['atom_id'] for a in candidate_packet['candidates']}
        assigned = [aid for g in groups for aid in g['member_atom_ids']]
        if len(assigned) != len(set(assigned)) or set(assigned) != expected:
            raise ValueError('Every candidate must be retained exactly once after alias review')
        matches = {}
        for a in packet['query_atoms']:
            for j in ['a', 'b']:
                row = (originals[j, a['atom_id']] if originals is not None else
                       load(work / 'matches' / j / (a['atom_id'] + '.json')))
                if not row['complete'] or row['semantic_rule'] != 'role-aware-v2':
                    raise ValueError('Incomplete atomic passes')
                matches[j, a['atom_id']] = row
        families = []
        if reviewed:
            family_record = load(work / 'idea-families' / (issue + '.json'))
            from scoped_measurement import digest
            if family_record['catalogue_sha256'] != digest(work / 'candidate-catalogue-reviewed' / (issue + '.json')):
                raise ValueError('Family review refers to outdated classes')
            families = family_record['families']
            eligible = {g['class_id'] for g in groups if g['panel_status'] == 'absent'
                        and g['relevant'] == 'yes' and g['uncertainty'] == 'clear'}
            mapped = [cid for f in families for cid in f['members']]
            if len(mapped) != len(set(mapped)) or set(mapped) != eligible:
                raise ValueError('Every eligible class must have exactly one reviewed family')
        issue_data[issue] = packet, groups, facts, matches, families
    scopes = [json.loads(s) for s in (root / 'prepared/scopes.jsonl').read_text().splitlines()]
    records = []
    for scope in scopes:
        packet, groups, facts, matches, families = issue_data[scope['issue']]
        for axis in ['position', 'consideration', 'all_distinct_claims']:
            if reviewed:
                sets = reviewed_class_sets(packet['query_atoms'], selected, groups, facts, families,
                                           scope['source_ids'], axis)
            else:
                sets = class_sets(packet['query_atoms'], matches, groups, facts, scope['source_ids'], axis)
            unresolved = sets.pop('unresolved_candidate')
            records.append({**{k: v for k, v in scope.items() if k != 'source_ids'},
                            'frame': 'additional_to_observed_panel', 'axis': axis,
                            'sensitivity': ('corrected_expression_reviewed_classes' if reviewed
                                            else 'original_instrument_reviewed_classes'),
                            'denominator': [], 'channel_sets': sets,
                            'unresolved_candidate_class_ids': unresolved})
    output.mkdir(exist_ok=False)
    with (output / 'scope-coverage.jsonl').open('w') as f:
        for row in records:
            f.write(json.dumps(row) + '\n')
    (output / 'interpretation.txt').write_text(
        _prompt('additional-perspectives-20261105', 'additional_outcomes.203.8'))
    return {'records': len(records), 'new_semantic_or_factual_decisions': 0}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--reviewed', action='store_true')
    args = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Keep raw processing remote')
    print(json.dumps(run(args.root, args.output, args.reviewed)))

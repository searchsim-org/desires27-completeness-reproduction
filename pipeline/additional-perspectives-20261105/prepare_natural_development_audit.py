#!/usr/bin/env python3
"""Prepare a blinded fixed development diagnostic, without making judgments.

Raw text processing is remote-only. Public packets omit selection strata, old
votes, original IDs, model family, seed, condition, and target uncertainty labels.
The frozen matching rubric is deliberately not attached by this preparer.
"""
from study_prompts import prompt as _prompt
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import sys

SELECTION_PREFIX = 'natural-v5-audit-20261105|'
DEVELOPMENT_ISSUES = {
    '372096cc45e6dbbf6c7905e6cd9bab05487e749d1973b36c1344218ba069bca6',
    'bc67c7a8ff72ff06140895adf9acb56a77f17f1433d21ffb00490ef02aafb725',
    'de192c1615691524489c421795fcb82260884ca7a16d7417ac0c48a2ee7462be',
    'ed0e6977f893365a26020c611084a21caad854d4c4bd9144f6b4ac75f8a98b31',
    'ffd836ad063ce3fc49090a8e425672f5dead938a5f27732987847ee464acd2ea',
}
STRATA = ('direct_present_atomic_hit', 'direct_present_atomic_miss',
          'direct_partial_or_qualified')
PUBLIC_TARGET_FIELDS = ('axis', 'stance', 'reason')


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def digest(path):
    return sha_bytes(path.read_bytes())


def read(path):
    return json.loads(path.read_text())


def identity(pair):
    return pair['issue'], pair['target_index'], pair['source_id']


def rank(pair):
    return sha_bytes((SELECTION_PREFIX + pair['source_id'] + '|' + str(pair['target_index'])).encode())


def deduplicate_pairs(pairs):
    result = {}
    for pair in pairs:
        key = identity(pair)
        if key in result and result[key] != pair:
            raise ValueError('Conflicting metadata for an identical source-target pair')
        result[key] = pair
    return sorted(result.values(), key=lambda x: (rank(x), identity(x)))


def select_cell(native, witnessed, not_expressed):
    """Reserve native strata first; fill empty slots without stealing witnesses."""
    chosen, used = {}, set()
    for stratum in STRATA:
        candidates = deduplicate_pairs(native[stratum])
        available = [p for p in candidates if identity(p) not in used]
        if available:
            pair = available[0]
            chosen[stratum] = {'requested_stratum': stratum, 'selection_origin': 'native',
                               'native_candidate_count': len(candidates), 'pair': pair}
            used.add(identity(pair))
    for stratum in STRATA:
        if stratum in chosen:
            continue
        selected = None
        for label, pool in [('fallback_other_witnessed', witnessed),
                            ('fallback_not_expressed_source', not_expressed)]:
            available = [p for p in deduplicate_pairs(pool) if identity(p) not in used]
            if available:
                selected = {'requested_stratum': stratum, 'selection_origin': label,
                            'native_candidate_count': len(deduplicate_pairs(native[stratum])),
                            'pair': available[0]}
                break
        if selected is None:
            raise ValueError('Cannot fill three fixed slots without a repeated pair')
        chosen[stratum] = selected
        used.add(identity(selected['pair']))
    return [chosen[s] for s in STRATA]


def public_item(pair, question, target, source):
    opaque = sha_bytes(json.dumps(['natural-v5-item', *identity(pair)],
                                  ensure_ascii=False, separators=(',', ':')).encode())[:24]
    return {'item_id': opaque, 'question': question,
            'target': {k: target[k] for k in PUBLIC_TARGET_FIELDS}, 'source': source}


def prepare(root, output, batch_size=10):
    if platform.system() == 'Darwin':
        raise ValueError('Raw source processing must remain remote')
    if output.exists():
        raise ValueError('Output must be a new immutable directory')
    # Load the existing validated-record projector. This selects old judgments,
    # not new semantic labels or new condition comparisons.
    sys.path.insert(0, str(root))
    from reviewed_expression import load_reviewed_data, selected_hits
    from subscription_set_audit import validate_rows
    work = root / 'subscription-full'
    packets, _, selected, provenance = load_reviewed_data(root)
    packet_of = {p['issue_sha256']: p for p in packets}
    if set(packet_of) != DEVELOPMENT_ISSUES:
        raise ValueError('Only the original five development issues may be read')
    keys_path = work / 'set-audit-hidden-keys.json'
    all_keys = read(keys_path)
    keys = [k for k in all_keys if k['seed'] == 27]
    expected = {(f, issue) for f in ['mistral', 'qwen'] for issue in DEVELOPMENT_ISSUES}
    if {(k['family'], k['issue']) for k in keys} != expected or len(keys) != 10:
        raise ValueError('Need both generating families on exactly five seed-27 issues')
    input_paths = {keys_path, work / 'flag-review-manifest.json',
                   work / 'matching-control-keys.json'}
    input_paths.update(work / 'match-packets' / (issue + '.json') for issue in DEVELOPMENT_ISSUES)
    for directory in ['a', 'b', 'attribution', 'flag_review']:
        input_paths.update((work / 'matches' / directory).glob('*.json'))
    hits_by_source = defaultdict(set)
    source_atom_ids = defaultdict(list)
    for packet in packets:
        targets = {g['index'] for g in packet['human_groups']}
        for atom in packet['query_atoms']:
            if atom['source_id'].startswith('synthetic-control-'):
                continue
            key = packet['issue_sha256'], atom['source_id']
            hits, _ = selected_hits(selected[atom['atom_id']], targets)
            hits_by_source[key].update(hits)
            source_atom_ids[key].append(atom['atom_id'])

    slots, items, item_origins, cell_summaries = [], {}, defaultdict(list), []
    for key in sorted(keys, key=lambda k: (k['issue'], k['family'])):
        case = key['case_id']
        original_path = work / 'set-audit-packets' / (case + '.json')
        audit_path = work / 'set-audit-reviewed' / (case + '.json')
        input_paths.update([original_path, audit_path])
        packet, audit = read(original_path), read(audit_path)
        validate_rows(audit['rows'], packet)
        if audit['packet_sha256'] != digest(original_path):
            raise ValueError('Direct audit packet changed')
        issue = key['issue']
        if packet['issue_sha256'] != issue or packet['question'] != packet_of[issue]['question']:
            raise ValueError('Case/matching question mismatch')
        groups = {g['index']: g for g in packet['human_groups']}
        full_groups = {g['index']: g for g in packet_of[issue]['human_groups']}
        for idx, group in groups.items():
            if any(group[k] != full_groups[idx][k] for k in PUBLIC_TARGET_FIELDS):
                raise ValueError('Direct-set and atomic target semantics differ')
        source_text = {s['index']: s['text'] for s in packet['sources']}
        rows = {r['target_index']: r for r in audit['rows']}
        for collection_index, condition in sorted(key['collection_condition_keys'].items()):
            if condition not in ['private_continuation', 'deliberation']:
                raise ValueError('Unexpected endpoint condition')
            collection = 'endpoint_' + str(collection_index)
            members = set(packet['collections'][collection])
            for axis in ['position', 'consideration']:
                native = {s: [] for s in STRATA}
                witnessed, not_expressed = [], []
                for target, group in sorted(groups.items()):
                    if group['axis'] != axis:
                        continue
                    value = rows[target]['collections'][collection]
                    state = value['state']
                    witness_indices = sorted({e['source_index'] for e in value['evidence']})
                    if not set(witness_indices) <= members:
                        raise ValueError('Direct witness outside endpoint collection')
                    for source_index in witness_indices:
                        source_id = key['source_keys'][str(source_index)]
                        pair = {'issue': issue, 'target_index': target, 'source_id': source_id,
                                'source_index': source_index, 'direct_state': state,
                                'atomic_same_source_full_hit': target in hits_by_source[issue, source_id]}
                        witnessed.append(pair)
                        if state == 'present':
                            stratum = STRATA[0] if pair['atomic_same_source_full_hit'] else STRATA[1]
                            native[stratum].append(pair)
                        elif state in ['partial', 'qualified_variant']:
                            native[STRATA[2]].append(pair)
                    if state == 'not_expressed':
                        for source_index in sorted(members):
                            source_id = key['source_keys'][str(source_index)]
                            not_expressed.append({'issue': issue, 'target_index': target,
                                'source_id': source_id, 'source_index': source_index,
                                'direct_state': state,
                                'atomic_same_source_full_hit': target in hits_by_source[issue, source_id]})
                chosen = select_cell(native, witnessed, not_expressed)
                cell = {'case_id': case, 'issue': issue, 'family': key['family'], 'seed': 27,
                        'condition': condition, 'collection': collection, 'axis': axis}
                cell_summaries.append({**cell, 'native_pool_sizes': {s:len(native[s]) for s in STRATA},
                                       'selection_origins': [c['selection_origin'] for c in chosen]})
                for slot_number, choice in enumerate(chosen, 1):
                    pair = choice['pair']
                    target = groups[pair['target_index']]
                    item = public_item(pair, packet['question'], target, source_text[pair['source_index']])
                    iid = item['item_id']
                    if iid in items and item != items[iid]:
                        raise ValueError('Deduplicated public item has conflicting contents')
                    items[iid] = item
                    origin = {**cell, 'slot_number':slot_number,
                        'requested_stratum':choice['requested_stratum'],
                        'selection_origin':choice['selection_origin'],
                        'native_candidate_count':choice['native_candidate_count'],
                        'pair':pair, 'selection_sha256':rank(pair), 'item_id':iid,
                        'raw_target':target,
                        'source_atom_ids':source_atom_ids[issue, pair['source_id']],
                        'atomic_context_provenance':sorted({provenance[a] for a in source_atom_ids[issue,pair['source_id']]})}
                    slots.append(origin)
                    item_origins[iid].append(len(slots)-1)
    if len(cell_summaries) != 40 or len(slots) != 120:
        raise ValueError('Must retain exactly forty cells and 120 planned slots')
    if len({(s['case_id'],s['condition'],s['axis'],s['slot_number']) for s in slots}) != 120:
        raise ValueError('Duplicate planned slot')
    paths = sorted(input_paths)
    with ThreadPoolExecutor(max_workers=16) as pool:
        hashes = dict(zip([str(p.relative_to(root)) for p in paths], pool.map(digest, paths)))
    for name in ['reviewed_expression.py','subscription_match.py','scoped_measurement.py',
                 'subscription_set_audit.py']:
        hashes['code/' + name] = digest(root / name)
    order = sorted(items, key=lambda iid:sha_bytes(('natural-v5-shuffle|' + iid).encode()))
    public = [items[iid] for iid in order]
    output.mkdir(parents=True, exist_ok=False)
    (output / 'packets').mkdir()
    public_path = output / 'blinded-items.jsonl'
    public_path.write_text(''.join(json.dumps(item, ensure_ascii=False) + '\n' for item in public))
    batch_paths = []
    for start in range(0, len(public), batch_size):
        path = output / 'packets' / ('batch-%03d.json' % (start // batch_size + 1))
        path.write_text(json.dumps({'items':public[start:start+batch_size]}, ensure_ascii=False) + '\n')
        batch_paths.append(path)
    manifest = {'kind':'private_fixed_natural_development_selection',
        'selection_rule':'SHA256(natural-v5-audit-20261105| + source_id + | + decimal target index)',
        'fallback_rule':'Reserve one lowest-hash pair in each available native stratum first. Fill absent strata from remaining witnessed pairs in the same cell, then all not-expressed-target x endpoint-source pairs, each in the same hash order. Never repeat a source-target pair within a cell.',
        'scope':{'development_issues':sorted(DEVELOPMENT_ISSUES),'seed':27,
                 'families':['mistral','qwen'],'conditions':['deliberation','private_continuation'],
                 'axes':['position','consideration'],'scope':'round-2 endpoints only'},
        'input_sha256':hashes,'preparer_sha256':digest(Path(__file__)),
        'cells':cell_summaries,'slots':slots,'item_origin_slot_indices':dict(item_origins),
        'target_encoding':{'public_fields':list(PUBLIC_TARGET_FIELDS),
            'verbatim':True,'old_uncertainty_label_excluded':True,
            'consideration_contract_for_frozen_rubric':_prompt('additional-perspectives-20261105', 'prepare_natural_development_audit.243.55')},
        'public_blinded_items_sha256':digest(public_path),
        'public_packet_sha256':{p.name:digest(p) for p in batch_paths},
        'interpretation':'Fixed diagnostic selected using existing development judgments, not a random accuracy sample; no new judgments or condition comparisons computed.',
        'rubric_attached':False,'judge_runs_created':False}
    private_path = output / 'private-selection-manifest.json'
    private_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    readiness = {'planned_cells':40,'planned_slots':120,'unique_blinded_items':len(items),
        'deduplicated_repeated_slots':120-len(items),'packet_batches':len(batch_paths),
        'requested_stratum_counts':dict(Counter(s['requested_stratum'] for s in slots)),
        'selection_origin_counts':dict(Counter(s['selection_origin'] for s in slots)),
        'input_files_hashed':len(hashes),'no_new_judgments':True,
        'no_new_condition_comparisons':True,'untouched_issues_read':False,
        'rubric_attached':False,'judge_runs_created':False,
        'blinded_items_sha256':digest(public_path),
        'private_selection_manifest_sha256':digest(private_path),
        'preparer_sha256':digest(Path(__file__))}
    (output / 'readiness.json').write_text(json.dumps(readiness, indent=2) + '\n')
    return readiness


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--batch-size', type=int, default=10)
    args = ap.parse_args()
    if args.batch_size < 1:
        ap.error('Positive batch size required')
    print(json.dumps(prepare(args.root, args.output, args.batch_size)))

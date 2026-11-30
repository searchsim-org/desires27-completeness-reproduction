"""Closed-bank, blinded BASIC-criterion review for the actual replay-v3 protocol.

No provider clients, keys, paid APIs, or local research-data processing. Public
pages transit the hosted tool bridge; annotations and raw inputs stay on the cluster.
"""
from study_prompts import prompt as _prompt
import argparse, collections, hashlib, json, math, os, pathlib, random, sqlite3, subprocess, sys
import audit_hosted_packets as h

BASE = h.BASE
GEN = BASE / 'replay-v3-replications-v1'
ROOT = BASE / 'parallel-rq-closure-v1/replay-v3-hosted-review-v1'
STAGING = BASE / 'parallel-rq-closure-v1/replay-v3-hosted-staging-v1'
DIAG = BASE / 'parallel-rq-closure-v1/hosted-evidence-diagnostic-v1'
FRAME = BASE / 'graded-matching-v1/plan.remote.json'
MAPS = BASE / 'graded-matching-v1/literal-completion-v1/positive-class-audit-v1/maps.remote.json'
RUBRIC_SHA = '00b8a94cac171491a2e77745bfe061da53fc21871a6246497fb8bd62429ff794'
PROTOCOL = 'replay-v3-explicit-self-id'
SEED = 202611201900
PUBLIC = ROOT / 'public'
PRIVATE = ROOT / 'private'
RESULTS = PRIVATE / 'responses'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def opaque(kind, value):
    return h.digest(['replay-v3-hosted-v1', SEED, kind, value])[:24]


def partition(case_ids, maximum=30):
    order = sorted(case_ids)
    random.Random(SEED + 1).shuffle(order)
    count = math.ceil(len(order) / maximum)
    assert count > 0
    width, extra = divmod(len(order), count)
    shards, start = [], 0
    for i in range(count):
        size = width + int(i < extra)
        shards.append({'id': opaque('shard', i), 'case_ids': order[start:start + size]})
        start += size
    assert max(len(s['case_ids']) for s in shards) <= maximum
    return shards


def known_reference_flags():
    """Reference-only selection; never reads source answers or effect tables."""
    responses = DIAG / 'private/reference-responses'
    flagged, input_hashes = {}, {}
    for path in sorted(responses.glob('*.json')):
        row = load(path)['response']
        flags = set(o['reason'] for o in row['omissions'])
        if row['binding'] == 'PROBLEM':
            flags.add('MAP_BINDING')
        if any(r['status'] == 'EXTRA' for r in row['requirements']):
            flags.add('MAP_EXTRA')
        if flags:
            flagged[path.stem] = sorted(flags)
        input_hashes[str(path)] = sha(path)
    assert len(input_hashes) == 97 and len(flagged) == 2
    # Match through reference-only packets/frame. Do not load private source
    # metadata, which also contains old grades, even though selection would not
    # have used those fields.
    flagged_references = {}
    for path in sorted((DIAG / 'public/reference-packets').glob('*.json')):
        packet = load(path)
        for reference in packet['references']:
            if reference['id'] in flagged:
                flagged_references[reference['id']] = reference
        input_hashes[str(path)] = sha(path)
    assert set(flagged_references) == set(flagged)
    frame, maps = load(FRAME), load(MAPS)
    map_flags = {}
    for row in frame['references']:
        content = {'question': row['question'], 'reference': row['reference'],
                   'requirements': {str(i): v['t'] for i, v in enumerate(maps[row['id']]['map']['required'])}}
        for rid, reference in flagged_references.items():
            if content == {k: reference[k] for k in content}:
                map_flags[row['id']] = flagged[rid]
    assert len(map_flags) == 2
    input_hashes[str(FRAME)] = sha(FRAME)
    input_hashes[str(MAPS)] = sha(MAPS)
    input_hashes[str(DIAG / 'private/reference-phase-freeze.json')] = sha(DIAG / 'private/reference-phase-freeze.json')
    return map_flags, input_hashes


def freeze_contract():
    assert os.environ.get('SLURM_JOB_ID') and not STAGING.exists()
    flags, hashes = known_reference_flags()
    contract = {
        'status': 'frozen development diagnostic; not a confirmation preregistration',
        'protocol': PROTOCOL, 'population': 'top_individual', 'repetitions': [1, 2],
        'question_count': 5, 'original_reference_count': 279,
        'primary_measure': 'full', 'secondary_measure': 'substantive',
        'primary_contrasts': ['ordinary_minus_private', 'ordinary_minus_direct'],
        'question_weights': 'equal',
        'estimator': 'Average the two paired run contrasts within each question, then average five questions equally. Aggregate weights by canonical annotation case before bounding shared unknowns.',
        'unknown_policy': _prompt('parallel-rq-closure-20261120', 'replay_hosted.103.26'),
        'sensitivity': {'name': 'exclude_known_reference_map_flags', 'excluded_map_ids': sorted(flags),
                        'flag_codes': flags, 'selection': 'Frozen reference-only assessments committed before any source exposure; no new outcomes used.',
                        'scope': _prompt('parallel-rq-closure-20261120', 'replay_hosted.106.33')},
        'old_zero_policy': 'Keep verified replay-v3 old0 hosted scores separate. This helper does not pool old0; any later three-run description needs a separately reviewed exact-lineage join.',
        'stopping': 'Complete every fixed logical match and hidden control before opening effect directions. No prompt/profile/model/criterion changes or extra runs based on direction.',
        'interpretation': _prompt('parallel-rq-closure-20261120', 'replay_hosted.109.26'),
        'criterion_sha256': RUBRIC_SHA, 'no_paid_provider_API_calls': True,
        'measurement_gate_released': False, 'reserved_questions_opened': False,
        'manuscript_modified': False, 'overleaf_synced': False,
        'source_blinding': 'No prior grades, conditions, model sources or hypotheses in public packets; answer text itself may reveal condition intrinsically. Procedural blinding is not an ACL.',
    }
    STAGING.mkdir(parents=True)
    h.write_new(STAGING / 'analysis-contract.json', contract)
    h.write_new(STAGING / 'reference-flag-selection-provenance.remote.json', hashes)
    print(json.dumps({'contract_frozen': True, 'contract_sha256': sha(STAGING / 'analysis-contract.json'),
                      'flagged_reference_maps': len(flags), 'no_source_bank_opened': True}))


def actual_states(ids):
    text = subprocess.run(['sacct', '-j', ','.join(ids), '--format=JobIDRaw,State', '--parsable2', '--noheader'],
                          check=True, capture_output=True, text=True).stdout
    return {a[0]: a[1] for a in (line.split('|') for line in text.splitlines()) if a[0] in ids}


def closed_source_gate(root, states=actual_states):
    """The bank must not even be hashed/opened until all writers are closed."""
    receipt_path = root / 'annotation-bank-receipt.json'
    receipt = load(receipt_path)
    assert receipt['complete'] is True and receipt['protocol'] == PROTOCOL
    assert receipt['references_used'] is False
    assert receipt['expected_endpoint_records'] == 90 and receipt['top_endpoint_records'] == 30
    assert receipt['new_generation_calls'] == 568
    assert receipt['borrowed_initial_records'] == 320 and receipt['borrowed_direct_records'] == 30
    jobs = receipt['new_writer_jobs']
    assert len(jobs) == 15 and all(str(j).isdigit() and state == 'COMPLETED' for j, state in jobs.items())
    all_ids = sorted(set(jobs) | {str(receipt['bank_writer_job_id'])})
    assert len(all_ids) == 16 and all(j.isdigit() for j in all_ids)
    current = states(all_ids)
    assert set(current) == set(all_ids) and set(current.values()) == {'COMPLETED'}, 'Source writer not closed'
    assert sha(root / 'plan.json') == receipt['plan_sha256']
    reuse = root / receipt.get('reuse_manifest_file', 'reuse-manifest.remote.json')
    assert reuse.parent == root and sha(reuse) == receipt['reuse_manifest_sha256']
    bank = root / 'annotation-bank.remote.json'
    assert sha(bank) == receipt['bank_sha256']
    return receipt, current, bank, reuse


def build_cases(endpoints, references, maps, controls):
    """Preserve every logical link while deduplicating exact displayed prompts."""
    issues = sorted({r['issue'] for r in references})
    assert len(references) == 279 and len(issues) == 5
    allowed = {(q, rep, sel, cond) for q in issues for rep in [1, 2]
               for sel in ['complementary', 'top_individual', 'random'] for cond in ['private', 'ordinary', 'direct']}
    actual = [(e['issue'], e['repetition'], e['selector'], e['condition']) for e in endpoints]
    assert len(actual) == len(set(actual)) == 90 and set(actual) == allowed
    assert all(e['references_used'] is False and isinstance(e['text'], str) and isinstance(e['source_id'], str) for e in endpoints)
    by_source = {}
    for e in endpoints:
        key = e['source_id']
        if key in by_source:
            assert by_source[key] == e['text']
        by_source[key] = e['text']
    cases, natural, synthetic = {}, [], []
    def add(question, reference, requirements, source):
        content = {'question': question, 'reference': reference, 'requirements': dict(enumerate(requirements)),
                   'source_blocks': dict(enumerate(source.splitlines(keepends=True) or ['']))}
        cid = opaque('case', content)
        case = dict(content, id=cid)
        if cid in cases:
            assert cases[cid] == case
        cases[cid] = case
        return cid
    for e in endpoints:
        if e['selector'] != 'top_individual':
            continue
        for r in references:
            if r['issue'] != e['issue']:
                continue
            mapped = maps[r['id']]
            assert mapped['valid'] and not mapped['unresolved']
            cid = add(r['question'], r['reference'], [v['t'] for v in mapped['map']['required']], e['text'])
            natural.append({'case_id': cid, 'issue': e['issue'], 'repetition': e['repetition'],
                            'condition': e['condition'], 'selector': e['selector'], 'source_id': e['source_id'],
                            'map_id': r['id'], 'reference_id': r['reference_id']})
    assert len(natural) == 1674 and len(controls) == 21
    for c in controls:
        cid = add(c['question'], c['reference'], [c['reference']], c['source'])
        synthetic.append({'case_id': cid, 'control_id': c['id'], 'name': c['name'], 'expected': c['expected']})
    return cases, natural, synthetic


def verify_endpoint_origins(endpoints, generation_root=GEN):
    """After the closed-writer gate, independently join bank text to real traces."""
    borrowed_root = BASE / 'development-replications-v1'
    databases, inputs, seeds = {}, {}, collections.defaultdict(set)
    for e in endpoints:
        assert type(e['repetition']) is int and e['references_used'] is False
        origin = e['origin']
        assert e['source_id'] == e['physical_source_id'] == origin['request_key']
        borrowed = e['condition'] == 'direct'
        expected_root = borrowed_root if borrowed else generation_root
        assert origin['root'] == str(expected_root) and origin['new_generation'] is (not borrowed)
        path = pathlib.Path(origin['database'])
        assert path.parent == expected_root / 'outputs'
        if borrowed:
            assert path.name == 'final-qwen.sqlite'
        else:
            assert path.name.startswith('final-qwen-shard-') and path.suffix == '.sqlite'
        if path not in databases:
            db = sqlite3.connect('file:' + str(path) + '?mode=ro', uri=True)
            databases[path] = {key: json.loads(payload) for key, payload in db.execute('select request_key,payload from events')}
            db.close()
            inputs[str(path)] = sha(path)
        event = databases[path][e['source_id']]
        identity = event['identity']
        assert h.digest(event) == origin['payload_sha256'] and event['text'] == e['text']
        assert not event['references_used']
        assert all(identity[k] == e[k] for k in ['issue', 'repetition', 'selector', 'condition'])
        assert identity['stage'] == 'final'
        assert event['seed'] == e['seed'] and event['cap'] == e['cap'] == 768
        assert event['model_id'] == e['model_id'] == 'Qwen/Qwen2.5-7B-Instruct'
        assert event['revision'] == e['revision'] == 'a09a35458c702b33eeacc393d103063234e8bc28'
        if not borrowed:
            assert event['new_generation'] is True
        seeds[e['issue'], e['repetition'], e['selector']].add(e['seed'])
    assert all(len(v) == 1 for v in seeds.values()), 'Common final-seed pairing changed'
    return inputs


def prepare():
    assert os.environ.get('SLURM_JOB_ID') and not ROOT.exists()
    contract_path = STAGING / 'analysis-contract.json'
    contract = load(contract_path)
    assert contract['protocol'] == PROTOCOL and contract['criterion_sha256'] == RUBRIC_SHA
    selection_path = STAGING / 'reference-flag-selection-provenance.remote.json'
    selection_inputs = load(selection_path)
    for path, expected in selection_inputs.items():
        assert sha(pathlib.Path(path)) == expected, 'Reference-only selection provenance changed'
    receipt, states, bank_path, reuse = closed_source_gate(GEN)
    rubric = h.load_rubric()
    assert hashlib.sha256(rubric.GRADE.encode()).hexdigest() == RUBRIC_SHA
    endpoints = load(bank_path)
    endpoint_inputs = verify_endpoint_origins(endpoints)
    frame = load(FRAME)
    cases, links, controls = build_cases(endpoints, frame['references'], load(MAPS), frame['controls'])
    reference_ids = {r['id'] for r in frame['references']}
    assert set(contract['sensitivity']['excluded_map_ids']) <= reference_ids
    PUBLIC.mkdir(parents=True)
    RESULTS.mkdir(parents=True)
    shards = []
    for item in partition(cases):
        packet = {'version': 'replay-v3-hosted-basic-v1', 'shard_id': item['id'], 'criterion': rubric.GRADE,
                  'criterion_sha256': RUBRIC_SHA,
                  'instructions': _prompt('parallel-rq-closure-20261120', 'replay_hosted.257.34'),
                  'cases': [cases[cid] for cid in item['case_ids']]}
        path = PUBLIC / (item['id'] + '.json')
        h.write_new(path, packet)
        shards.append({'shard_id': item['id'], 'cases': len(item['case_ids']), 'sha256': sha(path), 'bytes': path.stat().st_size})
    public = {'version': 'replay-v3-hosted-basic-v1', 'criterion_sha256': RUBRIC_SHA,
              'total_cases': len(cases), 'shards': shards,
              'response_format': {'cases': [{'id': 'opaque', 'v': 'F|P|A|U', 'r': [[0, 'E|P|M|C|U']], 'w': None}]},
              'data_handling': 'Case/annotation files stay remote; raw pages transit hosted tool context. No paid provider APIs; account quota usage is not measured.'}
    h.write_new(PUBLIC / 'manifest.json', public)
    h.write_new(PRIVATE / 'logical-links.remote.json', links)
    h.write_new(PRIVATE / 'controls.remote.json', controls)
    h.write_new(PRIVATE / 'registry.json', {})
    inputs = {str(p): sha(p) for p in [bank_path, GEN / 'annotation-bank-receipt.json', GEN / 'plan.json', reuse,
                                               FRAME, MAPS, contract_path, selection_path, pathlib.Path(rubric.__file__), pathlib.Path(h.__file__)]}
    inputs.update(endpoint_inputs)
    freeze = {'status': 'prepared, annotation execution unreleased', 'execution_permitted': False,
              'public_manifest_sha256': sha(PUBLIC / 'manifest.json'), 'input_file_sha256': inputs,
              'logical_links_sha256': sha(PRIVATE / 'logical-links.remote.json'), 'controls_sha256': sha(PRIVATE / 'controls.remote.json'),
              'code_sha256': sha(pathlib.Path(__file__)), 'criterion_sha256': RUBRIC_SHA,
              'analysis_contract_sha256': sha(contract_path), 'writer_states': states,
              'logical_natural_pairs': len(links), 'logical_controls': len(controls), 'unique_cases': len(cases),
              'unique_natural_cases': len({v['case_id'] for v in links}), 'unique_control_cases': len({v['case_id'] for v in controls}),
              'cross_kind_dedup': len({v['case_id'] for v in links} & {v['case_id'] for v in controls}),
              'deduplication': _prompt('parallel-rq-closure-20261120', 'replay_hosted.281.31'),
              'maximum_cases_per_shard': 30, 'seed': SEED, 'fresh_contexts_not_independent_annotators': True,
              'actual_protocol': receipt['protocol'], 'no_paid_provider_API_calls': True,
              'actual_endpoint_trace_joins_verified': len(endpoints),
              'reserved_questions_opened': False, 'measurement_gate_released': False,
              'manuscript_modified': False, 'overleaf_synced': False}
    h.write_new(PRIVATE / 'freeze.json', freeze)
    print(json.dumps({'prepared': True, 'freeze_sha256': sha(PRIVATE / 'freeze.json'),
                      'logical_natural_pairs': len(links), 'logical_controls': len(controls),
                      'unique_cases': len(cases), 'shards': len(shards), 'execution_permitted': False}))


def check_freeze(execution=False):
    freeze = load(PRIVATE / 'freeze.json')
    assert sha(PUBLIC / 'manifest.json') == freeze['public_manifest_sha256']
    assert sha(PRIVATE / 'logical-links.remote.json') == freeze['logical_links_sha256']
    assert sha(PRIVATE / 'controls.remote.json') == freeze['controls_sha256']
    assert sha(pathlib.Path(__file__)) == freeze['code_sha256']
    for path, expected in freeze['input_file_sha256'].items():
        assert sha(pathlib.Path(path)) == expected
    if execution:
        release = load(PRIVATE / 'execution-release.json')
        assert release == {'reviewed_by': '/root', 'preparation_freeze_sha256': sha(PRIVATE / 'freeze.json'),
                           'execution_approved': True, 'basic_criterion_unchanged': True,
                           'no_paid_provider_API': True, 'no_reserved_release': True}
    return freeze


def options(grade, metric):
    return {0, 1} if grade == 'U' else {int(grade == 'F' if metric == 'full' else grade in ['F', 'P'])}


def linear_bounds(values, terms):
    coefficients = collections.Counter()
    for cid, weight in terms:
        coefficients[cid] += weight
    lower = upper = 0.
    for cid, weight in coefficients.items():
        a, b = min(values[cid]), max(values[cid])
        lower += weight * (a if weight >= 0 else b)
        upper += weight * (b if weight >= 0 else a)
    return lower, upper


def summarize(links, grades, excluded=()):
    selected = [r for r in links if r['map_id'] not in set(excluded)]
    issues = sorted({r['issue'] for r in selected})
    assert len(issues) == 5
    by = {(r['issue'], r['repetition'], r['condition'], r['reference_id']): r['case_id'] for r in selected}
    assert len(by) == len(selected)
    frames = {q: sorted({r['reference_id'] for r in selected if r['issue'] == q}) for q in issues}
    assert all(frames.values())
    for q, refs in frames.items():
        assert {(q, rep, cond, ref) for rep in [1, 2] for cond in ['private', 'ordinary', 'direct'] for ref in refs} <= set(by)
    rows, coverage, totals = [], [], []
    for metric in ['full', 'substantive']:
        values = {cid: options(g, metric) for cid, g in grades.items()}
        for comparator in ['private', 'direct']:
            question_terms, per_run = {}, []
            for rank, q in enumerate(issues):
                refs = frames[q]
                terms = []
                for rep in [1, 2]:
                    current = [(by[q, rep, condition, ref], sign / len(refs)) for ref in refs
                               for condition, sign in [('ordinary', 1), (comparator, -1)]]
                    a, b = linear_bounds(values, current)
                    per_run.append({'fold': rank, 'repetition': rep, 'reference_count': len(refs), 'lower_pp': 100*a, 'upper_pp': 100*b})
                    terms += [(cid, weight / 2) for cid, weight in current]
                question_terms[q] = terms
                a, b = linear_bounds(values, terms)
                rows.append({'metric': metric, 'comparison': 'ordinary_minus_' + comparator, 'fold': rank,
                             'repetitions': [1, 2], 'reference_count': len(refs), 'lower_pp': 100*a, 'upper_pp': 100*b})
            combined = [(cid, weight / 5) for terms in question_terms.values() for cid, weight in terms]
            a, b = linear_bounds(values, combined)
            leave_one_out = []
            for rank, excluded_q in enumerate(issues):
                terms = [(cid, weight / 4) for q, terms in question_terms.items() if q != excluded_q for cid, weight in terms]
                c, d = linear_bounds(values, terms)
                leave_one_out.append({'excluded_fold': rank, 'lower_pp': 100*c, 'upper_pp': 100*d})
            totals.append({'metric': metric, 'comparison': 'ordinary_minus_' + comparator,
                           'lower_pp': 100*a, 'upper_pp': 100*b, 'per_question_run': per_run,
                           'leave_one_question_out': leave_one_out})
        for rank, q in enumerate(issues):
            for condition in ['private', 'ordinary', 'direct']:
                refs = frames[q]
                terms = [(by[q, rep, condition, ref], 1/(2*len(refs))) for rep in [1, 2] for ref in refs]
                a, b = linear_bounds(values, terms)
                coverage.append({'metric': metric, 'fold': rank, 'condition': condition, 'reference_count': len(refs),
                                 'lower_percent': 100*a, 'upper_percent': 100*b})
    return {'reference_count': sum(len(v) for v in frames.values()), 'questions': 5, 'repetitions': [1, 2],
            'contrasts': totals, 'paired_question_means': rows, 'coverage': coverage}


def aggregate():
    freeze = check_freeze(True)
    manifest = h.manifest()
    assert all((RESULTS / (s['shard_id'] + '.json')).exists() for s in manifest['shards']), 'Complete every fixed case before viewing effects'
    judgments, provenance = {}, []
    for s in manifest['shards']:
        response = load(RESULTS / (s['shard_id'] + '.json'))
        assert response['public_shard_sha256'] == s['sha256']
        judgments.update(response['grades'])
        provenance.append(response['registry_provenance'])
    links, controls = load(PRIVATE / 'logical-links.remote.json'), load(PRIVATE / 'controls.remote.json')
    expected = {r['case_id'] for r in links + controls}
    assert set(judgments) == expected
    grades = {cid: v['grade'] for cid, v in judgments.items()}
    checks = [dict(r, observed=grades[r['case_id']], exact_pass=grades[r['case_id']] == r['expected'],
                   false_full=grades[r['case_id']] == 'F' and r['expected'] != 'F') for r in controls]
    first_unknowns, converted = 0, 0
    for cid in expected:
        proposal = load(RESULTS / 'proposals' / (cid + '.json'))['first_proposal']
        first_unknowns += int(proposal.get('v') == 'U')
        converted += int(proposal.get('v') != 'U' and grades[cid] == 'U')
    contract = load(STAGING / 'analysis-contract.json')
    primary = summarize(links, grades)
    sensitivity = summarize(links, grades, contract['sensitivity']['excluded_map_ids'])
    assert primary['reference_count'] == 279 and sensitivity['reference_count'] == 277
    report = {'status': 'complete corrected replay-v3 BASIC hosted review',
              'logical_natural_pairs': len(links), 'logical_controls': len(controls), 'unique_annotation_cases': len(expected),
              'natural_grade_counts': dict(collections.Counter(grades[r['case_id']] for r in links)),
              'unique_case_grade_counts': dict(collections.Counter(grades.values())),
              'controls': checks, 'first_proposal_U_cases': first_unknowns, 'non_U_proposals_stored_U': converted,
              'original_reference_frame': primary, 'known_map_flag_sensitivity': sensitivity,
              'analysis_contract_sha256': freeze['analysis_contract_sha256'], 'preparation_freeze_sha256': sha(PRIVATE / 'freeze.json'),
              'one_model_level_assessment': True, 'fresh_contexts': len(manifest['shards']), 'provenance': provenance,
              'old_zero_pooled': False, 'measurement_gate_released': False, 'reserved_questions_opened': False,
              'interpretation': contract['interpretation'] + ' U ranges preserve shared-case dependence and are not confidence or truth bounds. Source text may reveal treatment intrinsically despite concealed metadata.',
              'no_paid_provider_API_calls': True, 'raw_files_remote': True, 'raw_pages_transit_tool_bridge': True,
              'manuscript_modified': False, 'overleaf_synced': False}
    h.write_new(ROOT / 'hosted-results.json', report)
    print(json.dumps({'complete': True, 'logical_natural_pairs': len(links), 'unique_cases': len(expected),
                      'control_exact_passes': sum(r['exact_pass'] for r in checks), 'report_path': str(ROOT / 'hosted-results.json')}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['freeze-contract', 'prepare', 'manifest', 'register', 'read', 'submit-page', 'validate-page', 'status', 'aggregate'])
    p.add_argument('--shard'); p.add_argument('--reviewer'); p.add_argument('--agent-task', default='parent-assigned')
    p.add_argument('--model-label', default='Hosted Codex default route; exact version not exposed')
    p.add_argument('--page', type=int, default=0); p.add_argument('--page-size', type=int, default=3); p.add_argument('--response-b64')
    a = p.parse_args()
    assert sys.platform != 'darwin', 'Research operations are remote only'
    if a.command == 'freeze-contract': return freeze_contract()
    if a.command == 'prepare': return prepare()
    check_freeze(a.command not in ['manifest', 'status'])
    h.ROOT, h.PUBLIC, h.PRIVATE, h.RESULTS = ROOT, PUBLIC, PRIVATE, RESULTS
    if a.command == 'manifest': print(json.dumps(h.manifest()))
    elif a.command == 'register': h.register(a.shard, a.reviewer, a.agent_task, a.model_label)
    elif a.command == 'read': h.read(a.shard, a.page, a.page_size)
    elif a.command in ['submit-page', 'validate-page']: h.submit_page(a.shard, a.reviewer, a.page, a.page_size, a.response_b64, a.command == 'submit-page')
    elif a.command == 'status': h.status()
    else: aggregate()


if __name__ == '__main__':
    main()

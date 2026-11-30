#!/usr/bin/env python3
"""Metadata-only preparation and validation for the fixed RQ2–4 generation plan."""
from study_prompts import prompt as _prompt
import argparse
import hashlib
import json
from pathlib import Path
import platform

RUN_ID = 'full-rq-execution-20261105-v1'
KNOWN_DEVELOPMENT = {
    '372096cc45e6dbbf6c7905e6cd9bab05487e749d1973b36c1344218ba069bca6',
    'bc67c7a8ff72ff06140895adf9acb56a77f17f1433d21ffb00490ef02aafb725',
    'de192c1615691524489c421795fcb82260884ca7a16d7417ac0c48a2ee7462be',
    'ed0e6977f893365a26020c611084a21caad854d4c4bd9144f6b4ac75f8a98b31',
    'ffd836ad063ce3fc49090a8e425672f5dead938a5f27732987847ee464acd2ea',
}
MODELS = {
    'qwen': {'model_id':'Qwen/Qwen2.5-7B-Instruct',
             'revision':'a09a35458c702b33eeacc393d103063234e8bc28',
             'model_dir':'__COMPLETENESS_MODEL_CACHE__/models--Qwen--Qwen2.5-7B-Instruct/snapshots/a09a35458c702b33eeacc393d103063234e8bc28'},
    'mistral': {'model_id':'mistralai/Mistral-7B-Instruct-v0.3',
                'revision':'c170c708c41dac9275d15a8fff4eca08d52bab71',
                'model_dir':'__COMPLETENESS_MODEL_CACHE__/models--mistralai--Mistral-7B-Instruct-v0.3/snapshots/c170c708c41dac9275d15a8fff4eca08d52bab71'},
}
PINNED_VENDOR_HASHES = {
    'run_society_engineering.py':'8aa995f56418cfdf878fc04d272dec7b2a960b31fc801c5af9110359a8657aee',
    'society_protocol.py':'a510e62da001a2f117d9743b3ba9a858d3ba444b373cf7bfac67578efa331772',
    'original_reliable_jsonl.py':'390d6944a3bab1c3bb3fc38d0a06f953017465a4551295c3fe2755312d7210cf',
}
CONFIG = {
    'role':_prompt('full-rq-execution-20261105-v1__standard-generation', 'standard_plan.31.11'),
    'population_sizes':[10,30,100], 'seeds':[27,28,29], 'rounds':2,
    'max_new_tokens':128, 'max_input_tokens':8192, 'batch_size':8,
    'temperature':0.7, 'top_p':0.9,
    'persona_source':'synthetic age/living-environment templates; unchanged original protocol',
    # Original protocol validation requires these legacy fields/values. The
    # independent native matching receipt is the actual execution gate.
    'topic_grouping_status':'pending_audit', 'confirmatory_ready':False,
    'coverage_scoring':'disabled_until_human_validation',
    'deliberation_group_size':5, 'development_issue_count':5,
}
CODE_FILES = ('standard_plan.py','run_task.py','reliable_jsonl.py',
              'original_reliable_jsonl.py','run_society_engineering.py',
              'society_protocol.py','run-standard.slurm')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def load(path):
    return json.loads(path.read_text())


def frozen_shards(question_rows, split):
    """Question-only schema is strict: no semantic reference fields accepted."""
    questions = {}
    for row in question_rows:
        if set(row) != {'issue_sha256','question'} or not isinstance(row['question'],str):
            raise ValueError('Only exact question text and its SHA256 are permitted')
        key = hashlib.sha256(row['question'].encode()).hexdigest()
        if key != row['issue_sha256'] or key in questions:
            raise ValueError('Question identity is incorrect or duplicated')
        questions[key] = row['question']
    calibration, test = split['calibration_issues'], split['test_issues']
    if (len(questions),len(calibration),len(test)) != (60,5,55):
        raise ValueError('Frozen plan requires 60 questions, five calibration and 55 test')
    if len(set(calibration)) != 5 or len(set(test)) != 55 or set(calibration) & set(test):
        raise ValueError('Calibration and test issue identities must be unique and disjoint')
    if set(questions) != set(calibration) | set(test):
        raise ValueError('Question catalogue and split differ')
    ordered = sorted(test)
    return [ordered[i:i+5] for i in range(0,len(ordered),5)]


def task_definition(index, shards):
    if not 0 <= index < 22 or len(shards) != 11:
        raise ValueError('Only the fixed 22 model-by-shard tasks are permitted')
    family = ['qwen','mistral'][index//11]
    shard = index % 11
    return {'task_index':index,'family':family,'shard_id':f'shard-{shard:02d}',
            'issues':shards[shard],**MODELS[family],
            'expected_protocol_cells':45,'expected_physical_events':37800,
            'expected_events_by_population':{'10':2700,'30':8100,'100':27000}}


def validate_receipt(receipt_path, plan_path):
    """A separately supplied, hash-bound natural gate is mandatory."""
    if receipt_path is None or not receipt_path.is_file():
        raise ValueError('A separate natural matching clearance receipt is required')
    receipt = load(receipt_path)
    if receipt.get('cleared_for_untouched') is not True or receipt.get('gate_kind') != 'natural_matching':
        raise ValueError('Untouched generation is not cleared by a natural matching gate')
    if receipt.get('standard_generation_plan_sha256') != digest(plan_path):
        raise ValueError('Clearance does not bind this generation plan')
    artifacts = {}
    for field in ['natural_gate','rubric']:
        value = receipt.get(field,{})
        path = Path(value.get('path',''))
        if not path.is_absolute() or not path.is_file() or digest(path) != value.get('sha256'):
            raise ValueError('Clearance evidence path/hash mismatch: '+field)
        artifacts[field] = path
    gate = load(artifacts['natural_gate'])
    if gate.get('cleared_for_untouched') is not True or gate.get('gate_kind') != 'natural_matching':
        raise ValueError('Natural gate artifact itself must explicitly clear untouched generation')
    if gate.get('rubric_sha256') != digest(artifacts['rubric']):
        raise ValueError('Natural gate and receipt refer to different rubrics')
    return {'receipt_path':str(receipt_path.resolve()),'receipt_sha256':digest(receipt_path),
            'natural_gate_path':str(artifacts['natural_gate']),
            'natural_gate_sha256':digest(artifacts['natural_gate']),
            'rubric_path':str(artifacts['rubric']),'rubric_sha256':digest(artifacts['rubric'])}


def prepare(run_root):
    if platform.system() == 'Darwin':
        raise ValueError('Real question processing is remote-only')
    code = run_root/'standard-generation'
    if (code/'plan.json').exists():
        raise ValueError('Generation plan already exists; refusing overwrite')
    qpath, spath = run_root/'prepared/questions-only.jsonl',run_root/'prepared/split.json'
    split = load(spath)
    if set(split['calibration_issues']) != KNOWN_DEVELOPMENT:
        raise ValueError('The five original development issues must remain calibration-only')
    shards = frozen_shards([json.loads(s) for s in qpath.read_text().splitlines()],split)
    for name, expected in PINNED_VENDOR_HASHES.items():
        if digest(code/name) != expected:
            raise ValueError('Original generator/protocol source changed: '+name)
    plan_dir = code/'frozen-inputs'
    plan_dir.mkdir(exist_ok=False)
    (code/'logs').mkdir(exist_ok=True)
    config_path = plan_dir/'config.json'
    config_path.write_text(json.dumps(CONFIG,indent=2)+'\n')
    selections = {}
    for i, issues in enumerate(shards):
        path = plan_dir/f'shard-{i:02d}-selection.json'
        path.write_text(json.dumps({'selected_issue_hashes':issues,
            'selection_rule':'Contiguous groups of five exact-question SHA256 identities sorted lexicographically',
            'source_split_sha256':digest(spath),'reference_answers_used':False},indent=2)+'\n')
        selections[path.name] = digest(path)
    plan = {'version':'standard-generation-v1','run_id':RUN_ID,'run_root':str(run_root),
        'role':'Frozen generation plan only; no test outcomes accessed in preparation',
        'questions_only_path':str(qpath),'questions_only_sha256':digest(qpath),
        'split_path':str(spath),'split_sha256':digest(spath),
        'config_path':str(config_path),'config_sha256':digest(config_path),
        'selection_sha256':selections,'shards':shards,
        'tasks':[task_definition(i,shards) for i in range(22)],
        'expected_unique_physical_events':831600,'expected_logical_condition_calls':924000,
        'resources':{'account':'__COMPLETENESS_SLURM_ACCOUNT__','partition':'gpu','qos':'normal','gres':'gpu:l40s:1',
                     'cpus':4,'mem':'31G','time':'12:00:00','array':'0-21%2'},
        'execution_code_sha256':{name:digest(code/name) for name in CODE_FILES},
        'original_sources':{
            'qwen_retry_generator_sha256':PINNED_VENDOR_HASHES['run_society_engineering.py'],
            'mistral_original_generator_sha256':'99d1f993aed9101cab81d0212218c7fe000b5bafb4d5b1211b914a4e8d72713a',
            'difference':'Storage-only: original buffered JSONL writer replaced by the reliable writer and writer SHA metadata; prompts, seed schedule, sampler and generation loops unchanged.',
            'selected_execution':'Unmodified Qwen retry generator for both pinned families, with a namespacing writer adapter'},
        'legacy_metadata_interpretation':{
            'references_CLI_argument':_prompt('full-rq-execution-20261105-v1__standard-generation', 'standard_plan.158.38'),
            'reference_file_sha256_in_generator_manifest':'SHA256 of question-only input; no semantic references supplied.',
            'coverage_scoring_legacy_flag':'Original validation compatibility only; semantic scoring stays disabled.',
            'development_issue_count':'Legacy per-shard limit of five, not a designation of test issues as development.',
            'confirmatory_ready':False,
            'topic_groups':'Question-disjoint split does not establish unseen topic domains; grouping must be fixed before semantic outcome evaluation.'},
        'event_identity':_prompt('full-rq-execution-20261105-v1__standard-generation', 'standard_plan.164.25'),
        'resume':'Verified complete tasks are skipped. Partial attempts are preserved; retry requires explicit --retry-incomplete and a new attempt directory. First valid complete attempt is accepted; no outcome-based attempt selection.',
        'cost':'All attempt logs and partial events retained. Failed-attempt recorded tokens are lower bounds; unrecorded inference is unknown, not zero. Slurm task identifiers and elapsed attempt time retained for full GPU accounting.',
        'clearance_required':{'separate_receipt':True,'cleared_for_untouched':True,
                              'gate_kind':'natural_matching','plan_hash_bound':True,
                              'natural_gate_and_rubric_hash_bound':True},
        'new_generations_started':False,'test_responses_or_scores_opened':False}
    path = code/'plan.json'
    path.write_text(json.dumps(plan,indent=2)+'\n')
    readiness = {'tasks':22,'shards':11,'test_issues':55,'calibration_issues_excluded':5,
                 'expected_new_physical_events':831600,'expected_logical_calls':924000,
                 'plan_sha256':digest(path),'questions_only_sha256':digest(qpath),
                 'split_sha256':digest(spath),'generator_sha256':PINNED_VENDOR_HASHES['run_society_engineering.py'],
                 'clearance_receipt_required':True,'launched':False}
    (code/'readiness.json').write_text(json.dumps(readiness,indent=2)+'\n')
    return readiness


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--run-root',type=Path,required=True)
    args=ap.parse_args()
    print(json.dumps(prepare(args.run_root)))

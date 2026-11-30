"""Remote aggregate-only closure receipt; never export source or judge text."""
import collections, hashlib, json, pathlib

BASE = pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
ROOT = BASE / 'five-milestone-measurement-v3'


def main():
    required = ['aggregate-report.json', 'canonical-union-report.json',
                'sensitivity-and-resources.json', 'fresh-family-supply.json',
                'fresh-selector-resampling.json', 'screening-and-deployment-costs.json',
                'contrast-audit-summary.json', 'consistency-audit-summary.json',
                'contrast-audit-recovery-summary.json', 'measurement-resolution-summary.json',
                'measurement-row-diagnosis.json', 'paired-union-contrasts.json']
    assert all((ROOT / name).exists() for name in required)
    plan = json.loads((ROOT / 'plan.remote.json').read_text())
    states = collections.Counter()
    cache_reused = 0
    attempts = 0
    for task in plan['tasks']:
        p = ROOT / 'decisions' / (task['task_id'] + '.json')
        if not p.exists():
            states['not_attempted'] += 1
            continue
        result = json.loads(p.read_text())
        states[result['state']] += 1
        cache_reused += bool(result.get('exact_request_cache_reused'))
        attempts += 1
    ledger = json.loads((BASE.parent / 'frontier-followup-20261117/pilot-budget.json').read_text())
    assert all(v['charged_or_reserved'] <= v['cap'] for v in ledger['providers'].values())
    receipt = {
        'date': '2026-11-19', 'remote_root': str(ROOT),
        'expected_measurement_batches': len(plan['tasks']),
        'attempted_batches': attempts, 'batch_states': dict(states),
        'exact_request_cache_reuses': cache_reused,
        'providers': ledger['providers'],
        'reference_counts_by_fold': [len(plan['references'][i]['references'])
                                     for i in sorted(plan['references'])],
        'artifact_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                            for name in required},
        'code_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in sorted((BASE / 'five-milestones-code').glob('*.py'))},
        'raw_processing_remote': True, 'manuscript_modified': False,
        'overleaf_synced': False, 'reserved_questions_opened': False,
        'all_semantic_labels_validated': False,
    }
    (ROOT / 'closure-receipt.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps({k: receipt[k] for k in ['attempted_batches', 'batch_states', 'providers']}))


if __name__ == '__main__':
    main()

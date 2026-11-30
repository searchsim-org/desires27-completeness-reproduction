"""Pure RQ5 selectors over globally fixed specifications and calibration data.

No test answers or test perspectives enter any selector. All tie-breaking is
lexicographic by stable specification ID. Data adapters remain remote.
"""
import hashlib
import json
import math
import random

AGES = (24, 36, 48, 60, 72)
ENVIRONMENTS = ('urban', 'suburban', 'rural')
FAMILIES = ('mistral', 'qwen')


def specification_pool():
    result = []
    for family in FAMILIES:
        result.append({'spec_id': family + ':no-profile', 'family': family, 'profile': None})
        for age in AGES:
            for place in ENVIRONMENTS:
                result.append({'spec_id': f'{family}:age-{age}:{place}', 'family': family,
                               'profile': {'age': age, 'living_environment': place}})
    return sorted(result, key=lambda x: x['spec_id'])


def identity_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_coverage(specs, coverage, calibration_issues):
    ids = {x['spec_id'] for x in specs}
    if set(coverage) != ids:
        raise ValueError('Every specification needs calibration coverage, including explicit empty sets')
    allowed = set(calibration_issues)
    for sid, members in coverage.items():
        if not isinstance(members, set):
            raise ValueError('Coverage must be an explicit set, not missing labels/default zero')
        if any(len(x) not in [2,3] or x[0] not in allowed for x in members):
            raise ValueError('Coverage includes a non-calibration issue')


def greedy(specs, coverage, calibration_issues, k, weights=None):
    """Unweighted primary objective matches the manuscript's union objective.

    Optional fixed target weights provide an equal-issue sensitivity, not a
    substitute selected after seeing test results. In the production protocol,
    each target is (issue,calibration_seed,reference_id). Keeping the seed in the
    target identity evaluates each sampled population realization separately;
    it must not pool lucky reference hits across different realizations.
    """
    validate_coverage(specs, coverage, calibration_issues)
    ids = sorted(x['spec_id'] for x in specs)
    if not 0 <= k <= len(ids):
        raise ValueError('Invalid selection budget')
    selected, covered, trace = [], set(), []
    if weights is not None:
        all_targets = set().union(*coverage.values())
        if not all_targets <= set(weights) or any(not math.isfinite(v) or v < 0 for v in weights.values()):
            raise ValueError('Every covered calibration target needs a nonnegative finite weight')
    while len(selected) < k:
        gains = {sid: sum(1.0 if weights is None else weights[t]
                          for t in coverage[sid] - covered)
                 for sid in ids if sid not in selected}
        sid = min(gains, key=lambda x: (-gains[x], x))
        trace.append({'spec_id': sid, 'marginal_gain': gains[sid]})
        selected.append(sid)
        covered.update(coverage[sid])
    return {'selected': selected, 'calibration_target_count': len(covered), 'trace': trace}


def random_selection(specs, k, seed):
    ids = sorted(x['spec_id'] for x in specs)
    if not 0 <= k <= len(ids):
        raise ValueError('Invalid selection budget')
    return sorted(random.Random(seed).sample(ids, k))


def model_balanced(specs, k, seed):
    families = sorted({x['family'] for x in specs})
    if not families or k % len(families):
        raise ValueError('Primary balanced selection requires divisible family quotas')
    rng = random.Random(seed)
    chosen = []
    for family in families:
        candidates = sorted(x['spec_id'] for x in specs if x['family'] == family)
        chosen.extend(rng.sample(candidates, k // len(families)))
    return sorted(chosen)


def embedding_diversity(specs, vectors, k):
    """Deterministic cosine farthest-first on calibration-only representations.

    Vectors must concatenate per-issue mean response embeddings in frozen issue
    order, from one common pinned encoder. First choose the point farthest from
    the centroid; later maximize distance to the nearest selected point.
    """
    ids = sorted(x['spec_id'] for x in specs)
    if set(vectors) != set(ids) or not 0 <= k <= len(ids):
        raise ValueError('Complete specification vector bank and valid k required')
    lengths = {len(v) for v in vectors.values()}
    if len(lengths) != 1 or not next(iter(lengths)):
        raise ValueError('Vectors need a common nonempty dimension')
    normalized = {}
    for sid in ids:
        if any(not math.isfinite(x) for x in vectors[sid]):
            raise ValueError('Nonfinite embedding')
        norm = math.sqrt(sum(x*x for x in vectors[sid]))
        if norm == 0:
            raise ValueError('Zero embeddings cannot silently become diversity')
        normalized[sid] = [x/norm for x in vectors[sid]]
    dimensions = next(iter(lengths))
    center = [sum(normalized[sid][j] for sid in ids)/len(ids) for j in range(dimensions)]
    norm = math.sqrt(sum(x*x for x in center))
    center = [x/norm for x in center] if norm else [0.0]*dimensions
    distance = lambda a,b: 1-sum(x*y for x,y in zip(a,b))
    chosen = []
    while len(chosen) < k:
        scores = {sid: (min(distance(normalized[sid],normalized[t]) for t in chosen)
                        if chosen else distance(normalized[sid],center))
                  for sid in ids if sid not in chosen}
        chosen.append(min(scores,key=lambda sid:(-scores[sid],sid)))
    return chosen


def amortized_extra_samples(calibration_calls, test_settings, deployment_k):
    """Integer allocation matches total GENERATION calls, never total dollars.

    Fixed settings are sorted tuples(issue,seed). No test outcomes enter allocation.
    A deterministic spread of the remainder prevents topic-order cost imbalance.
    """
    if calibration_calls < 0 or not test_settings or deployment_k < 1:
        raise ValueError('Invalid cost dimensions')
    settings = sorted(set(test_settings))
    if len(settings) != len(test_settings):
        raise ValueError('Duplicate test setting')
    quotient, remainder = divmod(calibration_calls, len(settings))
    ordered = sorted(settings,key=lambda x:identity_digest(['rq5-extra-allowance',x]))
    extra = set(ordered[:remainder])
    result = {s: deployment_k+quotient+int(s in extra) for s in settings}
    assert sum(result.values()) == calibration_calls + deployment_k*len(settings)
    return result


def derive_generation_seed(issue, seed, spec_id, draw=0):
    return int(identity_digest(['rq5-generation-v1',issue,seed,spec_id,draw])[:15],16) % (2**31-1)


def freeze_selection(specs, calibration_issues, test_issues, k, coverage, vectors,
                     encoder_metadata, input_hashes, calibration_completed_requests,
                     seeds=(27,28,29)):
    if set(calibration_issues) & set(test_issues):
        raise ValueError('Calibration and test issues overlap')
    if len(calibration_issues) != 5 or len(test_issues) != 55:
        raise ValueError('RQ5 uses the existing five development and 55 untouched issues')
    if not encoder_metadata.get('model_id') or not encoder_metadata.get('revision'):
        raise ValueError('Embedding encoder needs pinned provenance')
    expected={(q,s,a['spec_id']) for q in calibration_issues for s in seeds for a in specs}
    if set(calibration_completed_requests)!=expected:
        raise ValueError('Every calibration request needs a completed measurement, including explicit negatives')
    if any(len(t)!=3 or t[1] not in seeds for targets in coverage.values() for t in targets):
        raise ValueError('Production coverage identity must preserve calibration seed')
    selection = greedy(specs,coverage,calibration_issues,k)
    frozen = {'greedy':selection['selected'],
              'embedding_diversity':embedding_diversity(specs,vectors,k),
              'random':{str(s):random_selection(specs,k,s) for s in seeds},
              'model_balanced':{str(s):model_balanced(specs,k,s) for s in seeds}}
    return {'version':'rq5-selection-v1', 'specifications':specs, 'k':k,
            'calibration_issues':list(calibration_issues),'test_issues':list(test_issues),
            'generation_seeds':list(seeds),'populations':frozen,
            'calibration_selection_trace':selection['trace'],
            'encoder':encoder_metadata,'input_sha256':input_hashes,
            'test_outcomes_used_for_selection':False,
            'cost_scope':'Generation-call budget with calibration charged; annotation and embedding compute separately reported. No equal-total-dollar/compute claim.'}

"""Pure projections of complete native decisions; no semantic labels or inference calls.

Run with remote data only. A source is a physical output, even when several
conditions share it. Annotation-choice ranges are not accuracy bounds.
"""
from collections import defaultdict
import random
import statistics


def source_channels(left, right, expected_sources, expected_references):
    """Require an explicit decision for every pair before projecting any set."""
    sources, references = set(expected_sources), set(expected_references)
    expected = {(s, r) for s in sources for r in references}
    banks = []
    for rows in (left, right):
        bank = {}
        for row in rows:
            key = row['source_id'], row['reference_id']
            if key in bank:
                raise ValueError('Duplicate source/reference decision')
            value = row['full_coverage']
            if type(value) is not bool:
                raise ValueError('Missing or nonboolean labels cannot become zero')
            bank[key] = value
        if set(bank) != expected:
            raise ValueError('Complete, identical source/reference universes required')
        banks.append(bank)
    result = {}
    for source in sorted(sources):
        a = {r for r in references if banks[0][source, r]}
        b = {r for r in references if banks[1][source, r]}
        result[source] = {'a': a, 'b': b, 'same_witness': a & b}
    return result


def set_projection(channels, source_ids, denominator):
    ids = list(source_ids)
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate physical source in a collection')
    if not set(ids) <= set(channels):
        raise ValueError('Unjudged output in collection')
    targets = set(denominator)
    sets = {j: set() for j in ('a', 'b', 'same_witness')}
    witnesses = {j: defaultdict(list) for j in sets}
    for sid in ids:
        for judge in sets:
            for target in channels[sid][judge] & targets:
                sets[judge].add(target)
                witnesses[judge][target].append(sid)
    sets['set_vote_intersection'] = sets['a'] & sets['b']
    sets['set_vote_union'] = sets['a'] | sets['b']
    return {
        'denominator': sorted(targets), 'source_count': len(ids),
        'matching_opportunities_per_judge': len(ids) * len(targets),
        'covered': {j: sorted(v) for j, v in sets.items()},
        'coverage': {j: len(v) / len(targets) if targets else None for j, v in sets.items()},
        'witnesses': {j: dict(v) for j, v in witnesses.items()},
        'lone_witness_count': {j: sum(len(s) == 1 for s in v.values()) for j, v in witnesses.items()},
    }


def transitions(initial, public, final):
    initial, public, final = map(set, (initial, public, final))
    if not initial <= public:
        raise ValueError('Public cumulative set must contain the initial set')
    new = public - initial
    return {
        'initial_retained': sorted(initial & final),
        'initial_missing': sorted(initial - final),
        'public_new': sorted(new),
        'public_new_retained': sorted(new & final),
        'public_new_missing': sorted(new - final),
        'endpoint_only': sorted(final - public),
        'initial_retention_fraction': len(initial & final) / len(initial) if initial else None,
        'public_new_retention_fraction': len(new & final) / len(new) if new else None,
    }


def issue_contrasts(rows, fixed_settings):
    """Average fixed family/seed settings within an issue, never agent rows.

    rows: issue, setting(tuple), left, right. Require all settings, preserving
    undefined conditional fractions instead of silently dropping them.
    """
    expected = set(fixed_settings)
    if not expected:
        raise ValueError('Fixed settings must be declared before analysis')
    byissue = defaultdict(dict)
    for row in rows:
        issue, setting = row['issue'], tuple(row['setting'])
        if setting in byissue[issue]:
            raise ValueError('Duplicate fixed setting')
        byissue[issue][setting] = row
    result = {}
    for issue, settings in byissue.items():
        if set(settings) != expected:
            raise ValueError('Incomplete fixed settings; no partial-issue scoring')
        values = [r['left'] - r['right'] if r['left'] is not None and r['right'] is not None
                  else None for r in settings.values()]
        result[issue] = statistics.mean(values) if all(v is not None for v in values) else None
    return result


def paired_bootstrap(issue_values, issue_groups=None, repetitions=10000, seed=20261105):
    """Cluster resample issues/groups, preserving equal-issue point weighting.

    All observed members of a sampled group travel together. Bootstrap group
    replicates can have different issue counts; do not weight group means equally.
    """
    valid = {k: v for k, v in issue_values.items() if v is not None}
    if not valid:
        return {'issues': len(issue_values), 'defined_issues': 0, 'mean': None, 'interval95': None}
    if repetitions < 1:
        raise ValueError('Positive bootstrap repetition count required')
    groups = defaultdict(list)
    if issue_groups is not None and not set(valid) <= set(issue_groups):
        raise ValueError('Frozen group missing an issue')
    for issue in sorted(valid):
        groups[issue if issue_groups is None else issue_groups[issue]].append(valid[issue])
    keys = sorted(groups)
    rng = random.Random(seed)
    samples = []
    for _ in range(repetitions):
        draw = [v for _ in keys for v in groups[keys[rng.randrange(len(keys))]]]
        samples.append(statistics.mean(draw))
    samples.sort()
    def percentile(q):
        index = (len(samples)-1)*q
        low = int(index)
        high = min(low+1, len(samples)-1)
        return samples[low] + (samples[high]-samples[low])*(index-low)
    return {'issues': len(issue_values), 'defined_issues': len(valid), 'groups': len(keys),
            'mean': statistics.mean(valid.values()), 'interval95': [percentile(.025), percentile(.975)],
            'positive': sum(v > 0 for v in valid.values()), 'negative': sum(v < 0 for v in valid.values()),
            'zero': sum(v == 0 for v in valid.values()), 'repetitions': repetitions, 'seed': seed,
            'scope': 'Conditional fixed-settings issue/group bootstrap; not population representativeness.'}

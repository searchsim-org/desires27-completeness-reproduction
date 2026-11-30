"""Full-frame evidence parser and dependency-preserving Boolean projections."""
from study_prompts import prompt as _prompt
import itertools, json, re

RUBRIC = _prompt('rq-development-closure-20261119', 'core.4.9')


def parse(text):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result: raise ValueError('Duplicate JSON key')
            result[k] = v
        return result
    start = text.find('{')
    if start < 0: raise ValueError('No JSON object')
    obj, end = json.JSONDecoder(object_pairs_hook=unique).raw_decode(text, start)
    if '{' in text[end:]: raise ValueError('Multiple objects')
    return obj


def project(text, references, source):
    rows = {r['id']: [] for r in references}; errors = []
    try:
        obj = parse(text)
        assert isinstance(obj, dict) and all(isinstance(obj.get(k), list) for k in ['full', 'not_full', 'unclear'])
        for r in obj['full']:
            if not isinstance(r, dict) or not isinstance(r.get('id'), str) or r['id'] not in rows:
                errors.append('Invalid full ID'); continue
            q = r.get('quote'); good = isinstance(q, str) and bool(q) and q in source
            rows[r['id']].append(True if good else None)
            if not good: errors.append('Invalid exact evidence')
        for kind, value in [('not_full', False), ('unclear', None)]:
            for rid in obj[kind]:
                if not isinstance(rid, str) or rid not in rows: errors.append('Invalid other ID'); continue
                rows[rid].append(value)
    except (ValueError, TypeError, KeyError, AssertionError) as e:
        errors.append(type(e).__name__)
    values = {rid: vs[0] if len(vs) == 1 else None for rid, vs in rows.items()}
    return {'values': values, 'missing': sum(not vs for vs in rows.values()), 'duplicate': sum(len(vs) > 1 for vs in rows.values()),
            'unresolved': sum(v is None for v in values.values()), 'errors': errors}


def union(bank, keys):
    keys = set(keys)
    return (set().union(*(bank[k][0] for k in keys)), set().union(*(bank[k][1] for k in keys)))


def states(bank, groups, rid):
    groups = [set(g) for g in groups]
    for bits in itertools.product([0, 1], repeat=len(groups)):
        zeros = set().union(*(g for g, b in zip(groups, bits) if not b))
        if any(rid in bank[k][0] for k in zeros): continue
        if any(b and not any(rid in bank[k][1] for k in g - zeros) for g, b in zip(groups, bits)): continue
        yield bits


def bounds(bank, groups, refs, fn):
    lo = hi = 0
    for rid in refs:
        values = [fn(*bits) for bits in states(bank, groups, rid)]
        assert values, 'Inconsistent bank'
        lo += min(values); hi += max(values)
    return lo, hi

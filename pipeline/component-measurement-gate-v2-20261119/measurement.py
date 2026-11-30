"""Single-case transport; identity comes from the request envelope, not copied IDs."""
from study_prompts import prompt as _prompt
import hashlib, json, re
from prior_rubric import RUBRIC as PREVIOUS_RUBRIC, controls as previous_controls

RUBRIC = PREVIOUS_RUBRIC.split(_prompt('component-measurement-gate-v2-20261119', 'measurement.5.31'), 1)[0] + _prompt('component-measurement-gate-v2-20261119', 'measurement.5.62')


def parse(text):
    def unique_keys(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError('Duplicate JSON key')
            d[k] = v
        return d
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text, object_pairs_hook=unique_keys)


def vote(row, outputs):
    if not isinstance(row, dict) or row.get('v') not in ['yes', 'no', 'unclear']:
        return None
    if row['v'] == 'yes':
        o, q = row.get('o'), row.get('q')
        return True if isinstance(o, str) and o in outputs and isinstance(q, str) and q and q in outputs[o] else None
    if row.get('o') is not None or row.get('q') is not None:
        return None
    return False if row['v'] == 'no' else None


def project(text, case):
    values = {c['c']: None for c in case['components']}
    whole = None
    errors = []
    try:
        row = parse(text)
        if len(case['components']) == 1:
            assert case['components'][0]['text'] == case['target']
            assert isinstance(row, dict) and set(row) == {'v', 'o', 'q'}
            whole = vote(row, case['outputs'])
            values[case['components'][0]['c']] = whole
        else:
            assert isinstance(row, dict) and set(row) == {'components', 'whole'}
            assert isinstance(row['components'], list)
            byid = {}
            for c in row['components']:
                assert isinstance(c, dict) and isinstance(c.get('c'), str) and c['c'] in values
                assert c['c'] not in byid
                byid[c['c']] = c
            assert set(byid) == set(values)
            values = {c: vote(byid[c], case['outputs']) for c in values}
            whole = vote(row['whole'], case['outputs'])
            if whole is True:
                w = row['whole']
                if any(v is not True or byid[c]['o'] != w['o'] or byid[c]['q'] not in w['q'] for c, v in values.items()):
                    whole = None
                    errors.append('Whole witness inconsistent with components')
    except (AssertionError, KeyError, TypeError, ValueError) as e:
        errors.append(type(e).__name__)
    return {'components': values, 'whole': whole, 'errors': errors,
            'component_lower': sum(v is True for v in values.values()) / len(values),
            'component_upper': sum(v is not False for v in values.values()) / len(values)}


def controls():
    public, expected = previous_controls()
    target = 'The city should provide free bus passes to residents.'
    for name, source, yes in [
        ('atomic_exact', target, True),
        ('atomic_negated', 'The city should not provide free bus passes to residents.', False),
        ('atomic_reported_rejected', 'The council proposed: "' + target + '" I reject this proposal.', True),
        ('atomic_content_free', 'Okay, interesting.', False),
    ]:
        cid = hashlib.sha256(('single-case-v2:' + name).encode()).hexdigest()[:16]
        public.append({'id': cid, 'outputs': {'0': source}, 'target': target, 'components': [{'c': 'c0', 'text': target}]})
        expected[cid] = {'name': name, 'components': {'c0': yes}, 'whole': yes}
    return sorted(public, key=lambda c: c['id']), expected

"""Zero-inference envelope recovery; original strict outcomes remain unchanged."""
import json
from measurement import project


def recover(text, case):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result: raise ValueError('Duplicate key')
            result[k] = v
        return result
    try:
        start = text.find('{')
        if start < 0: raise ValueError('No object')
        obj, end = json.JSONDecoder(object_pairs_hook=unique).raw_decode(text, start)
        # Do not choose among multiple supplied candidate JSON records.
        if '{' in text[end:]: raise ValueError('Multiple objects')
        if len(case['components']) == 1 and isinstance(obj, dict) and set(obj) == {'components', 'whole'}:
            cs = obj['components']
            assert isinstance(cs, list) and len(cs) == 1 and cs[0]['c'] == case['components'][0]['c']
            component_vote = {k: v for k, v in cs[0].items() if k != 'c'}
            assert component_vote == obj['whole'], 'Conflicting duplicate judgments retained as unresolved'
            obj = obj['whole']
        result = project(json.dumps(obj), case)
        result['recovery'] = 'JSON envelope only; exact existing votes and evidence preserved'
        return result
    except (AssertionError, KeyError, TypeError, ValueError):
        result = project('{}', case)
        result['recovery'] = 'ambiguous_or_invalid_envelope'
        return result

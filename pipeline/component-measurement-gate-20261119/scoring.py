"""Evidence validation and separate component/full coverage; unknown is never zero."""
import collections, json, re


def intact_cases(text):
    decoder = json.JSONDecoder()
    for match in re.finditer(r'\{', text):
        try:
            row, _ = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(row, dict) and 'id' in row and 'components' in row:
            yield row


def validate_vote(row, outputs):
    if not isinstance(row, dict) or row.get('v') not in ['yes', 'no', 'unclear']:
        return None
    if row['v'] == 'yes':
        oid, quote = row.get('o'), row.get('q')
        if not isinstance(oid, str) or oid not in outputs or not isinstance(quote, str) or not quote or quote not in outputs[oid]:
            return None
        return True
    if row.get('o') is not None or row.get('q') is not None:
        return None
    return False if row['v'] == 'no' else None


def project(text, cases):
    grouped = collections.defaultdict(list)
    expected = {c['id']: c for c in cases}
    for row in intact_cases(text):
        if isinstance(row['id'], str) and row['id'] in expected:
            grouped[row['id']].append(row)
    result = {}
    for cid, case in expected.items():
        row = grouped[cid]
        ids = [c['c'] for c in case['components']]
        values = {c: None for c in ids}
        whole = None
        if row and all(r == row[0] for r in row):
            row = row[0]
            component_rows = collections.defaultdict(list)
            for c in row.get('components', []):
                if isinstance(c, dict) and c.get('c') in values:
                    component_rows[c['c']].append(c)
            for c, rows in component_rows.items():
                if all(r == rows[0] for r in rows):
                    values[c] = validate_vote(rows[0], case['outputs'])
            whole = validate_vote(row.get('whole'), case['outputs'])
            # A yes whole vote cannot overrule a missing or contradictory component vote.
            if whole is True and any(v is not True for v in values.values()):
                whole = None
            if whole is True:
                witness = row['whole']
                for rows in component_rows.values():
                    component = rows[0]
                    if component['o'] != witness['o'] or component['q'] not in witness['q']:
                        whole = None
                        break
        n = len(ids)
        result[cid] = {'components': values, 'whole': whole,
                       'component_lower': sum(v is True for v in values.values()) / n,
                       'component_upper': sum(v is not False for v in values.values()) / n}
    return result

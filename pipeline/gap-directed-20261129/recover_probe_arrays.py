"""Recover five candidate questions emitted as five one-element arrays."""
import json
import re

from probe_validation import validate_slots


def recover_slots(text):
    decoder = json.JSONDecoder()
    arrays = []
    cursor = 0
    while match := re.search(r"\[", text[cursor:]):
        start = cursor + match.start()
        try:
            values, width = decoder.raw_decode(text[start:])
        except ValueError:
            cursor = start + 1
            continue
        cursor = start + width
        if isinstance(values, list):
            arrays.append(values)
    if len(arrays) == 5 and all(len(a) == 1 and isinstance(a[0], str) for a in arrays):
        text = json.dumps([a[0] for a in arrays])
    elif len(arrays) == 1 and len(arrays[0]) == 5:
        text = json.dumps(arrays[0])
    return validate_slots(text)

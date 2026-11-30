#!/usr/bin/env python3
"""Remote token/call metadata only; never computes semantic outcomes."""
from study_prompts import prompt as _prompt
import argparse
import json
import platform
import sqlite3
from pathlib import Path


def run(root, database):
    scopes = [json.loads(s) for s in (root / 'prepared/scopes.jsonl').read_text().splitlines()]
    cells = sorted({(s['family'], s['issue'], s['seed'], s['condition']) for s in scopes})
    con = sqlite3.connect('file:' + str(database) + '?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    result = []
    for family, issue, seed, condition in cells:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM outputs WHERE family=? AND issue=? AND seed=? AND population=10\n               AND ((source_condition='independent_personas' AND role='initial' AND round=0)\n                    OR (source_condition=? AND role IN ('public','endpoint') AND round IN (1,2)))",
            (family, issue, seed, condition))]
        if len(rows) != 50 or len({r['event_id'] for r in rows}) != 50:
            raise ValueError('Expected 5N logical generation events for each matched cell')
        if any(r['input_tokens'] is None or r['output_tokens'] is None for r in rows):
            raise ValueError('Unknown token counts cannot become zero expenditure')
        def summary(selected):
            return {'calls': len(selected), 'input_tokens': sum(r['input_tokens'] for r in selected),
                    'output_tokens': sum(r['output_tokens'] for r in selected),
                    'at_cap_calls': sum(bool(r['at_cap']) for r in selected)}
        stages = {}
        for role in ['initial', 'public', 'endpoint']:
            rounds = [0] if role == 'initial' else [1, 2]
            for turn in rounds:
                selected = [r for r in rows if r['role'] == role and r['round'] == turn]
                if len(selected) != 10:
                    raise ValueError('Unmatched stage call count')
                stages[role + '_r' + str(turn)] = summary(selected)
        result.append({'family': family, 'issue': issue, 'seed': seed, 'condition': condition,
                       'all_calls_including_r1_probes': summary(rows), 'stages': stages})
    con.close()
    return {'cells': result, 'interpretation': 'Shared initial calls charged logically to each condition. The unused round-one endpoint probes still incurred generation cost. Equal calls and output caps do not imply equal input tokens or compute.',
            'new_generation_calls': 0}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, required=True)
    ap.add_argument('--database', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    if platform.system() == 'Darwin':
        ap.error('Keep source database processing remote')
    value = run(args.root, args.database)
    with args.output.open('x') as f:
        json.dump(value, f, indent=2)
        f.write('\n')
    print(json.dumps({'cells': len(value['cells']), 'new_generation_calls': 0}))

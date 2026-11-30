"""Remote exact-output reuse audit; never emits source text or semantic scores."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import platform
import time


def run(paths):
    seen, byissue, byfamily = set(), defaultdict(Counter), defaultdict(Counter)
    started = time.monotonic()
    for family, path in paths.items():
        file_hash = hashlib.sha256()
        with Path(path).open('rb') as stream:
            for line in stream:
                file_hash.update(line)
                event = json.loads(line)
                issue, text = event['issue_sha256'], event['text']
                key = (issue, hashlib.sha256(text.encode()).hexdigest())
                new = key not in seen
                seen.add(key)
                for counter in (byissue[issue], byfamily[family]):
                    counter['physical_events'] += 1
                    counter['first_exact_source_occurrences'] += new
                    counter['empty_outputs'] += not bool(text.strip())
                    counter['input_tokens'] += event['input_tokens']
                    counter['output_tokens'] += event['output_tokens']
                byfamily[family]['file_sha256'] = file_hash.hexdigest()
        # Cross-family new-source attribution depends on this fixed file order;
        # the total unique-source count is order invariant.
    return {'physical_events': sum(v['physical_events'] for v in byfamily.values()),
            'unique_question_and_exact_text_sources': len(seen),
            'issues': len(byissue), 'per_issue': dict(byissue), 'per_family': dict(byfamily),
            'elapsed_seconds': time.monotonic()-started,
            'normalization': 'none; exact Unicode text only, within identical issue',
            'source_texts_emitted': False, 'semantic_judgments_generated': False,
            'interpretation': 'Exact-source annotations may be reused with full origin mapping. Generation expenditure still counts every physical attempt. This is not semantic deduplication or coverage.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--qwen', required=True)
    parser.add_argument('--mistral', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if platform.system() == 'Darwin' or not os.environ.get('SLURM_JOB_ID'):
        parser.error('Raw trace processing requires a remote Slurm allocation')
    result = run({'qwen': args.qwen, 'mistral': args.mistral})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k: result[k] for k in ['physical_events','unique_question_and_exact_text_sources','issues']}))

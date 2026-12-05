#!/usr/bin/env python3
"""Remote question-only split preparation; never reads participant answers."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import platform
from collections import Counter


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def run(source, development, output):
    if platform.system() == 'Darwin':
        raise ValueError('Dataset processing stays remote')
    if output.exists():
        raise ValueError('Use a new immutable preparation directory')
    rows = list(csv.DictReader(source.open(encoding='utf-8-sig')))
    if len(rows) != 60 or not all({'question_text','source'} <= set(r) for r in rows):
        raise ValueError('Expected original sixty-question metadata catalogue')
    questions = {hashlib.sha256(r['question_text'].encode()).hexdigest(): r['question_text'] for r in rows}
    if len(questions) != 60:raise ValueError('Duplicate question identity')
    dev = sorted(json.loads(development.read_text())['selected_issue_hashes'])
    if len(dev) != 5 or not set(dev) <= set(questions):raise ValueError('Frozen development questions changed')
    output.mkdir(parents=True)
    catalogue = output / 'questions-only.jsonl'
    with catalogue.open('x') as f:
        for issue in sorted(questions):
            f.write(json.dumps({'issue_sha256':issue,'question':questions[issue]},ensure_ascii=False)+'\n')
    split = {'version':'question-disjoint-split-v1','calibration_issues':dev,
             'test_issues':sorted(set(questions)-set(dev)),
             'topic_grouping_status':'must be frozen before test-outcome evaluation',
             'no_strict_domain_unseen_claim':True,
             'question_catalogue_sha256':digest(catalogue),
             'question_source_sha256':digest(source),
             'development_selection_sha256':digest(development),
             'participant_answers_read':False,'test_agent_outcomes_read':False}
    (output/'split.json').write_text(json.dumps(split,indent=2)+'\n')
    metadata={'questions':60,'calibration_questions':5,'test_questions':55,
              'source_category_counts':dict(Counter(r['source'] for r in rows)),
              'split_sha256':digest(output/'split.json'),
              'question_catalogue_sha256':digest(catalogue),
              'participant_answers_read':False,'test_agent_outcomes_read':False}
    (output/'preparation-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    return metadata


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ['source','development','output']:p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();print(json.dumps(run(a.source,a.development,a.output)))

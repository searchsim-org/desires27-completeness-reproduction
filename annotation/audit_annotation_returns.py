#!/usr/bin/env python3
"""Validate independent offline exports and prepare an unfilled adjudication file."""
import argparse,json
from pathlib import Path
from completeness_measurement import load_human_export,agreement,digest_cards


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--cards',type=Path,required=True);ap.add_argument('--a1',type=Path);ap.add_argument('--a2',type=Path);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    a.output.mkdir(exist_ok=False)
    cards=[json.loads(s) for s in a.cards.read_text().splitlines() if s.strip()]
    summary={'input_sha256':digest_cards(cards),'expected_cases':len(cards),'human_validation_complete':False,'coverage_scoring_enabled':False}
    if a.a1 is None or a.a2 is None:
        summary.update(status='awaiting_two_independent_exports',human_labels_received=0)
    else:
        one=load_human_export(a.a1,cards,'A1');two=load_human_export(a.a2,cards,'A2')
        summary.update(status='awaiting_human_adjudication',human_labels_received=len(one)+len(two),
            agreement_by_task={task:agreement({c['card_id']:one[c['card_id']] for c in cards if c['task']==task},
                                            {c['card_id']:two[c['card_id']] for c in cards if c['task']==task})
                               for task in sorted({c['task'] for c in cards})})
        with (a.output/'adjudication-required.jsonl').open('x') as out:
            for c in cards:
                key=c['card_id'];out.write(json.dumps({'card_id':key,'task':c['task'],'A1_label':one[key]['label'],
                    'A2_label':two[key]['label'],'A1_endorsement':one[key]['endorsement'],'A2_endorsement':two[key]['endorsement'],
                    'adjudicated_label':'','adjudicated_endorsement':'','adjudicator_id':'','rationale':''})+'\n')
    (a.output/'annotation-status.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
if __name__=='__main__':main()

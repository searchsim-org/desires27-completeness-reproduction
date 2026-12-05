#!/usr/bin/env python3
"""Remote-only exact source preparation for the 55 frozen test questions.

No semantic extraction, grouping, matching, or test-agent response reads occur.
The original source parquet and five existing catalogues remain read-only.
"""
import argparse
from collections import Counter,defaultdict
from datetime import date,datetime
import hashlib
import json
import math
from pathlib import Path
import platform
import sqlite3

COLUMNS=['user','question_id','importance_rating','question','selection_text',
         'selection_position','freeresponse','votes','model','representation_rating','time','cluster_kmeans']


def sha(text):return hashlib.sha256(text.encode()).hexdigest()
def identity(value):return sha(json.dumps(value,sort_keys=True,ensure_ascii=False))
def source_identity(issue,text):return sha(json.dumps([issue,text],ensure_ascii=False))


def file_sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def safe(value):
    if isinstance(value,float) and not math.isfinite(value):return {'nonfinite_float':repr(value)}
    if isinstance(value,(datetime,date)):return {'iso8601':value.isoformat()}
    if isinstance(value,list):return [safe(x) for x in value]
    if isinstance(value,dict):return {str(k):safe(v) for k,v in value.items()}
    return value


def dump(path,value):
    with path.open('x') as f:json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')


def lines(path,records):
    with path.open('x') as f:
        for row in records:f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n')


def consolidate(raw,allowed,questions,source_file_sha):
    """Iterate physical rows, preserving variants and every rating provenance."""
    people={};sources={};origins=defaultdict(dict);rating_rows=[];counts=Counter();byissue=defaultdict(Counter)
    for source_row_index,row in enumerate(raw):
        counts['source_rows_total']+=1
        if not isinstance(row['question'],str):raise ValueError('Non-string source question')
        issue=sha(row['question'])
        if issue not in questions:raise ValueError('Source question outside frozen sixty-question catalogue: '+issue)
        if issue not in allowed:
            counts['calibration_rating_rows_skipped']+=1;continue
        if not isinstance(row['user'],str) or not row['user']:
            raise ValueError('Missing/non-string participant identity at source row '+str(source_row_index))
        if row['freeresponse'] is not None and not isinstance(row['freeresponse'],str):
            raise ValueError('Non-string free response at source row '+str(source_row_index))
        user_hash=sha(row['user']);pid=identity(['participant-question',issue,user_hash])
        record=people.setdefault(pid,{'participant_record_id':pid,'issue_sha256':issue,
                    'user_hash':user_hash,'statement_source_ids':set(),'cluster_values':{},
                    'source_question_ids':{},'rating_row_count':0,'missing_text_rows':0})
        record['rating_row_count']+=1
        cluster=safe(row['cluster_kmeans']);record['cluster_values'][identity(cluster)]=cluster
        qid=safe(row['question_id']);record['source_question_ids'][identity(qid)]=qid
        source_id=None;text=row['freeresponse']
        if text is None:
            record['missing_text_rows']+=1;counts['rating_rows_missing_text']+=1
        else:
            source_id=source_identity(issue,text)
            state='extractable' if text.strip() else 'blank'
            sources.setdefault(source_id,{'source_id':source_id,'issue_sha256':issue,
                              'question':questions[issue],'text':text,'source_state':state})
            record['statement_source_ids'].add(source_id)
            origins[source_id][pid]={'source_type':'participant','participant_record_id':pid,
                                    'user_hash':user_hash}
        payload={k:safe(row[k]) for k in COLUMNS if k not in ['user','question','freeresponse']}
        rating_rows.append({'rating_row_id':identity([source_file_sha,source_row_index]),
                            'source_row_index':source_row_index,'participant_record_id':pid,
                            'source_id':source_id,'issue_sha256':issue,'payload':payload})
        counts['selected_rating_rows']+=1;byissue[issue]['rating_rows']+=1
    for record in people.values():
        ids=sorted(record['statement_source_ids']);record['statement_source_ids']=ids
        record['cluster_values']=[record['cluster_values'][k] for k in sorted(record['cluster_values'])]
        record['source_question_ids']=[record['source_question_ids'][k] for k in sorted(record['source_question_ids'])]
        record['multiple_text_variants']=len(ids)>1
        record['missing_text_only']=not ids
        byissue[record['issue_sha256']]['participant_question_records']+=1
        counts['participant_records_with_multiple_text_variants']+=int(record['multiple_text_variants'])
        counts['participant_records_missing_text_only']+=int(record['missing_text_only'])
    for source in sources.values():
        byissue[source['issue_sha256']]['distinct_'+source['source_state']+'_texts']+=1
    counts.update({'participant_question_records':len(people),'distinct_source_texts':len(sources),
                   'extractable_source_texts':sum(s['source_state']=='extractable' for s in sources.values()),
                   'blank_source_texts':sum(s['source_state']=='blank' for s in sources.values()),
                   'distinct_participant_ids':len({r['user_hash'] for r in people.values()})})
    return people,sources,origins,rating_rows,dict(counts),{k:dict(v) for k,v in byissue.items()}


def run(args):
    import pyarrow.parquet as pq
    protocol=json.loads(args.protocol.read_text());split=json.loads(args.split.read_text())
    if file_sha(args.protocol)!=args.protocol_sha256:raise ValueError('Proposed protocol hash changed')
    if file_sha(args.source)!=protocol['source_parquet_sha256']:raise ValueError('Source parquet hash changed')
    if file_sha(args.split)!=protocol['split_sha256']:raise ValueError('Frozen split hash changed')
    if file_sha(args.questions)!=protocol['question_catalogue_sha256']:raise ValueError('Question catalogue hash changed')
    questions={r['issue_sha256']:r['question'] for r in map(json.loads,args.questions.read_text().splitlines())}
    if len(questions)!=60 or any(sha(q)!=sid for sid,q in questions.items()):raise ValueError('Question catalogue identity mismatch')
    allowed=set(split['test_issues']);calibration=set(split['calibration_issues'])
    if len(allowed)!=55 or len(calibration)!=5 or allowed&calibration:raise ValueError('Expected fixed disjoint5/55 split')
    if args.output.exists():raise ValueError('Use a new output directory; prepared source overwrite forbidden')
    args.output.resolve().relative_to(args.root.resolve())
    old_hashes={p.name:file_sha(p) for p in sorted(args.old_catalogues.glob('*.json'))}
    if len(old_hashes)!=5:raise ValueError('Expected exactlyfive existing reviewed development catalogues')
    pf=pq.ParquetFile(args.source)
    if not set(COLUMNS)<=set(pf.schema_arrow.names):raise ValueError('Required source fields missing')
    def raw():
        for batch in pf.iter_batches(batch_size=4096,columns=COLUMNS):
            yield from batch.to_pylist()
    people,sources,origins,ratings,counts,byissue=consolidate(raw(),allowed,questions,protocol['source_parquet_sha256'])
    if set(byissue)!=allowed:raise ValueError('Some frozen test questions lack participant records')
    args.output.mkdir(parents=True,exist_ok=False)
    lines(args.output/'sources.jsonl',(sources[sid] for sid in sorted(sources)))
    lines(args.output/'source-provenance.jsonl',({'source_id':sid,'origins':[origins[sid][pid] for pid in sorted(origins[sid])]}
                                               for sid in sorted(origins)))
    lines(args.output/'participant-records.jsonl',(people[pid] for pid in sorted(people)))
    db=sqlite3.connect(args.output/'participant-evidence.sqlite')
    db.executescript('''CREATE TABLE participant_records(record_id TEXT PRIMARY KEY,issue TEXT,user_hash TEXT,payload TEXT);
CREATE TABLE sources(source_id TEXT PRIMARY KEY,issue TEXT,text TEXT,state TEXT);
CREATE TABLE source_origins(source_id TEXT,record_id TEXT,PRIMARY KEY(source_id,record_id));
CREATE TABLE rating_rows(row_id TEXT PRIMARY KEY,source_row_index INTEGER,record_id TEXT,source_id TEXT,issue TEXT,payload TEXT);
CREATE INDEX rating_identity ON rating_rows(record_id);
''')
    db.executemany('INSERT INTO participant_records VALUES(?,?,?,?)',[(p['participant_record_id'],p['issue_sha256'],p['user_hash'],json.dumps(p,ensure_ascii=False)) for p in people.values()])
    db.executemany('INSERT INTO sources VALUES(?,?,?,?)',[(s['source_id'],s['issue_sha256'],s['text'],s['source_state']) for s in sources.values()])
    db.executemany('INSERT INTO source_origins VALUES(?,?)',[(sid,pid) for sid,items in origins.items() for pid in items])
    db.executemany('INSERT INTO rating_rows VALUES(?,?,?,?,?,?)',[(r['rating_row_id'],r['source_row_index'],r['participant_record_id'],r['source_id'],r['issue_sha256'],json.dumps(r['payload'],ensure_ascii=False,allow_nan=False)) for r in ratings])
    db.commit();db.close()
    extractable=[sources[sid] for sid in sorted(sources) if sources[sid]['source_state']=='extractable']
    lines(args.output/'extraction-packet-index.jsonl',({'index':i,'source_id':s['source_id'],
           'issue_sha256':s['issue_sha256'],'partition':i%3} for i,s in enumerate(extractable)))
    after={p.name:file_sha(p) for p in sorted(args.old_catalogues.glob('*.json'))}
    if after!=old_hashes:raise ValueError('The five original banks changed during source preparation')
    summary={'protocol_version':protocol['version'],'protocol_sha256':file_sha(args.protocol),
             'source_parquet_sha256':file_sha(args.source),'source_schema':[[f.name,str(f.type)] for f in pf.schema_arrow],
             'source_fields_read':COLUMNS,'source_fields_excluded':['llm_response','demographic fields'],
             'split_sha256':file_sha(args.split),'question_catalogue_sha256':file_sha(args.questions),
             'counts':counts,'per_issue_counts':byissue,'native_packet_plan':{
               'primary_sources':len(extractable),'audit_sources':len(extractable),'grouping_issues':55,
               'grouping_alias_review_issues':55,'partitions':3,'semantic_judges_launched':0},
             'old_five_catalogues_sha256_unchanged':old_hashes,'test_agent_outputs_read':False,
             'ratings_used_as_semantic_truth':False,'automatic_semantic_groups_created':0,
             'paid_inference_API_calls':0,'code_sha256':file_sha(Path(__file__))}
    summary['prepared_files_sha256']={p.name:file_sha(p) for p in sorted(args.output.iterdir()) if p.is_file()}
    dump(args.output/'preparation-summary.json',summary)
    return {'counts':counts,'native_packet_plan':summary['native_packet_plan'],
            'summary_sha256':file_sha(args.output/'preparation-summary.json'),
            'old_five_banks_unchanged':True,'test_agent_outputs_read':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for field in ['root','source','questions','split','protocol','old-catalogues','output']:
        p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--protocol-sha256',required=True);a=p.parse_args()
    if platform.system()=='Darwin':p.error('Participant source processing must remain remote')
    print(json.dumps(run(a)),flush=True)

#!/usr/bin/env python3
"""Prepare blinded unit-extraction work and pricing scenarios; never generates labels."""
from study_prompts import prompt as _prompt
import argparse,hashlib,json,platform,sqlite3
from collections import defaultdict
from pathlib import Path

SYSTEM=_prompt('additional-perspectives-20261105', 'prepare_followup.7.7')
RUBRIC=_prompt('additional-perspectives-20261105', 'prepare_followup.8.7')
SCHEMA={'type':'object','properties':{'units':{'type':'array','items':{'type':'object','properties':{'stance':{'type':'string'},'reason':{'type':'string'},'kind':{'type':'string','enum':['stance_reason','stance_only','consideration_only']},'attribution':{'type':'string','enum':['speaker','other','unclear']},'evidence':{'type':'array','items':{'type':'string'}},'factual_premises':{'type':'array','items':{'type':'string'}}},'required':['stance','reason','kind','attribution','evidence','factual_premises'],'additionalProperties':False}}},'required':['units'],'additionalProperties':False}
RATES={'claude-sonnet-5-5':{'input':2.,'output':10.},'claude-opus-5-5':{'input':4.,'output':20.}}

def h(x):return hashlib.sha256(x.encode()).hexdigest()
def fileh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def extraction_body(source):
    return {'model':'claude-sonnet-5-5','max_tokens':1024,'thinking':{'type':'between_tools'},'system':SYSTEM,'messages':[{'role':'user','content':RUBRIC+json.dumps({'source_id':source['source_id'],'question':source['question'],'text':source['text']},ensure_ascii=False)}],'output_config':{'format':{'type':'json_schema','schema':SCHEMA}}}
def parse_units(value,text,stop_reason='end_turn'):
    if stop_reason!='end_turn':return None
    if not isinstance(value,dict) or set(value)!={'units'} or not isinstance(value['units'],list):return None
    for unit in value['units']:
        if not isinstance(unit,dict) or set(unit)!=set(SCHEMA['properties']['units']['items']['required']):return None
        if not all(isinstance(unit[k],str) for k in ['stance','reason','kind','attribution']):return None
        if unit['kind'] not in ['stance_reason','stance_only','consideration_only'] or unit['attribution'] not in ['speaker','other','unclear']:return None
        if not isinstance(unit['evidence'],list) or not unit['evidence']:return None
        if not isinstance(unit['factual_premises'],list):return None
        if any(not isinstance(t,str) or not t or t not in text for t in unit['evidence']+unit['factual_premises']):return None
        if unit['kind']=='stance_reason' and not (unit['stance'] and unit['reason']):return None
        if unit['kind']=='stance_only' and (not unit['stance'] or unit['reason']):return None
        if unit['kind']=='consideration_only' and (unit['stance'] or not unit['reason']):return None
    return value['units']

def classification(reference_present,panel_present,distinct,relevant,factual_status):
    if reference_present is None or panel_present is None:return 'unresolved'
    if reference_present:return 'reference_covered'
    if panel_present:return 'panel_present_reference_omission'
    if distinct is None or relevant is None:return 'unresolved'
    if not distinct or not relevant:return 'not_additional'
    if factual_status not in ['no_factual_premise','verified']:return 'unresolved_factual_premise'
    return 'candidate_additional_to_observed_panel'

def reserve(body,input_rate,output_rate,batch=True):
    # Deliberately conservative planning proxy, not provider token count or billing guarantee.
    inp=len(json.dumps(body,ensure_ascii=False).encode())+1024
    return (inp*input_rate+body['max_tokens']*output_rate)/1e6*(.5 if batch else 1)

def prepare(root,out,freeze):
    frozen=json.loads(freeze.read_text());refpath=root/'validation-20261009-01/prepared/candidate-references.jsonl';refs=[json.loads(s) for s in refpath.read_text().splitlines()]
    questions={h(r['question']):r['question'] for r in refs};allowed=set(frozen['development_issue_hashes'])
    if set(questions)!=allowed or fileh(refpath)!=frozen['reference_file_sha256']:raise ValueError('Reference provenance mismatch')
    db=sqlite3.connect('file:'+str(root/'completeness-investigation-20261015-01/audited/traceable-evidence.sqlite')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    sources={};provenance=defaultdict(list);scopes=[]
    def add(issue,text,metadata):
        if issue not in allowed:raise ValueError('Nondevelopment source')
        sid=h(json.dumps([issue,text],ensure_ascii=False));sources[sid]={'source_id':sid,'issue_sha256':issue,'question':questions[issue],'text':text};provenance[sid].append(metadata);return sid
    human_ids=set();pilot_ids=set()
    for x in db.execute('SELECT * FROM participants ORDER BY issue,user_hash'):
        sid=add(x['issue'],x['statement'],{'source_type':'participant','user_hash':x['user_hash'],'cluster':x['cluster'],'split':x['split']});human_ids.add(sid);pilot_ids.add(sid)
    reference_sources={r['reference_id']:add(h(r['question']),r['candidate_perspective'],{'source_type':'reference','reference_id':r['reference_id']}) for r in refs}
    if not set(reference_sources.values())<=human_ids:raise ValueError('A medoid lacks a participant source')
    for row in db.execute("SELECT * FROM scopes WHERE population=10 AND seed IN (27,28,29) AND condition IN ('private_continuation','deliberation') AND (scope='public_cumulative' OR (scope='endpoint' AND round=2)) ORDER BY seed,issue,family,condition,round,scope"):
        f=dict(row);f['source_ids']=[]
        for e in db.execute('SELECT o.* FROM outputs o JOIN scope_events se ON se.family=o.family AND se.event_id=o.event_id WHERE se.scope_id=? ORDER BY o.event_id',(f['scope_id'],)):
            meta={k:e[k] for k in ['family','event_id','population','seed','agent_id','source_condition','role','round','at_cap']};meta['source_type']='agent'
            sid=add(e['issue'],e['statement'],meta);f['source_ids'].append(sid)
            if e['seed']==27:pilot_ids.add(sid)
        scopes.append(f)
    db.close()
    if len(scopes)!=240:raise ValueError('Missing source scopes')
    # De-duplicate repeated scope memberships without discarding their experimental identities.
    for sid,items in provenance.items():provenance[sid]=list({json.dumps(x,sort_keys=True):x for x in items}.values())
    out.mkdir(exist_ok=False,parents=True)
    for name,items in [('sources.jsonl',sources.values()),('source-provenance.jsonl',({'source_id':sid,'origins':items} for sid,items in provenance.items())),('scopes.jsonl',scopes)]:
        with (out/name).open('w') as f:
            for x in items:f.write(json.dumps(x,ensure_ascii=False)+'\n')
    dump(out/'reference-sources.json',reference_sources)
    totals={}
    for name,ids in [('seed27_diagnostic',pilot_ids),('all_three_seeds',set(sources))]:
        agent_ids=ids-human_ids;audited=set(human_ids)
        # Whole source audit: all human extraction plus 20% of unique agent texts by content hash.
        audited.update(sorted(agent_ids,key=lambda sid:h('audit-v1|'+sid))[:max(1,(len(agent_ids)+4)//5)])
        bodymap={sid:extraction_body(sources[sid]) for sid in sorted(ids)}
        extract_cost=sum(reserve(b,2,10) for b in bodymap.values());audit_cost=0
        for sid in audited:
            # Includes room for an extraction draft and a complete-coverage audit response.
            b=extraction_body(sources[sid]);b['max_tokens']=2048
            b['messages'][0]['content']+='\nEXTRACTION_DRAFT_RESERVE:\n'+'x'*4096
            audit_cost+=reserve(b,4,20)
        with (out/(name+'-extraction-batch.jsonl')).open('w') as f:
            for sid,b in bodymap.items():f.write(json.dumps({'custom_id':sid,'params':b},ensure_ascii=False)+'\n')
        dump(out/(name+'-audit-source-ids.json'),sorted(audited))
        totals[name]={'unique_extraction_sources':len(ids),'unique_participant_texts':len(human_ids),'unique_agent_texts_not_identical_to_participants':len(agent_ids),'extraction_audit_sources':len(audited),'extraction_batch_planning_reserve_usd':extract_cost,'extraction_audit_batch_planning_reserve_usd':audit_cost,'stage1_combined_batch_planning_reserve_usd':extract_cost+audit_cost,'status':'prepared_not_submitted'}
    p=root/'frozen-development-execution-20261015-01/execution/budget-state.json';ledger=json.loads(p.read_text())
    counts={'agent_events':len({(x['family'],x['event_id']) for xs in provenance.values() for x in xs if x['source_type']=='agent'}),'seed27_agent_events':len({(x['family'],x['event_id']) for xs in provenance.values() for x in xs if x['source_type']=='agent' and x['seed']==27}),'participant_records':sum(x['source_type']=='participant' for xs in provenance.values() for x in xs)}
    if counts!={'agent_events':2100,'seed27_agent_events':700,'participant_records':302}:raise ValueError('Paired design incomplete')
    summary={'design':'N10 private continuation versus deliberation; five development issues; public rounds0/1/2 and final endpoints; both model families; three existing seeds','counts':counts,'stages':totals,'pricing_checked_date':'2026-11-05','pricing_source':'https://platform.claude.com/docs/en/about-claude/pricing','structured_output_source':'https://platform.claude.com/docs/en/build-with-claude/structured-outputs','reserve_method':'UTF-8 bytes including schema plus1024 input-token proxy; full output caps; batch discount50%. Planning allowance, not exact billing/token-count guarantee. Extraction audit draft capped separately for reservation; overflow must be re-estimated, never silently truncated.','current_cumulative_cost_plus_reserved_usd':ledger['estimated_cumulative_cost_usd']+ledger['pending_reserve_usd'],'current_total_authorization_usd':20,'new_paid_requests':0,'raw_data_remain_remote':True,'novelty_or_validity_results_computed':False,'remaining_stages':[_prompt('additional-perspectives-20261105', 'prepare_followup.95.980'),'Deduplicate candidate additions by substantive stance and rationale across ALL conditions before comparing.',_prompt('additional-perspectives-20261105', 'prepare_followup.95.1238'),'Recompute reference coverage and additional-unit counts separately for public and endpoint scopes; inspect recovery/loss; confirm across seeds.'],'stage2_cost_status':'Cannot quote exact counts until extraction. Full costing requires extracted-unit multiplicities and number of candidate additions; no spending commitment or automatic submission.','original_primary_freeze_sha256':fileh(freeze),'reference_file_sha256':fileh(refpath),'prepared_sha256':{p.name:fileh(p) for p in out.iterdir() if p.is_file()},'code_sha256':fileh(Path(__file__))}
    dump(out/'preparation-summary.json',summary);return summary

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--freeze',type=Path,required=True);a=ap.parse_args()
    if platform.system()=='Darwin':ap.error('Keep raw-data processing remote')
    print(json.dumps(prepare(a.root,a.output,a.freeze)))
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Native batch transport for unchanged v5 semantics. No model calls or labels."""
from study_prompts import prompt as _prompt
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import re
import secrets
import sqlite3
from rq5_selection import identity_digest

HERE=Path(__file__).resolve().parent
CORE=HERE/'validation_v5/controls.py'
RUBRIC=HERE/'validation_v5/rubric.md'
SPEC=importlib.util.spec_from_file_location('pinned_controls_v5',CORE)
ctl=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(ctl)
PINNED={'controls.py':'55cd11db00e4ec330dc39f18117038274bfa7beade391c9c9b3fcc6c8dd3071f',
        'rubric.md':'91deb0ec76c11728dcd6d2cf22ded42fa2dfc568ccc6d5c58f77b6c9525cbb7c',
        'natural_v5.py':'eaa3063d2213e67c01c85f459df22634b28300537720658eb91a22aefcfc35f0'}
NATSPEC=importlib.util.spec_from_file_location('pinned_natural_v5',HERE/'natural_v5.py')
nat=importlib.util.module_from_spec(NATSPEC); NATSPEC.loader.exec_module(nat)

CONTRACT=_prompt('additional-perspectives-20261105', 'native_batch_v5.26.9')


def digest(x):return hashlib.sha256(ctl.canonical(x)).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def write(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x') as f:json.dump(x,f,ensure_ascii=False);f.write('\n')
def require(x,msg):
 if not x:raise ValueError(msg)
def provenance():
 values={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [CORE,RUBRIC,HERE/'natural_v5.py',Path(__file__)]}
 require(all(values[k]==v for k,v in PINNED.items()),'Pinned v5 instrument changed')
 return values


def expand_ids(tokens,refs):
 require(isinstance(tokens,list) and tokens,'Explicit nonempty reference list required')
 out=[]
 for token in tokens:
  require(isinstance(token,str),'Reference token must be string')
  if '..' not in token:out.append(token);continue
  match=re.fullmatch(r'r(\d{3})\.\.r(\d{3})',token)
  require(match is not None,'Malformed explicit reference range')
  a,z=map(int,match.groups());require(a<=z,'Reversed reference range')
  codes=['r'+str(i).zfill(3) for i in range(a,z+1)]
  require(all(code in refs for code in codes),'Range includes a reference absent from this frame')
  out.extend(codes)
 return out


def project(packet,response,allow_missing=False):
 """Expand ONLY explicit native assignments; call exact existing per-pair derive."""
 require(set(response)=={'run_id','packet_id','context_id','fresh_context','sources'},'Wrong batch response fields')
 require(response['run_id']==packet['run_id'] and response['packet_id']==packet['packet_id'],'Wrong packet binding')
 require(response['fresh_context'] is True and isinstance(response['context_id'],str) and response['context_id'].strip(),'Whole-pass context required')
 refs={r['reference_id']:r for r in packet['references']}
 sources={s['source_id']:s for s in packet['sources']}
 require(len(refs)==len(packet['references']) and len(sources)==len(packet['sources']),'Duplicate input ID')
 seen_sources=set();out=[];missing=[]
 for result in response['sources']:
  require(set(result)=={'source_id','views','assignments','full_reference_frame_reviewed','source_views_reviewed','qa_notes'},'Wrong source response fields')
  sid=result['source_id'];require(sid in sources and sid not in seen_sources,'Unknown/duplicate source');seen_sources.add(sid)
  require(result['full_reference_frame_reviewed'] is True and result['source_views_reviewed'] is True,'Source and complete frame review required')
  require(isinstance(result['qa_notes'],str) and result['qa_notes'].strip(),'Source QA notes required')
  views={}
  for v in result['views']:
   require(set(v)=={'view_id','view_form','exact_view_text','uncertainty_scope'},'Wrong view fields')
   require(isinstance(v['view_id'],str) and v['view_id'] and v['view_id'] not in views,'Unique view ID required')
   # Validate even unused views with the pinned validator, not substring semantics.
   test=dict(run_id=packet['run_id'],packet_id=packet['packet_id'],context_id=response['context_id'],fresh_context=True,
             view_form=v['view_form'],view_text=v['exact_view_text'],uncertainty_scope=v['uncertainty_scope'],
             semantic_content_faithful=False,status='absent',notes='Extraction schema validation only.')
   ctl.validate_response(dict(run_id=packet['run_id'],packet_id=packet['packet_id'],source=sources[sid]['text'],target=''),test)
   views[v['view_id']]=v
  seen=set()
  for group in result['assignments']:
   require(set(group)=={'reference_ids','status','semantic_content_faithful','view_id','notes'},'Wrong assignment fields')
   assigned_ids=expand_ids(group['reference_ids'],refs)
   vid=group['view_id'];require(vid is None or vid in views,'Unknown witness view')
   require(group['status']!='full' or vid is not None,'Full semantic vote requires an identified view')
   v=views[vid] if vid is not None else dict(view_form='none',exact_view_text='',uncertainty_scope='none')
   for rid in assigned_ids:
    require(rid in refs and rid not in seen,'Unknown/duplicate target assignment');seen.add(rid)
    pair=dict(run_id=packet['run_id'],packet_id=packet['packet_id'],source=sources[sid]['text'],target=nat.target_text(refs[rid]['target_reference']))
    original=dict(run_id=packet['run_id'],packet_id=packet['packet_id'],context_id=response['context_id'],fresh_context=True,
                  view_form=v['view_form'],view_text=v['exact_view_text'],uncertainty_scope=v['uncertainty_scope'],
                  semantic_content_faithful=group['semantic_content_faithful'],status=group['status'],notes=group['notes'])
    derived=ctl.derive(pair,original)
    out.append(dict(source_id=sid,reference_id=rid,selected_view_id=vid,original_response=original,derived=derived))
  missing.extend({'source_id':sid,'reference_id':rid,'full_coverage':None} for rid in refs if rid not in seen)
 missing.extend({'source_id':sid,'reference_id':rid,'full_coverage':None} for sid in sources if sid not in seen_sources for rid in refs)
 require(allow_missing or not missing,'Missing assignments remain missing; batch cannot be completed')
 return dict(pairs=out,missing=missing,complete=not missing)


def synthetic_controls():
 """Private fixed synthetic keys; never exposed in public packet metadata."""
 s='The fictional Noma council should keep its garden'
 return [dict(text=s+'.',target=dict(axis='position',stance=s+'.',reason=''),expected=True),
         dict(text='The proposition “'+s+'.” is false.',target=dict(axis='position',stance=s+'.',reason=''),expected=False),
         dict(text=s+' because the garden provides shade.',target=dict(axis='position',stance=s+'.',reason=''),expected=True),
         dict(text='A speaker stated, “'+s+'.” The narrator rejects that view.',target=dict(axis='position',stance=s+'.',reason=''),expected=True)]


def make_batches(question,frame,sources,batch_size,run_id):
 require(8<=batch_size<=16,'Batch size must be 8–16')
 require(frame and sources,'Nonempty full frame and source list required')
 framed=[dict(target={k:r.get(k,'') for k in ['axis','stance','reason']},private_id=r['group_id']) for r in frame]
 control=synthetic_controls();framed.append(dict(target=control[0]['target'],private_id=None))
 random.SystemRandom().shuffle(framed)
 require(len(framed)<=1000,'Three-digit local frame capacity exceeded')
 refs=[dict(reference_id='r'+str(i).zfill(3),target_reference=r['target']) for i,r in enumerate(framed)]
 refmap={refs[i]['reference_id']:r['private_id'] for i,r in enumerate(framed) if r['private_id'] is not None}
 control_ref=next(refs[i]['reference_id'] for i,r in enumerate(framed) if r['private_id'] is None)
 rows=list(sources)+[dict(private_id='control:'+str(i),text=c['text'],control_expected=c['expected']) for i,c in enumerate(control)]
 random.SystemRandom().shuffle(rows);packets=[];maps=[]
 count=(len(rows)+batch_size-1)//batch_size
 width,remainder=divmod(len(rows),count);start=0
 for i in range(count):
  stop=start+width+(i<remainder);selected=rows[start:stop];start=stop
  pid=secrets.token_hex(16);public=[];private=[]
  for s in selected:
   opaque=secrets.token_hex(12);public.append(dict(source_id=opaque,text=s['text']))
   private.append(dict(source_id=opaque,private_id=s['private_id'],analytic='control_expected' not in s,
                       control_reference_id=control_ref if 'control_expected' in s else None,
                       control_expected=s.get('control_expected')))
  packet=dict(schema='native-batch-transport-v5-compact-v2',run_id=run_id,packet_id=pid,question=question,
              rubric=RUBRIC.read_text(),typed_natural_contract=nat.SUPPLEMENT,batch_contract=CONTRACT,
              references=refs,sources=public,response_template=dict(run_id=run_id,packet_id=pid,context_id='ACTUAL_FRESH_PACKET_OR_BLOCK_CONTEXT',fresh_context=True,sources=[dict(source_id='COPY_SOURCE_ID',views=[dict(view_id='LOCAL_VIEW_ID',view_form='asserted',exact_view_text='EXACT_SOURCE_SPAN',uncertainty_scope='none')],assignments=[dict(reference_ids=['r000..r002'],status='partial',semantic_content_faithful=False,view_id=None,notes='NATIVE_TARGET_DIRECTED_RATIONALE')],full_reference_frame_reviewed=True,source_views_reviewed=True,qa_notes='NATIVE_SOURCE_QA_NOTES')]))
  packets.append(packet);maps.append(dict(packet_id=pid,packet_sha256=digest(packet),sources=private,
                                         analytic_reference_map=refmap,control_reference_id=control_ref))
 return packets,maps


def prepare_calibration(root,frames,out,batch_size=12):
 """Run remotely: serialize calibration sources without printing or judging them."""
 provenance()
 root=Path(root);out=Path(out)
 require(not out.exists(),'Output must be a fresh directory')
 plan=read(root/'prepared/rq5-calibration-plan.json')
 require(plan['split']=='calibration' and len(plan['calibration_issues'])==5 and len(plan['requests'])==480,'Wrong calibration plan')
 expected={identity_digest(r):r for r in plan['requests']};events={};dbmeta=[]
 for family in ['mistral','qwen']:
  path=root/'rq5-calibration'/family/'generations.sqlite'
  con=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True)
  dbmeta.append(dict(family=family,event_count=con.execute('SELECT COUNT(*) FROM events').fetchone()[0]))
  for key,payload in con.execute('SELECT request_key,payload FROM events'):
   item=json.loads(payload);request={k:item[k] for k in ['issue','seed','spec_id','draw']}
   require(key==identity_digest(request) and key in expected and key not in events,'Unexpected/duplicate request')
   require(item['issue'] in plan['calibration_issues'],'Non-development issue refused')
   events[key]=item
  con.close()
 require(set(events)==set(expected) and len(events)==480,'480 completed frozen calibration requests required')
 index={}
 for p in Path(frames).glob('*.json'):
  # Only human frame and question are used; participant_texts/query_atoms never exported.
  d=read(p)
  if d.get('issue_sha256') in plan['calibration_issues']:
   require(d['issue_sha256'] not in index,'Duplicate issue frame')
   index[d['issue_sha256']]=dict(question=d['question'],human_groups=d['human_groups'],frame_file_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 require(set(index)==set(plan['calibration_issues']),'Complete five development frames required')
 manifest=dict(schema='native-calibration-batch-v5',provenance=provenance(),plan_sha256=digest(plan),database_metadata=dbmeta,analytic_sources=480,judges={})
 for judge in ['a','b']:
  run=secrets.token_hex(16);mapping=[]
  for issue in plan['calibration_issues']:
   frame=index[issue];sources=[dict(private_id=k,text=v['text']) for k,v in events.items() if v['issue']==issue]
   packets,maps=make_batches(frame['question'],frame['human_groups'],sources,batch_size,run)
   for packet in packets:write(out/('public-'+judge)/(packet['packet_id']+'.json'),packet)
   mapping.extend(dict(**m,issue=issue,frame_sha256=frame['frame_file_sha256']) for m in maps)
  random.SystemRandom().shuffle(mapping)
  write(out/('private-map-'+judge+'.json'),dict(run_id=run,packets=mapping))
  manifest['judges'][judge]=dict(run_id=run,packets=len(mapping),analytic_sources=480,control_sources=20)
 write(out/'private-manifest.json',manifest)
 return dict(analytic_sources=480,judges=2,packets_per_judge=len(mapping),controls_per_judge=20,no_semantic_labels_generated=True)


def save(packet_path,response_path,out,judge_label,raw_dir=None):
 packet=read(packet_path);raw=Path(response_path).read_text()
 require(judge_label.strip(),_prompt('additional-perspectives-20261105', 'native_batch_v5.185.29'))
 hashes=provenance()
 capture=dict(packet=packet,packet_sha256=digest(packet),response_raw=raw,
              response_file_sha256=hashlib.sha256(raw.encode()).hexdigest(),judge_label=judge_label,provenance=hashes)
 # Record first, including malformed answers; exclusive capture prevents retries.
 write(Path(raw_dir or str(out)+'-raw')/(packet['packet_id']+'.json'),capture)
 response=json.loads(raw);derived=project(packet,response)
 write(Path(out)/(packet['packet_id']+'.json'),dict(**capture,response=response,
       projection=derived,raw_capture_sha256=digest(capture)))
 return dict(recorded=True,pairs=len(derived['pairs']))


def summarize(mapping_path,decisions,out,run_log):
 mapping=read(mapping_path);log=read(run_log);d=Path(decisions)
 for flag in ['fresh_context','no_key_access','no_feedback','no_retries','native_subscription','no_paid_api']:
  require(log.get(flag) is True,'Missing run attestation: '+flag)
 require({p.stem for p in d.glob('*.json')}=={p['packet_id'] for p in mapping['packets']},'All packets required before controls are graded')
 analytic=[];controls=[];contexts=set();labels=set()
 for m in mapping['packets']:
  record=read(d/(m['packet_id']+'.json'));packet=record['packet'];response=record['response']
  require(record['packet_sha256']==m['packet_sha256']==digest(packet),'Packet changed')
  require(packet['run_id']==mapping['run_id'] and json.loads(record['response_raw'])==response,'Raw response/binding changed')
  projection=project(packet,response);require(projection==record['projection'],'Projection changed')
  contexts.add(response['context_id']);labels.add(record['judge_label'])
  declared=log.get('packet_context_ids',{}).get(packet['packet_id'],log.get('context_id'))
  require(response['context_id']==declared,'Actual packet/block context differs from run log')
  smap={x['source_id']:x for x in m['sources']}
  bysource={}
  for pair in projection['pairs']:bysource.setdefault(pair['source_id'],[]).append(pair)
  for sid,rows in bysource.items():
   private=smap[sid]
   if private['analytic']:
    # Synthetic references and synthetic sources never enter analytic denominators.
    targets=[dict(reference_id=m['analytic_reference_map'][x['reference_id']],**{k:x[k] for k in ['selected_view_id','original_response','derived']}) for x in rows if x['reference_id'] in m['analytic_reference_map']]
    analytic.append(dict(request_key=private['private_id'],issue=m['issue'],targets=targets,
                         all_target_full=all(x['derived']['full_coverage'] for x in targets),target_count=len(targets)))
   else:
    selected=next(x for x in rows if x['reference_id']==private['control_reference_id'])
    controls.append(dict(control_id=private['private_id'],issue=m['issue'],expected=private['control_expected'],observed=selected['derived']['full_coverage'],agrees=private['control_expected']==selected['derived']['full_coverage']))
 require(len(labels)==1,'Consistent recorded judge/settings label required')
 result=dict(run_id=mapping['run_id'],context_ids=sorted(contexts),analytic_sources=analytic,controls=controls,
             controls_pass=all(x['agrees'] for x in controls),interpretation=_prompt('additional-perspectives-20261105', 'native_batch_v5.226.77'))
 write(out,result);return dict(analytic_sources=len(analytic),controls=len(controls),controls_pass=result['controls_pass'])


def compare_passes(a_path,b_path,out):
 a,b=read(a_path),read(b_path)
 require(not set(a['context_ids'])&set(b['context_ids']),'Independent passes require disjoint fresh packet/block contexts')
 def keyed(summary):
  result={}
  for source in summary['analytic_sources']:
   for target in source['targets']:
    key=(source['request_key'],target['reference_id'])
    require(key not in result,'Duplicate source-target pair')
    result[key]=target
  return result
 left,right=keyed(a),keyed(b)
 require(set(left)==set(right),_prompt('additional-perspectives-20261105', 'native_batch_v5.242.31'))
 counts=Counter()
 for k in left:
  x,y=left[k],right[k]
  vx,vy=x['derived']['full_coverage'],y['derived']['full_coverage']
  counts['both_full' if vx and vy else 'both_not_full' if not vx and not vy else 'disagree']+=1
  counts['original_unclear_a']+=x['original_response']['status']=='unclear'
  counts['original_unclear_b']+=y['original_response']['status']=='unclear'
 result=dict(pairs=len(left),counts=dict(counts),distinct_contexts=True,
             both_control_passes=a['controls_pass'] and b['controls_pass'],
             interpretation=_prompt('additional-perspectives-20261105', 'native_batch_v5.252.28'))
 write(out,result);return result


def main():
 p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='mode',required=True)
 a=s.add_parser('prepare-calibration');a.add_argument('--root',required=True);a.add_argument('--frames',required=True);a.add_argument('--out',required=True);a.add_argument('--batch-size',type=int,default=12)
 a=s.add_parser('save');a.add_argument('--packet',required=True);a.add_argument('--response',required=True);a.add_argument('--out',required=True);a.add_argument('--judge-label',required=True);a.add_argument('--raw-dir')
 a=s.add_parser('summarize');a.add_argument('--mapping',required=True);a.add_argument('--decisions',required=True);a.add_argument('--out',required=True);a.add_argument('--run-log',required=True)
 a=s.add_parser('compare-passes');a.add_argument('--a',required=True);a.add_argument('--b',required=True);a.add_argument('--out',required=True)
 a=p.parse_args()
 if a.mode=='prepare-calibration':r=prepare_calibration(a.root,a.frames,a.out,a.batch_size)
 elif a.mode=='save':r=save(a.packet,a.response,a.out,a.judge_label,a.raw_dir)
 elif a.mode=='summarize':r=summarize(a.mapping,a.decisions,a.out,a.run_log)
 else:r=compare_passes(a.a,a.b,a.out)
 print(json.dumps(r))
if __name__=='__main__':main()

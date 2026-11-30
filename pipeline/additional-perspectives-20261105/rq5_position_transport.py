#!/usr/bin/env python3
"""Position-scope queues with exact native-pilot cache reuse; no new labels."""
from study_prompts import prompt as _prompt
import argparse
import json
from pathlib import Path
import platform
import random
import secrets

import native_batch_v5 as batch
import rq5_selection_adapter as selection


def binding(question,source,target,rubric,typed_contract):
 return batch.digest(dict(question=question,source=source,target_reference=target,
                          rubric_sha256=batch.digest(rubric),typed_contract_sha256=batch.digest(typed_contract)))


def old_bank(prepared,judge,expected):
 mapping=batch.read(Path(prepared)/('private-map-'+judge+'.json'));bank={};packets={}
 for m in mapping['packets']:
  p=batch.read(Path(prepared)/('public-'+judge)/(m['packet_id']+'.json'))
  batch.require(batch.digest(p)==m['packet_sha256'],'Original prepared packet changed')
  batch.require(p['run_id']==mapping['run_id'],'Original run binding changed')
  source_by_id={s['source_id']:s for s in p['sources']}
  for private in m['sources']:
   if private['analytic']:
    key=private['private_id'];batch.require(key in expected and key not in bank,'Original bank duplicate/unknown request')
    batch.require(expected[key]['issue']==m['issue'],'Original source issue changed')
    bank[key]=dict(text=source_by_id[private['source_id']]['text'],issue=m['issue'])
  packets[m['packet_id']]=(p,m)
 batch.require(set(bank)==set(expected),'Original prepared bank must contain exactly all 480 requests')
 return bank,packets


def collect_cache(decisions,old_packets,frames,bank):
 """Copy only complete native position vectors with exact source/target bindings."""
 analytic=[];controls=[];seen=set();record_hashes={};all_cached=set()
 for path in sorted(Path(decisions).glob('*.json')):
  record=batch.read(path);pid=path.stem
  batch.require(pid in old_packets,'Cache record not from original prepared campaign')
  public,mapping=old_packets[pid];p=record['packet'];r=record['response']
  batch.require(batch.digest(p)==batch.digest(public)==record['packet_sha256'],'Cached packet changed')
  batch.require(json.loads(record['response_raw'])==r,'Cached raw response changed')
  projection=batch.project(p,r);batch.require(projection==record['projection'],'Cached projection changed')
  batch.require(p['rubric']==batch.RUBRIC.read_text() and p['typed_natural_contract']==batch.nat.SUPPLEMENT,'Cache scientific rubric/typed contract differs')
  issue=mapping['issue'];frame=frames[issue];batch.require(p['question']==frame['question'],'Cache question context differs from frozen frame');positions={g['group_id']:{k:g.get(k,'') for k in ['axis','stance','reason']} for g in frame['human_groups'] if g['axis']=='position'}
  bysource={s['source_id']:s for s in p['sources']};byref={t['reference_id']:t for t in p['references']}
  response_sources={s['source_id']:s for s in r['sources']};pairs={}
  for pair in projection['pairs']:pairs.setdefault(pair['source_id'],[]).append(pair)
  for private in mapping['sources']:
   sid=private['source_id'];key=(issue,private['private_id']);batch.require(key not in seen,'Duplicate native cache source');seen.add(key)
   source=bysource[sid]['text'];rows=pairs[sid]
   provenance=dict(original_record_path=str(path),original_record_sha256=selection.sha(path),original_packet_sha256=record['packet_sha256'],
                   original_source_id=sid,original_context_id=r['context_id'],original_judge_label=record['judge_label'],
                   original_native_source_review=response_sources[sid],no_semantic_rejudging=True)
   if private['analytic']:
    batch.require(private['private_id'] in bank and bank[private['private_id']]['text']==source,'Cache source differs from original 480-response bank')
    targets=[]
    for pair in rows:
     gid=mapping['analytic_reference_map'].get(pair['reference_id'])
     if gid not in positions:continue
     target=byref[pair['reference_id']]['target_reference']
     batch.require(target==positions[gid],'Cached target differs from full frozen position frame')
     targets.append(dict(reference_id=gid,selected_view_id=pair['selected_view_id'],original_response=pair['original_response'],derived=pair['derived'],
                         exact_binding_sha256=binding(p['question'],source,target,p['rubric'],p['typed_natural_contract'])))
    batch.require(len(targets)==len(positions) and {t['reference_id'] for t in targets}==set(positions),'Cached source lacks complete position frame; no partial/default cache reuse')
    analytic.append(dict(request_key=private['private_id'],issue=issue,targets=targets,target_count=len(targets),
                         all_target_full=all(t['derived']['full_coverage'] for t in targets),cache_provenance=provenance))
   else:
    idx=int(private['private_id'].split(':')[1]);constructed=batch.synthetic_controls()[idx]
    rid=private['control_reference_id'];target=byref[rid]['target_reference']
    batch.require(source==constructed['text'] and target==constructed['target'],'Control cache requires exact source/target binding')
    pair=next(t for t in rows if t['reference_id']==rid)
    # Preserve the vote without comparing it to the private expected key yet.
    controls.append(dict(issue=issue,control_id=private['private_id'],original_response=pair['original_response'],derived=pair['derived'],
                         exact_binding_sha256=binding(p['question'],source,target,p['rubric'],p['typed_natural_contract']),cache_provenance=provenance))
   all_cached.add(key)
  record_hashes[str(path)]=selection.sha(path)
 return dict(analytic_sources=analytic,ungraded_controls=controls,cached_keys=[list(k) for k in sorted(all_cached)],
             original_record_sha256=record_hashes,interpretation='Exact native cache copies only; no new judgments or control grading.')


def scoped_packets(question,frame,sources,run_id,cached_keys,issue,batch_size=12):
 positions=[g for g in frame if g['axis']=='position'];batch.require(positions,'Complete nonempty position bank required')
 # Reuse established v5 transport construction, then remove exactly cached sources.
 generated,maps=batch.make_batches(question,positions,sources,batch_size,run_id)
 pool=[]
 for p,m in zip(generated,maps):
  byid={s['source_id']:s for s in p['sources']}
  for private in m['sources']:
   if (issue,private['private_id']) not in cached_keys:pool.append((byid[private['source_id']],private))
 if not pool:return [],[]
 random.SystemRandom().shuffle(pool);count=(len(pool)+batch_size-1)//batch_size;width,extra=divmod(len(pool),count)
 out=[];private=[];start=0
 for i in range(count):
  stop=start+width+(i<extra);selected=pool[start:stop];start=stop
  pid=secrets.token_hex(16);p=dict(generated[0]);p.update(packet_id=pid,sources=[s for s,_ in selected],reference_axes=['position'],reference_frame_scope='complete_position_subset')
  p['batch_contract']+=_prompt('additional-perspectives-20261105', 'rq5_position_transport.99.23')
  p['response_template']=dict(p['response_template'],packet_id=pid)
  out.append(p);private.append(dict(packet_id=pid,packet_sha256=batch.digest(p),sources=[s for _,s in selected],
                                  analytic_reference_map=maps[0]['analytic_reference_map'],control_reference_id=maps[0]['control_reference_id'],issue=issue))
 return out,private


def prepare(root,old_prepared,old_decisions_a,old_decisions_b,frames_dir,out,batch_size=12):
 batch.require(platform.system()!='Darwin','Keep native source processing remote')
 batch.provenance();root=Path(root);out=Path(out);batch.require(not out.exists(),'Preserve all earlier prepared versions')
 plan_path=root/'prepared/rq5-calibration-plan.json';plan=batch.read(plan_path);expected=selection.validate_plan(plan)
 frames={issue:batch.read(Path(frames_dir)/(issue+'.json')) for issue in plan['calibration_issues']}
 selection.validate_frames(frames,plan['calibration_issues'])
 banks={};cache={};old={}
 for judge,decisions in [('a',old_decisions_a),('b',old_decisions_b)]:
  banks[judge],old[judge]=old_bank(old_prepared,judge,expected)
  cache[judge]=collect_cache(decisions,old[judge],frames,banks[judge])
 batch.require(banks['a']==banks['b'],'Original independent prepared source banks differ')
 cache_contexts={j:{x['cache_provenance']['original_context_id'] for x in cache[j]['analytic_sources']+cache[j]['ungraded_controls']} for j in ['a','b']}
 batch.require(not cache_contexts['a']&cache_contexts['b'],'Cached independent native passes share a context')
 manifest=dict(schema='rq5-position-scope-transport-v5-compact-v2',reference_axes=['position'],scientific_semantics='unchanged pinned v5 position semantics; considerations excluded, not relabeled',
               original_plan_sha256=selection.sha(plan_path),full_frame_sha256={i:selection.sha(Path(frames_dir)/(i+'.json')) for i in frames},
               original_prepared=str(old_prepared),batch_provenance=batch.provenance(),position_transport_sha256=selection.sha(Path(__file__)),judges={})
 for judge in ['a','b']:
  run=secrets.token_hex(16);mapping=[];cached_keys={tuple(k) for k in cache[judge]['cached_keys']}
  for issue in plan['calibration_issues']:
   sources=[dict(private_id=k,text=v['text']) for k,v in banks[judge].items() if v['issue']==issue]
   packets,maps=scoped_packets(frames[issue]['question'],frames[issue]['human_groups'],sources,run,cached_keys,issue,batch_size)
   for packet in packets:batch.write(out/('public-'+judge)/(packet['packet_id']+'.json'),packet)
   mapping.extend(maps)
  random.SystemRandom().shuffle(mapping)
  batch.write(out/('private-map-'+judge+'.json'),dict(run_id=run,packets=mapping))
  batch.write(out/('private-cache-'+judge+'.json'),dict(run_id=run,**cache[judge]))
  manifest['judges'][judge]=dict(run_id=run,remaining_packets=len(mapping),cached_analytic_sources=len(cache[judge]['analytic_sources']),
                               cached_controls=len(cache[judge]['ungraded_controls']),original_analytic_sources=480,original_controls=20)
 batch.write(out/'private-position-manifest.json',manifest)
 return dict(prepared=True,reference_axes=['position'],judges=manifest['judges'],control_results_not_graded=True,no_native_judges_launched=True)


def finalize(prepared,judge,decisions,run_log,out):
 prepared=Path(prepared);cache=batch.read(prepared/('private-cache-'+judge+'.json'))
 # Underlying summary grades only once ALL remaining assigned packets exist.
 interim=Path(str(out)+'.remaining-pass.json')
 batch.summarize(prepared/('private-map-'+judge+'.json'),decisions,interim,run_log)
 summary=batch.read(interim);batch.require(summary['run_id']==cache['run_id'],'Cache/new pass mismatch')
 summary['reference_axes']=['position'];summary['analytic_sources'].extend(cache['analytic_sources'])
 summary['context_ids']=sorted(set(summary['context_ids'])|{x['cache_provenance']['original_context_id'] for x in cache['analytic_sources']+cache['ungraded_controls']})
 for c in cache['ungraded_controls']:
  expected=selection.CONTROL_KEYS[c['control_id']];observed=c['derived']['full_coverage']
  summary['controls'].append(dict(**c,expected=expected,observed=observed,agrees=expected==observed))
 summary['controls_pass']=all(c['agrees'] for c in summary['controls'])
 summary['position_cache_sha256']=selection.sha(prepared/('private-cache-'+judge+'.json'))
 summary['position_preparation_sha256']=selection.sha(prepared/'private-position-manifest.json')
 summary['interpretation']=_prompt('additional-perspectives-20261105', 'rq5_position_transport.152.27')
 # Validate 480 + complete positions + all 20 controls before any final summary can be selected.
 manifest=batch.read(prepared/'private-position-manifest.json')
 batch.require(len(summary['analytic_sources'])==480 and len({s['request_key'] for s in summary['analytic_sources']})==480,'Cache/remaining analytic source universe incomplete or duplicated')
 batch.require(len(summary['controls'])==20 and len({(c['issue'],c['control_id']) for c in summary['controls']})==20,'Cache/remaining control universe incomplete or duplicated')
 batch.write(out,summary)
 return dict(analytic_sources=480,controls=20,controls_pass=summary['controls_pass'],reference_axes=['position'])


def main():
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
 a=sub.add_parser('prepare')
 for k in ['root','old-prepared','old-decisions-a','old-decisions-b','frames','out']:a.add_argument('--'+k,required=True)
 a.add_argument('--batch-size',type=int,default=12)
 a=sub.add_parser('finalize')
 for k in ['prepared','judge','decisions','run-log','out']:a.add_argument('--'+k,required=True)
 args=p.parse_args()
 if args.mode=='prepare':result=prepare(args.root,args.old_prepared,args.old_decisions_a,args.old_decisions_b,args.frames,args.out,args.batch_size)
 else:
  batch.require(args.judge in ['a','b'],_prompt('additional-perspectives-20261105', 'rq5_position_transport.171.40'))
  result=finalize(args.prepared,args.judge,args.decisions,args.run_log,args.out)
 print(json.dumps(result))
if __name__=='__main__':main()

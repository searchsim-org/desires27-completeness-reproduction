"""Freeze blinded set-level coverage and individual-initial measurements."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');OLD=BASE/'interaction-development-v1';NEW=BASE/'facilitator-replay-v3';DEST=BASE/'five-milestone-measurement-v3'
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def event_id(stage,issue,candidate=None,selector=None,condition=None):return digest({'stage':stage,'issue':issue,'candidate':candidate,'selector':selector,'condition':condition})
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((OLD/'plan.json').read_text());DEST.mkdir(exist_ok=False)
 manifest=json.loads((OLD/'persona-manifest.json').read_text());candidates={c['candidate_id']:c for c in manifest['candidates']}
 refs={};frames=[]
 for issue in plan['allowed_issues']:
  p=BASE.parent/'additional-perspectives-20261105-01/subscription-full/match-packets'/(issue+'.json');o=json.loads(p.read_text())
  refs[issue]={'question':o['question'],'references':[{'id':str(g['index']),'text':g['stance']} for g in o['human_groups'] if g['axis']=='position'],'sha256':sha(p)}
 def source(stage,family,key,replay=False):return {'path':str((OLD if stage=='initial' else NEW)/'outputs'/(stage+'-'+family+'.sqlite')),'key':key}
 for cell in plan['cells']:
  issue=cell['issue'];selector=cell['selector'];order=sorted(cell['candidate_ids'],key=lambda c:digest(['judge-order',issue,c]))
  stages=['initial_pool','update_private','update_ordinary','update_facilitated','final_private','final_ordinary','final_facilitated','final_direct','final_single']
  for stage in stages:
   pointers=[]
   if stage=='initial_pool':pointers=[source('initial',candidates[c]['family'],event_id('initial',issue,c)) for c in order]
   elif stage.startswith('update_'):
    condition=stage.split('_',1)[1];pointers=[source('update',candidates[c]['family'],event_id('update',issue,c,None if condition=='private' else selector,condition),condition=='facilitated') for c in order]
   else:
    condition=stage.split('_',1)[1];pointers=[source('final','qwen',event_id('final',issue,selector=selector,condition=condition),condition=='facilitated')]
   identity={'issue':issue,'selector':selector,'stage':stage};frames.append({'frame_id':digest(identity),'metadata':dict(identity,fold=cell['fold'],kind='primary'),'sources':pointers})
 for issue in sorted(refs):
  for cid,c in sorted(candidates.items()):
   identity={'issue':issue,'candidate':cid,'stage':'individual_initial'}
   frames.append({'frame_id':digest(identity),'metadata':dict(identity,fold=plan['allowed_issues'].index(issue),kind='individual_initial'),'sources':[source('initial',c['family'],event_id('initial',issue,cid))]})
 assert len(frames)==295
 original=json.loads((BASE/'interview-measurement-v1/plan.json').read_text())
 transport=_prompt('five-milestones-20261119', 'prepare_measurement_identity.32.11')
 tasks=[]
 for frame in frames:
  rs=refs[frame['metadata']['issue']]['references']
  for offset in range(0,len(rs),16):tasks.append({'task_id':digest([frame['frame_id'],offset]),'frame_id':frame['frame_id'],'offset':offset,'references':rs[offset:offset+16],'kind':frame['metadata']['kind']})
 # Main contrasts are measured first; initial incidence supplies a secondary mechanism check.
 tasks.sort(key=lambda t:(0 if t['kind']=='primary' else 1,t['task_id']))
 freeze={'version':'set-position-measurement-v1','frames':frames,'tasks':tasks,'references':refs,'rubric':original['rubric'],'transport':transport,
  'judge':'deepseek-flash','chunk_size':16,'max_tokens':4096,'threads':4,'local_budget_usd':2.5,
  'priority':'All 135 fixed primary set frames before 160 individual initial frames. Completion also subject to cumulative DeepSeek $5 cap.',
  'interpretation':'Provisional one-family automated measurements; no natural accuracy or independent judge validation claim.',
  'original_generation_plan_sha256':sha(OLD/'plan.json'),'replay_plan_sha256':sha(NEW/'plan.json'),
  'frame_count':len(frames),'task_count':len(tasks),'new_API_generations':0,
  'code_sha256':{n:sha(BASE/'five-milestones-code'/n) for n in ['prepare_measurement_identity.py','measure_identity.py','analyze_identity.py']}}
 with (DEST/'plan.remote.json').open('x') as f:json.dump(freeze,f,indent=2)
 summary={'primary_frames':135,'individual_initial_frames':160,'tasks':len(tasks),'target_decisions':sum(len(t['references']) for t in tasks),'budget_usd':2.5,'independent_judge_validation':False}
 (DEST/'preparation-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':main()

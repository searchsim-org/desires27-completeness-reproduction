"""Add prespecified diagnostic subsets and logical resource counts; primary unchanged."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sqlite3,statistics
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');DEST=BASE/'five-milestone-measurement-v2';NEW=BASE/'facilitator-replay-v2';OLD=BASE/'interaction-development-v1'
def key(stage,issue,candidate=None,selector=None,condition=None):return hashlib.sha256(json.dumps({'stage':stage,'issue':issue,'candidate':candidate,'selector':selector,'condition':condition},sort_keys=True).encode()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID');report=json.loads((DEST/'aggregate-report.json').read_text());plan=json.loads((NEW/'plan.json').read_text());manifest=json.loads((NEW/'persona-manifest.json').read_text());families={c['candidate_id']:c['family'] for c in manifest['candidates']}
 def load(root,stage,family):
  db=sqlite3.connect('file:'+str(root/'outputs'/(stage+'-'+family+'.sqlite'))+'?mode=ro',uri=True);rs={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};db.close();return rs
 initial={**load(OLD,'initial','qwen'),**load(OLD,'initial','mistral')};updates={**load(NEW,'update','qwen'),**load(NEW,'update','mistral')};final=load(NEW,'final','qwen');fac=load(NEW,'facilitator','qwen')
 audit=json.loads((BASE/'facilitator-replay-v1/premise-audit-summary.json').read_text())
 flagged={r['cell_index'] for r in audit.get('flagged_request_indices',[])};metadata={};resources=[]
 for ci,c in enumerate(plan['cells']):
  starts=[initial[key('initial',c['issue'],cid)] for cid in c['candidate_ids']]
  for condition in ['private','ordinary','facilitated','direct','single']:
   f=final[key('final',c['issue'],selector=c['selector'],condition=condition)];calls=[f];update_caps=0
   if condition!='single':calls+=starts
   if condition in ['private','ordinary','facilitated']:
    us=[updates[key('update',c['issue'],cid,None if condition=='private' else c['selector'],condition)] for cid in c['candidate_ids']];calls+=us;update_caps=sum(r['at_cap'] for r in us)
   if condition=='facilitated':calls.append(fac[key('facilitator',c['issue'],selector=c['selector'])])
   row={'fold':c['fold'],'selector':c['selector'],'condition':condition,'final_at_cap':f['at_cap'],'update_outputs_at_cap':update_caps,
    'facilitator_premise_flagged':ci in flagged,'logical_calls':len(calls),'input_tokens':sum(r['input_tokens'] for r in calls),'output_tokens':sum(r['output_tokens'] for r in calls),'generation_seconds':sum(r['seconds'] for r in calls)}
   metadata[c['fold'],c['selector'],condition]=row;resources.append(row)
 sensitivities=[]
 for item in report['comparisons']:
  if item['comparison'] not in ['final_facilitated_minus_final_ordinary','final_facilitated_minus_final_private','final_ordinary_minus_final_private']:continue
  aa,bb=item['comparison'].split('_minus_');a=aa.removeprefix('final_');b=bb.removeprefix('final_')
  for rule in ['no_final_cap','no_update_or_final_cap','no_flagged_facilitator_premise']:
   selected=[]
   for row in item['folds']:
    x=metadata[row['fold'],item['selector'],a];y=metadata[row['fold'],item['selector'],b]
    keep=(not x['final_at_cap'] and not y['final_at_cap']) if rule=='no_final_cap' else (not x['final_at_cap'] and not y['final_at_cap'] and x['update_outputs_at_cap']==y['update_outputs_at_cap']==0) if rule=='no_update_or_final_cap' else (not x['facilitator_premise_flagged'] if 'facilitated' in [a,b] else True)
    if keep:selected.append(row)
   sensitivities.append({'comparison':item['comparison'],'selector':item['selector'],'diagnostic_subset':rule,'issues_retained':len(selected),'mean_lower_pp':statistics.mean(r['lower_pp'] for r in selected) if selected else None,'mean_upper_pp':statistics.mean(r['upper_pp'] for r in selected) if selected else None})
 output={'resources':resources,'sensitivity_subsets':sensitivities,'facilitator_premise_audit':audit,
  'interpretation':['All cases remain in primary comparisons. Diagnostic subset results are not new primary tests.','Premise flags are an automated Sonnet audit; clean subset is not human validation.','Resource sums are logical per-method deployment use, not physical bank cost or dollars.','GPU hardware is matched across replayed update/final conditions; common initial answers come from the preserved original bank.']}
 (DEST/'sensitivity-and-resources.json').write_text(json.dumps(output,indent=2));print(json.dumps({'resource_cells':len(resources),'diagnostic_subsets':len(sensitivities)}))
if __name__=='__main__':main()

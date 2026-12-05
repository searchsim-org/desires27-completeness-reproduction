"""Account for selecting discarded candidates; no new inference or outcome selection."""
from study_prompts import prompt as _prompt
import json,os,pathlib,sqlite3
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'five-milestone-measurement-v3'
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((BASE/'facilitator-replay-v3/plan.json').read_text());resources=json.loads((ROOT/'sensitivity-and-resources.json').read_text())['resources'];interviews=[]
 for family in ['qwen','mistral']:
  db=sqlite3.connect('file:'+str(BASE/'interviews-v1'/family/'generations.sqlite')+'?mode=ro',uri=True);interviews.extend(json.loads(v) for _,v in db.execute('select request_key,payload from events'));db.close()
 assert len(interviews)==160
 annotation=json.loads((BASE/'interview-measurement-v1/packets.remote.json').read_text());packet_issue={p['packet_id']:p['private']['issue'] for p in annotation}
 ledger=json.loads((BASE.parent/'frontier-followup-20261117/pilot-budget.json').read_text());annotation_calls=[]
 for entry in ledger['calls'].values():
  if entry['status']!='completed' or not entry['tag'].startswith('interview:measure-v1:'):continue
  _,_,pid,judge=entry['tag'].split(':')
  if judge=='deepseek-flash':annotation_calls.append({'issue':packet_issue[pid],'cost_upper_usd':entry['cost_upper_usd']})
 rows=[]
 for c in plan['cells']:
  train=set(c['selection_training_issues']);cal=[r for r in interviews if r['issue'] in train] if c['selector']!='random' else [];assert len(cal) in [0,128]
  ann=[r for r in annotation_calls if r['issue'] in train] if cal else []
  screening={'calls':len(cal),'input_tokens':sum(r['input_tokens'] for r in cal),'output_tokens':sum(r['output_tokens'] for r in cal),'generation_seconds':sum(r['elapsed_seconds'] for r in cal),'paid_annotation_calls':len(ann),'paid_annotation_cost_upper_usd':sum(r['cost_upper_usd'] for r in ann)}
  for r in resources:
   if r['fold']!=c['fold'] or r['selector']!=c['selector']:continue
   rows.append({'fold':c['fold'],'selector':c['selector'],'condition':r['condition'],'screening':screening,
    'deployment':{k:r[k] for k in ['logical_calls','input_tokens','output_tokens','generation_seconds']},
    'amortized_generation_tokens_per_topic':[{'topics':n,'input_tokens':r['input_tokens']+screening['input_tokens']/n,'output_tokens':r['output_tokens']+screening['output_tokens']/n} for n in [1,5,20,55]]})
 (ROOT/'screening-and-deployment-costs.json').write_text(json.dumps({'rows':rows,'physical_interview_bank_responses':160,'logical_training_interviews_per_selected_roster':128,'allocation':_prompt('five-milestones-20261119', 'screening_costs.25.188'),'limits':['Generation seconds exclude model loading and annotation service time.','Amortization is a resource scenario, not a coverage prediction or unseen-topic result.','Judging/ref-construction research costs are separate from deployment inference.','Tokens across model families are not equal FLOPs or dollars.']},indent=2));print(json.dumps({'resource_cells':len(rows),'screening_charged':True}))
if __name__=='__main__':main()

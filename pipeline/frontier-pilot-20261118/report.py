"""Aggregate-only export: no prompts, texts, quotes, or reference content."""
import pathlib,json,collections
from run import ROOT,MODELS,write
cases=json.loads((ROOT/'pilot-cases.json').read_text())
rows=[];engineering=[];comparison=[]
stages=['initial','final_private','final_ordinary','final_preserve','final_direct','final_single']
for ordinal,c in enumerate(cases):
 for model in MODELS:
  p=ROOT/'generations'/(c['id']+'-'+model+'.json')
  if not p.exists():continue
  gen=json.loads(p.read_text());n=len(c['references'])
  allcalls=sum(gen['sets'].values(),[])+list(gen['finals'].values())
  engineering.append({'case_index':ordinal,'dataset':c['dataset'],'model':model,'physical_calls':len(allcalls),'empty_outputs':sum(not r['text'].strip() for r in allcalls),'at_token_limit':sum(r['stop'] in ['length','max_tokens'] for r in allcalls),'agent_word_allowance_exceeded':sum(len(r['text'].split())>120 for rs in gen['sets'].values() for r in rs),'final_word_allowance_exceeded':sum(len(r['text'].split())>600 for r in gen['finals'].values()),'physical_generation_cost_upper_usd':sum(r['cost_upper_usd'] for r in allcalls)})
  for judge in ['deepseek-flash','claude-sonnet-5-5','claude-fable-5-2','primary_both']:
   covered={}
   for stage in stages:
    judges=['deepseek-flash','claude-sonnet-5-5'] if judge=='primary_both' else [judge]
    sets=[]
    for j in judges:
     q=ROOT/'measurements'/(c['id']+'-'+model+'-'+stage+'-'+j+'.json')
     if not q.exists():break
     records=json.loads(q.read_text())['decisions'];sets.append({x['id'] for x in records if x['status']=='full'})
    if len(sets)!=len(judges):continue
    covered[stage]=set.intersection(*sets)
   if 'initial' not in covered:continue
   initial=covered['initial']
   for stage,full in covered.items():
    cost=None;logical_calls=None
    if stage.startswith('final_'):
     method=stage.removeprefix('final_')
     calls=[gen['finals'][method]]
     if method!='single':calls+=gen['sets']['initial']
     if method in ['private','ordinary','preserve']:calls+=gen['sets'][method]
     cost=sum(r['cost_upper_usd'] for r in calls);logical_calls=len(calls)
    output=gen['sets']['initial'] if stage=='initial' else [gen['finals'][stage.removeprefix('final_')]]
    rows.append({'case_index':ordinal,'dataset':c['dataset'],'model':model,'judge':judge,'stage':stage,'reference_count':n,'covered':len(full),'recall':len(full)/n,'gained_from_initial':len(full-initial),'lost_from_initial':len(initial-full),'retained_from_initial':len(full&initial),'generation_cost_upper_usd':cost,'logical_generation_calls':logical_calls,'output_words':sum(len(x['text'].split()) for x in output),'output_tokens_including_thinking':sum(x['usage'].get('output_tokens',x['usage'].get('completion_tokens',0)) for x in output)})
   for a,b in [('final_ordinary','final_private'),('final_preserve','final_private'),('final_preserve','final_ordinary'),('final_preserve','final_direct'),('final_preserve','final_single')]:
    if a in covered and b in covered:
     comparison.append({'case_index':ordinal,'dataset':c['dataset'],'model':model,'judge':judge,'a':a,'b':b,'delta_pp':100*(len(covered[a])-len(covered[b]))/n,'a_only':len(covered[a]-covered[b]),'b_only':len(covered[b]-covered[a])})
s=json.loads((ROOT/'pilot-budget.json').read_text())
report={'date':'2026-11-18','generation_blocks_complete':len(engineering),'generation_blocks_expected':16,'assessment_files':len(list((ROOT/'measurements').glob('*.json'))),'primary_assessment_files_expected':288,'budgeted_fable_selected_assessments':48,'prior_fable_assessments_retained':True,'costs':{p:s['providers'][p] for p in ['anthropic','deepseek']},'engineering':engineering,'coverage_rows':rows,'comparisons':comparison,'interpretation':['Diagnostic new measurement instrument, not validated population estimates.','Primary judges failed synthetic reporting-versus-endorsement cases; their both-full scores may undercount represented views.','Fable audit was added after synthetic failures, before natural coverage results were inspected; it does not replace the frozen primary.','Fable audit narrowed on observed cost to initial/private/preserving stages; one interrupted request remains conservatively reserved and is not retried.','One repetition; two questions per dataset; no significance or universal model ranking.','WildSCOPE summaries and Overton positions differ in granularity; never pool their absolute recalls.','Private/ordinary/preserve share initial outputs and logical calls; dollar and token expenditure differ. Direct and single use fewer calls; their final requested allowance is matched.']}
write(ROOT/'milestone-report.json',report)
print(json.dumps({'generation_blocks_complete':len(engineering),'assessment_files':report['assessment_files'],'coverage_rows':len(rows),'comparison_rows':len(comparison)}))

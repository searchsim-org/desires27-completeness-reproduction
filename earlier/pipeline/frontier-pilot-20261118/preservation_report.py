"""Remote fixed comparisons with explicit missing-label bounds; no API calls."""
import collections,datetime,hashlib,json,os,pathlib,re,statistics
from run import ROOT,MODELS

JUDGES=['deepseek-flash','claude-sonnet-5-5','claude-fable-5-2']
STAGES=['initial','private','ordinary','preserve','final_private','final_ordinary','final_preserve','final_direct','final_single']
PAIRS=[('final_preserve','final_private'),('final_preserve','final_ordinary'),('final_preserve','final_direct'),('final_preserve','final_single'),('final_ordinary','final_private'),('preserve','private'),('preserve','ordinary')]

def intact(text):
    marker=re.search(r'"decisions"\s*:\s*\[',text)
    if not marker:return []
    cursor=marker.end();decoder=json.JSONDecoder();rows=[]
    while cursor<len(text):
        while cursor<len(text) and text[cursor] in ' \t\n\r,':cursor+=1
        if cursor==len(text) or text[cursor]==']':break
        try:row,cursor=decoder.raw_decode(text,cursor)
        except ValueError:break
        if not isinstance(row,dict):break
        rows.append(row)
    return rows

def decode(rows,expected,witnesses):
    grouped=collections.defaultdict(list)
    for row in rows:
        rid=row.get('id');status=row.get('status')
        if rid not in expected or status not in ['full','partial','absent','unclear']:continue
        if status=='full' and (row.get('output_id') not in witnesses or not isinstance(row.get('quote'),str) or not row['quote'] or row['quote'] not in witnesses[row['output_id']]):continue
        grouped[rid].append(row)
    valid={rid:rs[0] for rid,rs in grouped.items() if all(r==rs[0] for r in rs)}
    full={rid for rid,r in valid.items() if r['status']=='full'}
    unclear={rid for rid,r in valid.items() if r['status']=='unclear'}
    missing=expected-set(valid)
    return {'lower':full,'upper':full|missing,'unclear':unclear,'missing':missing,'known':set(valid)}

def main():
    assert os.environ.get('SLURM_JOB_ID')
    dest=ROOT/'preservation-analysis-20261118';dest.mkdir(exist_ok=True)
    cases=json.loads((ROOT/'pilot-cases.json').read_text())
    ledger=json.loads((ROOT/'pilot-budget.json').read_text())
    requests={v['tag']:(key,v) for key,v in ledger['calls'].items() if v['tag'].startswith('judge:')}
    frames=[];comparisons=[];flows=[];unit_ledger=[]
    for ci,case in enumerate(cases):
      expected={r['id'] for r in case['references']};n=len(expected)
      for model in MODELS:
        gen=json.loads((ROOT/'generations'/(case['id']+'-'+model+'.json')).read_text());sets={}
        def spend(stage):
            if stage=='initial':calls=gen['sets']['initial']
            elif stage in ['private','ordinary','preserve']:calls=gen['sets']['initial']+gen['sets'][stage]
            else:
                method=stage.removeprefix('final_');calls=[gen['finals'][method]]
                if method!='single':calls+=gen['sets']['initial']
                if method in ['private','ordinary','preserve']:calls+=gen['sets'][method]
            return {'logical_calls':len(calls),'cost_upper_usd':sum(r['cost_upper_usd'] for r in calls),
                'input_tokens':sum(r['usage'].get('input_tokens',r['usage'].get('prompt_tokens',0)) for r in calls),
                'output_tokens_including_thinking':sum(r['usage'].get('output_tokens',r['usage'].get('completion_tokens',0)) for r in calls)}
        for stage in STAGES:
          outputs=[gen['finals'][stage.removeprefix('final_')]] if stage.startswith('final_') else gen['sets'][stage]
          witnesses={str(i):r['text'] for i,r in enumerate(outputs)}
          for judge in JUDGES:
            tag='judge:'+case['id']+':'+model+':'+stage+':'+judge
            canonical=ROOT/'measurements'/(case['id']+'-'+model+'-'+stage+'-'+judge+'.json')
            rows=[];origin='not_requested';rawhash=None
            if canonical.exists():rows=json.loads(canonical.read_text())['decisions'];origin='canonical'
            elif tag in requests:
                key,entry=requests[tag];origin=entry['status']
                rawpath=ROOT/'calls'/(key+'.json')
                if entry['status']=='completed' and rawpath.exists():
                    rawhash=hashlib.sha256(rawpath.read_bytes()).hexdigest()
                    rows=intact(json.loads(rawpath.read_text())['text']);origin='intact_raw_decisions'
            s=decode(rows,expected,witnesses);s['origin']=origin;sets[judge,stage]=s
            frames.append({'case_index':ci,'dataset':case['dataset'],'model':model,'judge':judge,'stage':stage,'references':n,
              'origin':origin,'full':len(s['lower']),'missing':len(s['missing']),'unclear':len(s['unclear']),'raw_sha256':rawhash})
            unit_ledger.append({'case_id':case['id'],'model':model,'judge':judge,'stage':stage,
                **{k:sorted(s[k]) for k in ['lower','upper','missing','unclear']},'origin':origin})
          a=sets[JUDGES[0],stage];b=sets[JUDGES[1],stage]
          sets['primary_both',stage]={'lower':a['lower']&b['lower'],'upper':a['upper']&b['upper'],
            'missing':(a['upper']&b['upper'])-(a['lower']&b['lower']),
            'unclear':a['unclear']|b['unclear'],'origin':'derived_primary_intersection'}
        for judge in JUDGES+['primary_both']:
          for sa,sb in PAIRS:
            if judge=='claude-fable-5-2' and (sa,sb)!=('final_preserve','final_private'):continue
            a=sets[judge,sa];b=sets[judge,sb]
            low=100*(len(a['lower'])-len(b['upper']))/n;high=100*(len(a['upper'])-len(b['lower']))/n
            comparisons.append({'case_index':ci,'dataset':case['dataset'],'model':model,'judge':judge,'a':sa,'b':sb,
              'references':n,'delta_lower_pp':low,'delta_upper_pp':high,'complete_strict_contrast':low==high,
              'a_full':len(a['lower']),'b_full':len(b['lower']),'a_missing':len(a['missing']),'b_missing':len(b['missing']),
              'a_unclear':len(a['unclear']),'b_unclear':len(b['unclear']),'a_expenditure':spend(sa),'b_expenditure':spend(sb)})
          for stage in ['private','ordinary','preserve','final_private','final_ordinary','final_preserve']:
            if judge=='claude-fable-5-2' and stage not in ['final_private','final_preserve']:continue
            a=sets[judge,stage];i=sets[judge,'initial']
            row={'case_index':ci,'dataset':case['dataset'],'model':model,'judge':judge,'stage':stage,'references':n}
            for name,lo,hi in [('gained',a['lower']-i['upper'],a['upper']-i['lower']),('lost',i['lower']-a['upper'],i['upper']-a['lower']),('retained',i['lower']&a['lower'],i['upper']&a['upper'])]:
                row[name+'_lower']=len(lo);row[name+'_upper']=len(hi)
            if stage.startswith('final_') and judge!='claude-fable-5-2':
                p=sets[judge,stage.removeprefix('final_')]
                row.update(synthesis_lost_lower=len(p['lower']-a['upper']),synthesis_lost_upper=len(p['upper']-a['lower']),synthesis_added_lower=len(a['lower']-p['upper']),synthesis_added_upper=len(a['upper']-p['lower']))
            flows.append(row)
    summary=[]
    for dataset in sorted({r['dataset'] for r in comparisons}):
      for judge in JUDGES+['primary_both']:
       for sa,sb in PAIRS:
        rows=[r for r in comparisons if r['dataset']==dataset and r['judge']==judge and r['a']==sa and r['b']==sb]
        if not rows:continue
        # Four fixed model blocks per question; questions receive equal weight.
        issue_rows=[]
        for ci in sorted({r['case_index'] for r in rows}):
            rs=[r for r in rows if r['case_index']==ci]
            issue_rows.append({'case_index':ci,'lower_pp':statistics.mean(r['delta_lower_pp'] for r in rs),'upper_pp':statistics.mean(r['delta_upper_pp'] for r in rs)})
        summary.append({'dataset':dataset,'judge':judge,'a':sa,'b':sb,'blocks':len(rows),
          'complete_contrasts':sum(r['complete_strict_contrast'] for r in rows),'positive_beyond_missing_bounds':sum(r['delta_lower_pp']>0 for r in rows),
          'negative_beyond_missing_bounds':sum(r['delta_upper_pp']<0 for r in rows),
          'mean_lower_pp':statistics.mean(r['lower_pp'] for r in issue_rows),'mean_upper_pp':statistics.mean(r['upper_pp'] for r in issue_rows),'by_question':issue_rows})
    report={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'frames':frames,'comparisons':comparisons,'flows':flows,'summary':summary,
      'providers':ledger['providers'],'interpretation':['Missing-label intervals are not confidence intervals or bounds on semantic truth.','Strict full matching; partial and unclear receive no coverage credit.','Original primary judges and Fable audit reported separately; no judge selected by favorable outcome.','Two questions per dataset, one repetition; models and agents are dependent observations.','No pooled absolute coverage across the differently constructed datasets.','Equal requested allowances do not imply matched actual tokens or dollar expenditure.','Fixed 16 blocks retained in summaries even when incomplete.'],
      'code_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
    (dest/'remote-unit-decisions.json').write_text(json.dumps(unit_ledger))
    (dest/'aggregate-report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({'frames_with_labels':sum(r['missing']<r['references'] for r in frames),'comparisons':len(comparisons),'complete_strict_contrasts':sum(r['complete_strict_contrast'] for r in comparisons)}))

if __name__=='__main__':main()

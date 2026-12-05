"""Only confirmed capped Anthropic records: same rubric, schema-constrained envelope."""
from study_prompts import prompt as _prompt
import collections,fcntl,hashlib,json,os,pathlib,sys,time,urllib.request
import run
OUT=run.OUT;DEST=OUT/'format-recovery-v1';CAP=.095


def call(body,ident,budget):
    held=run.provider.reserve(body,'claude-sonnet-5-5')
    if budget['spent']+held>CAP:return None
    key=run.digest(['graded-format-recovery-v1',ident,body]);lp=run.API/'pilot-budget.json'
    with (run.API/'provider-budget.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);ledger=json.loads(lp.read_text());assert key not in ledger['calls'];account=ledger['providers']['anthropic'];assert account['charged_or_reserved']+held<=account['cap']
        account['charged_or_reserved']+=held;ledger['calls'][key]={'status':'reserved','reserve_usd':held,'tag':'graded-format-recovery-v1:'+ident,'model':'claude-sonnet-5-5'};run.save(lp,ledger)
    budget['spent']+=held;budget['requests'][key]={'state':'reserved','amount':held};run.save(DEST/'budget.json',budget)
    token=next(x.split('=',1)[1].strip() for x in pathlib.Path('__COMPLETENESS_CREDENTIAL_DIR__/anthropic.env').read_text().splitlines() if x.startswith('ANTHROPIC_API_KEY='))
    try:
        req=urllib.request.Request('https://api.anthropic.com/v1/messages',data=json.dumps(body).encode(),headers={'content-type':'application/json','x-api-key':token,'anthropic-version':'2023-06-01'})
        with urllib.request.urlopen(req,timeout=180) as response:raw=json.load(response)
        usage=raw['usage'];cost=(usage.get('input_tokens',0)*2+usage.get('output_tokens',0)*10)/1e6;assert cost<=held
        text='\n'.join(x['text'] for x in raw.get('content',[]) if x.get('type')=='text');result={'text':text,'stop':raw.get('stop_reason'),'cost':cost,'state':'measured','raw':raw}
        run.save(DEST/'raw.remote'/(key+'.json'),result)
        with (run.API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);ledger=json.loads(lp.read_text());ledger['providers']['anthropic']['charged_or_reserved']+=cost-held;ledger['calls'][key].update(status='completed',cost_upper_usd=cost);run.save(lp,ledger)
        budget['spent']+=cost-held;budget['requests'][key]={'state':'completed','amount':cost};run.save(DEST/'budget.json',budget);return result
    except Exception as e:
        budget['requests'][key]['error_type']=type(e).__name__;run.save(DEST/'budget.json',budget);return None


def main():
    assert os.environ.get('SLURM_JOB_ID') and not DEST.exists();DEST.mkdir();(DEST/'raw.remote').mkdir()
    p=json.loads((OUT/'plan.remote.json').read_text());maps=json.loads((OUT/'maps.remote.json').read_text());ma=json.loads((OUT/'map-audits.remote.json').read_text());m=json.loads((OUT/'measurement.remote.json').read_text());controls=json.loads((OUT/'controls.json').read_text());refs={r['id']:r for r in p['references']};jobs=[]
    boolean_schema={'type':'object','properties':{k:{'type':'boolean'} for k in ['faithful','complete','binding','optional_safe','unclear']},'required':['faithful','complete','binding','optional_safe','unclear'],'additionalProperties':False}
    grade_schema={'type':'object','properties':{'v':{'type':'string','enum':['F','P','A','U']},'r':{'type':'array','items':{'type':'array','items':{'anyOf':[{'type':'integer'},{'type':'string','enum':['E','P','M','C','U']}]}}},'w':{'anyOf':[{'type':'null'},{'type':'array','items':{'type':'integer'}}]}},'required':['v','r','w'],'additionalProperties':False}
    def add(kind,ident,prompt,schema,metadata):
        path=OUT/'raw.remote'/('a-'+ident+'.json')
        if not path.exists():return
        raw=json.loads(path.read_text())
        if raw.get('stop')!='max_tokens':return
        body={'model':'claude-sonnet-5-5','max_tokens':512,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low','format':{'type':'json_schema','schema':schema}}}
        jobs.append({'kind':kind,'id':ident,'body':body,'metadata':metadata,'old_stop':'max_tokens'})
    for mid,a in ma.items():
        r=refs[mid];q=run.req('map-audit',mid,run.rubric.AUDIT+'\n'+json.dumps({'question':r['question'],'reference':r['reference'],'map':maps[mid].get('map')}),128);add('map',q['id'],q['prompt'],boolean_schema,{'mid':mid})
    for c in p['controls']:
        mm={'required':[{'t':c['reference']}],'optional':[],'unclear':False};q=run.req('control',c['id'],run.grade_prompt(c,c,mm),256);add('control',q['id'],q['prompt'],grade_schema,{'control':c})
    for t in p['tasks']:
        if t['id'] not in m['sonnet'] or not maps[t['map_id']]['valid']:continue
        q=run.req('grade',t['id'],run.grade_prompt(refs[t['map_id']],t,maps[t['map_id']]['map']),256);add('grade',q['id'],q['prompt'],grade_schema,{'task':t})
    run.save(DEST/'freeze.json',{'cap':CAP,'eligibility':'Confirmed max_tokens only. No completed semantic judgments repeated. Same prompt and criterion; JSON-schema envelope and512token allowance.','jobs_sha256':run.digest(jobs),'counts':dict(collections.Counter(j['kind'] for j in jobs)),'provider_caps':{'deepseek':11,'anthropic':51}})
    budget={'spent':0.,'requests':{}};results=[]
    for j in jobs:
        raw=call(j['body'],j['id'],budget);result={'kind':j['kind'],'attempted':raw is not None,'recovered':False}
        if raw is not None and run.raw_ok(raw):
            if j['kind']=='map':
                try:
                    z=run.rubric.obj(raw['text']);assert all(type(z[k]) is bool for k in ['faithful','complete','binding','optional_safe','unclear']);valid=all(z[k] for k in ['faithful','complete','binding','optional_safe']) and not z['unclear'];ma[j['metadata']['mid']].update(valid=valid,audit=z,format_recovered=True);result['recovered']=True
                except (ValueError,TypeError,KeyError,AssertionError):pass
            else:
                t=j['metadata'].get('task') or j['metadata']['control'];n=len(maps[t['map_id']]['map']['required']) if 'map_id' in t else 1;d=run.rubric.grade_result(raw['text'],t['source'],n)
                if d['valid']:
                    if j['kind']=='grade':m['sonnet'][t['id']]=dict(d,format_recovered=True)
                    else:
                        c=next(c for c in controls if c['name']==t['name'] and c['judge']=='sonnet');c.update(observed=d['grade'],pass_=d['grade']==c['expected']);c['pass']=c.pop('pass_');c['critical_false_full']=d['grade']=='F' and c['expected']!='F'
                    result['recovered']=True
        results.append(result);run.save(DEST/'recovery-summary.json',{'results':results,'spent':budget['spent']})
    for name in ['plan.remote.json','maps.remote.json','allocation.json']:(DEST/name).symlink_to(OUT/name)
    # Analysis consumes the immutable parent freeze; recovery has its own separately named freeze.
    (DEST/'recovery-freeze.json').write_text((DEST/'freeze.json').read_text());(DEST/'freeze.json').unlink();(DEST/'freeze.json').symlink_to(OUT/'freeze.json')
    run.save(DEST/'measurement.remote.json',m);run.save(DEST/'map-audits.remote.json',ma);run.save(DEST/'controls.json',controls)
    s=json.loads((OUT/'summary.json').read_text());s.update(controls_passed=sum(c['pass'] for c in controls),map_audits_passed=sum(a['valid'] for a in ma.values()),anthropic_spent=s['anthropic_spent']+budget['spent'],format_recovery_spent=budget['spent']);run.save(DEST/'summary.json',s)
    import analyze_results
    analyze_results.OUT=DEST;analyze_results.main()
    # Shared usable-reference diagnostic was specified before any RQ directions were inspected.
    report=json.loads((DEST/'report.json').read_text());valid_by_fold={fold:{r['reference_id'] for r in p['references'] if r['fold']==fold and maps[r['id']]['valid'] and not maps[r['id']]['unresolved'] and (r['id'] not in ma or ma[r['id']]['valid'])} for fold in range(5)}
    conditional=[]
    # Recompute linear contrasts on identical reference subsets, keeping source-level uncertainty.
    bycell={(t['fold'],t['reference_id'],t['selector'],t['condition']):t['id'] for t in p['tasks']};sets={}
    for t in p['tasks']:
        g=m['deepseek'][t['id']]['grade'];vv={g} if g!='U' else {'F','P','A'}
        if t['id'] in m['sonnet']:
            v=m['sonnet'][t['id']]['grade'];vv={'F','P','A'} if g=='U' or v=='U' else {g,v}
        sets[t['id']]=vv
    import statistics
    for metric in ['full','substantive']:
        for comparator in ['top_individual','random']:
            for contrast in ['ordinary','private','interaction']:
                rows=[]
                for fold,rr in valid_by_fold.items():
                    assert rr;vs=[]
                    for rid in rr:
                        terms=[(bycell[fold,rid,'complementary','ordinary' if contrast=='interaction' else contrast],1),(bycell[fold,rid,comparator,'ordinary' if contrast=='interaction' else contrast],-1)]
                        if contrast=='interaction':terms += [(bycell[fold,rid,'complementary','private'],-1),(bycell[fold,rid,comparator,'private'],1)]
                        vs.append(analyze_results.linear_bounds(sets,terms,metric))
                    rows.append({'fold':fold,'references':len(rr),'lower_pp':100*statistics.mean(x[0] for x in vs),'upper_pp':100*statistics.mean(x[1] for x in vs)})
                conditional.append({'metric':metric,'comparator':comparator,'contrast':contrast,'lower_pp':statistics.mean(x['lower_pp'] for x in rows),'upper_pp':statistics.mean(x['upper_pp'] for x in rows),'folds':rows})
    run.save(DEST/'conditional-report.json',{'comparisons':conditional,'reference_counts':{str(k):len(v) for k,v in valid_by_fold.items()},'interpretation':_prompt('graded-matching-20261120', 'recover_format.95.156')})
    print(json.dumps({'eligible_recoveries':len(jobs),'recovered':sum(x['recovered'] for x in results),'spent':budget['spent'],'conditional_reference_counts':{str(k):len(v) for k,v in valid_by_fold.items()}}))


if __name__=='__main__':main()

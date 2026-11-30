"""Blinded hosted-Codex packets and remote-only grade persistence.

No Anthropic/DeepSeek API calls. Public read pages contain raw research data and
therefore transit the tool bridge into hosted model context; no case files are
downloaded locally. Blinding is procedural, not an access-control boundary.
"""
from study_prompts import prompt as _prompt
import argparse,base64,collections,fcntl,hashlib,json,os,pathlib,random,re,statistics,sys,time

BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
DIRECT=BASE/'parallel-rq-closure-v1/direct-synthesis-v1'
ROOT=BASE/'parallel-rq-closure-v1/hosted-blind-review-v1'
PUBLIC=ROOT/'public';PRIVATE=ROOT/'private';RESULTS=PRIVATE/'responses'
GRADED=BASE/'graded-matching-v1';FINAL=GRADED/'literal-completion-v1/positive-class-audit-v1'


def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write_new(path,value):
    with path.open('x') as f:json.dump(value,f,indent=2)
def load_rubric():
    sys.path.insert(0,str(BASE/'graded-matching-code-v1'));import rubric;return rubric


def opaque(kind,key):return digest(['hosted-blind-v1',202611201400,kind,key])[:24]


def attempt(operation,sid,reviewer,encoded,page=None,page_size=None):
    """Append-only, including malformed payloads; never overwrite a proposal."""
    root=PRIVATE/'attempts';root.mkdir(exist_ok=True);ident=str(time.time_ns())+'-'+digest([operation,sid,reviewer,encoded])[:12]
    write_new(root/(ident+'.json'),{'operation':operation,'shard_id':sid,'reviewer_id':reviewer,'page':page,'page_size':page_size,'response_b64':encoded,'received_time':time.time(),'format_validated':False})
    return ident


def semantic_signature(row):
    vv={'FULL':'F','PARTIAL':'P','ABSENT':'A','UNCLEAR':'U'};v=vv.get(str(row.get('v','')).upper(),row.get('v'))
    aliases={'EXPRESSED':'E','PARTIAL':'P','MISSING':'M','CONTRADICTED':'C','UNCLEAR':'U'}
    states=[]
    for rr in row.get('r',[]):
        if isinstance(rr,list) and len(rr)==2:states.append(aliases.get(str(rr[1]).upper(),rr[1]))
    return {'v':v,'requirement_states':states}


def retain_proposal(cid,row):
    root=RESULTS/'proposals';root.mkdir(exist_ok=True);fp=root/(cid+'.json')
    if not fp.exists():
        try:write_new(fp,{'case_id':cid,'first_proposal':row,'semantic_signature':semantic_signature(row),'received_time':time.time()})
        except FileExistsError:pass
    old=json.loads(fp.read_text());new=semantic_signature(row)
    return new['v']=='U' or old['semantic_signature']==new


def partition(case_ids,nshards=28):
    order=sorted(case_ids);random.Random(202611201402).shuffle(order);shards=[];base,remainder=divmod(len(order),nshards);start=0
    for i in range(nshards):
        n=base+int(i<remainder);shards.append({'id':opaque('shard',i),'case_ids':order[start:start+n]});start+=n
    return shards


def prepare():
    assert os.environ.get('SLURM_JOB_ID') and not ROOT.exists();PUBLIC.mkdir(parents=True);RESULTS.mkdir(parents=True)
    rubric=load_rubric();manifest_path=DIRECT/'audit-manifest.remote.json';manifest=json.loads(manifest_path.read_text());maps_path=pathlib.Path(manifest['maps_path']);assert sha(maps_path)==manifest['maps_sha256'];assert hashlib.sha256(rubric.GRADE.encode()).hexdigest()==manifest['grade_rubric_sha256']
    assert len(manifest['tasks'])==837 and len(manifest['references'])==279
    maps=json.loads(maps_path.read_text());refs={r['id']:r for r in manifest['references']};prior=json.loads((FINAL/'measurement.remote.json').read_text());direct=json.loads((DIRECT/'measurement.remote.json').read_text());primary=dict(prior['deepseek']);primary.update(direct)
    metadata={};public_cases={};units=collections.defaultdict(list)
    for t in manifest['tasks']:
        r=refs[t['map_id']];mm=maps[t['map_id']]['map'];cid=opaque('case',t['id'])
        assert cid not in public_cases
        public_cases[cid]={'id':cid,'question':r['question'],'reference':r['reference'],'requirements':dict(enumerate(x['t'] for x in mm['required'])),'source_blocks':dict(enumerate(t['source'].splitlines(keepends=True) or ['']))}
        metadata[cid]={'kind':'natural','task_id':t['id'],'map_id':t['map_id'],'fold':t['fold'],'reference_id':t['reference_id'],'condition':t['condition'],'selector':t['selector'],'source_id':t['source_id'],'primary_grade':primary[t['id']]['grade']}
        units[t['map_id']].append(cid)
    assert len(public_cases)==837 and len(units)==279 and all(len(u)==3 for u in units.values())
    controls=json.loads((GRADED/'plan.remote.json').read_text())['controls'];assert len(controls)==21
    for c in controls:
        cid=opaque('control',c['id']);public_cases[cid]={'id':cid,'question':c['question'],'reference':c['reference'],'requirements':{0:c['reference']},'source_blocks':dict(enumerate(c['source'].splitlines(keepends=True) or ['']))}
        metadata[cid]={'kind':'synthetic','control_id':c['id'],'name':c['name'],'expected_grade':c['expected']}
    # Global casewise shuffle, not adjacent counterfactual triplets. Private keys
    # restore paired analysis after the single model-level review is complete.
    shards=partition(public_cases)
    shard_manifest=[]
    for s in shards:
        packet={'version':'hosted-gpt-blind-v1','shard_id':s['id'],'criterion':rubric.GRADE,'criterion_sha256':hashlib.sha256(rubric.GRADE.encode()).hexdigest(),
            'instructions':_prompt('parallel-rq-closure-20261120', 'audit_hosted_packets.82.27'),
            'cases':[public_cases[cid] for cid in s['case_ids']]}
        fp=PUBLIC/(s['id']+'.json');write_new(fp,packet);shard_manifest.append({'shard_id':s['id'],'cases':len(s['case_ids']),'sha256':sha(fp),'bytes':fp.stat().st_size})
    pub={'version':'hosted-gpt-blind-v1','criterion_sha256':hashlib.sha256(rubric.GRADE.encode()).hexdigest(),'total_cases':len(public_cases),'shards':shard_manifest,
        'response_format':{'cases':[{'id':'opaque case ID','v':'F|P|A|U','r':[[0,'E|P|M|C|U']],'w':[0,0]}]},
        'data_handling':'Paged raw data enters hosted model context through the tool bridge. No local case files/downloads; all grade files are written on the cluster. No claim of zero account quota usage.'}
    write_new(PUBLIC/'manifest.json',pub);write_new(PRIVATE/'metadata.json',metadata);write_new(PRIVATE/'registry.json',{})
    freeze={'public_manifest_sha256':sha(PUBLIC/'manifest.json'),'input_manifest_sha256':sha(manifest_path),'maps_sha256':sha(maps_path),'direct_primary_sha256':sha(DIRECT/'measurement.remote.json'),'prior_primary_sha256':sha(FINAL/'measurement.remote.json'),
        'public_case_count':len(public_cases),'natural_cases':837,'synthetic_cases':21,'shards':len(shards),'max_cases_per_shard':max(s['cases'] for s in shard_manifest),
        'criterion_sha256':pub['criterion_sha256'],'opaque_seed':202611201400,'model_provenance':'One hosted GPT/Codex model-level reviewer in fresh contexts, not28 independent annotators; actual model label registered by parent.',
        'no_provider_API_calls':True,'no_local_case_downloads':True,'raw_data_transits_tool_bridge':True,'blinding':'Procedural: reviewers instructed to use public reader only, no private files or prior results. Not an ACL guarantee.',
        'no_outcome_based_stopping':True,'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False,'code_sha256':sha(pathlib.Path(__file__))}
    write_new(PRIVATE/'freeze.json',freeze);print(json.dumps({'prepared':True,'public_manifest':str(PUBLIC/'manifest.json'),'manifest_sha256':sha(PUBLIC/'manifest.json'),'cases':len(public_cases),'shards':len(shards),'max_cases_per_shard':freeze['max_cases_per_shard'],'no_provider_API_calls':True}))


def manifest():
    p=json.loads((PUBLIC/'manifest.json').read_text());f=json.loads((PRIVATE/'freeze.json').read_text());assert sha(PUBLIC/'manifest.json')==f['public_manifest_sha256'];return p


def packet(sid):
    p=manifest();entry=next((s for s in p['shards'] if s['shard_id']==sid),None)
    if not entry:raise ValueError('Unknown shard ID')
    fp=PUBLIC/(sid+'.json');assert sha(fp)==entry['sha256'];return json.loads(fp.read_text())


def read(sid,page,page_size):
    assert 1<=page_size<=5 and page>=0;p=packet(sid);start=page*page_size;cases=p['cases'][start:start+page_size]
    if not cases:raise ValueError('Page outside shard')
    if (RESULTS/(sid+'.json')).exists():
        print(json.dumps({'shard_id':sid,'shard_already_submitted':True,'do_not_rereview':True}));return
    done=[c['id'] for c in cases if (RESULTS/'cases'/(c['id']+'.json')).exists()]
    if len(done)==len(cases):
        print(json.dumps({'shard_id':sid,'page':page,'page_already_submitted':True,'records':len(done),'do_not_rereview':True}));return
    cases=[c for c in cases if c['id'] not in done]
    out={'shard_id':sid,'page':page,'page_size':page_size,'total_cases':len(p['cases']),'pages':(len(p['cases'])+page_size-1)//page_size,'cases':cases,'criterion_sha256':p['criterion_sha256']}
    if page==0:out['criterion']=p['criterion'];out['instructions']=p['instructions']
    print(json.dumps(out,ensure_ascii=False))


def submit_page(sid,reviewer,page,page_size,encoded,write):
    assert 1<=page_size<=5 and page>=0
    aid=attempt('submit-page' if write else 'validate-page',sid,reviewer,encoded,page,page_size)
    rubric=load_rubric();p=packet(sid);cases=p['cases'][page*page_size:(page+1)*page_size];assert cases,'Page outside shard';byid={c['id']:c for c in cases}
    try:payload=json.loads(base64.b64decode(encoded,validate=True));rows=payload.get('cases')
    except (ValueError,TypeError,AttributeError):
        print(json.dumps({'valid':False,'stored':False,'attempt_id':aid,'error':'Malformed base64 or JSON; original payload retained remotely'}));return
    if not isinstance(rows,list) or not rows or len({r.get('id') for r in rows})!=len(rows) or any(r.get('id') not in byid for r in rows):raise ValueError('Submit only distinct IDs from this page')
    registry=json.loads((PRIVATE/'registry.json').read_text());assert reviewer in registry and registry[reviewer]['shard_id']==sid,'Parent registration required'
    parsed={};errors=[];case_dir=RESULTS/'cases';case_dir.mkdir(exist_ok=True)
    for r in rows:
        if not retain_proposal(r['id'],r):errors.append({'id':r['id'],'error':'Semantic proposal cannot be changed for agreement; only index/transcription repair or U is allowed'});continue
        c=byid[r['id']];source=''.join(c['source_blocks'][str(i)] for i in range(len(c['source_blocks'])));v=rubric.grade_result(json.dumps(r),source,len(c['requirements']))
        if not v['valid']:errors.append({'id':r['id'],'error':'Invalid requirement IDs, verdict consistency, or own-source witness'});continue
        target=case_dir/(r['id']+'.json')
        if target.exists():
            existing=json.loads(target.read_text())
            if existing['raw_model_response']!=r:errors.append({'id':r['id'],'error':'Valid first-pass grade is immutable; do not rereview'})
            continue
        parsed[r['id']]=v
        if write:write_new(target,{'case_id':r['id'],'shard_id':sid,'reviewer_id':reviewer,'registry_provenance':registry[reviewer],'grade':v,'raw_model_response':r,'submitted_time':time.time(),'public_shard_sha256':sha(PUBLIC/(sid+'.json'))})
    complete_ids=[c['id'] for c in p['cases'] if (case_dir/(c['id']+'.json')).exists()];shard_complete=len(complete_ids)==len(p['cases'])
    if write and shard_complete and not (RESULTS/(sid+'.json')).exists():
        rr=[json.loads((case_dir/(c['id']+'.json')).read_text()) for c in p['cases']]
        write_new(RESULTS/(sid+'.json'),{'shard_id':sid,'reviewer_id':reviewer,'registry_provenance':registry[reviewer],'public_shard_sha256':sha(PUBLIC/(sid+'.json')),'criterion_sha256':manifest()['criterion_sha256'],'grades':{r['case_id']:r['grade'] for r in rr},'pagewise_first_pass':True,'annotation_files_remote_only':True,'provider_API_calls':0,'account_usage_not_measured':True})
    print(json.dumps({'stored':write,'attempt_id':aid,'new_valid_records':len(parsed),'errors':errors,'page_pending_ids':[c['id'] for c in cases if not (case_dir/(c['id']+'.json')).exists()],'shard_complete':shard_complete,'shard_records':len(complete_ids),'shard_total':len(p['cases'])}))


def register(sid,reviewer,agent_task,model_label):
    packet(sid);assert re.fullmatch(r'[A-Za-z0-9_-]{1,80}',reviewer);registry_path=PRIVATE/'registry.json'
    with (PRIVATE/'registry.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);registry=json.loads(registry_path.read_text());assert reviewer not in registry,'Reviewer identity already registered'
        if any(v['shard_id']==sid for v in registry.values()):raise ValueError('Shard already assigned; no semantic rereview without new version')
        registry[reviewer]={'shard_id':sid,'agent_task':agent_task,'hosted_model_label':model_label,'model_label_source':'Parent-declared runtime provenance; not inferred from model self-identification','registered_time':time.time(),'inference_route':'Hosted Codex runtime, no Anthropic/DeepSeek API call','account_usage_measured':False}
        temp=registry_path.with_suffix('.tmp');temp.write_text(json.dumps(registry,indent=2));temp.replace(registry_path)
    print(json.dumps({'registered':True,'reviewer_id':reviewer,'shard_id':sid}))


def validate_payload(sid,payload):
    rubric=load_rubric();p=packet(sid);byid={c['id']:c for c in p['cases']};rows=payload.get('cases')
    if not isinstance(rows,list) or len(rows)!=len(byid):raise ValueError('Exactly one record per supplied case required')
    if any(not isinstance(r,dict) or r.get('id') not in byid for r in rows):raise ValueError('Unknown case ID')
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate case ID')
    parsed={};errors=[]
    for r in rows:
        c=byid[r['id']];source=''.join(c['source_blocks'][str(i)] for i in range(len(c['source_blocks'])));v=rubric.grade_result(json.dumps(r),source,len(c['requirements']))
        if not v['valid']:errors.append({'id':r['id'],'error':'Invalid grade/requirement IDs/contiguous witness or inconsistent verdict'})
        else:parsed[r['id']]=v
    return parsed,errors


def submit(sid,reviewer,encoded,write):
    attempt('submit' if write else 'validate',sid,reviewer,encoded)
    payload=json.loads(base64.b64decode(encoded,validate=True));parsed,errors=validate_payload(sid,payload)
    if errors:
        print(json.dumps({'valid':False,'errors':errors,'stored':False}));return
    if not write:print(json.dumps({'valid':True,'records':len(parsed),'stored':False}));return
    registry=json.loads((PRIVATE/'registry.json').read_text());assert reviewer in registry and registry[reviewer]['shard_id']==sid,'Parent registration required'
    target=RESULTS/(sid+'.json');assert not target.exists(),'First submitted semantic pass is immutable'
    record={'shard_id':sid,'reviewer_id':reviewer,'registry_provenance':registry[reviewer],'public_shard_sha256':sha(PUBLIC/(sid+'.json')),'criterion_sha256':manifest()['criterion_sha256'],
        'submitted_time':time.time(),'grades':parsed,'raw_model_response':payload,'annotation_files_remote_only':True,'provider_API_calls':0,'account_usage_not_measured':True}
    write_new(target,record);print(json.dumps({'valid':True,'stored':True,'records':len(parsed),'remote_path':str(target),'no_local_annotation_file':True}))


def status():
    p=manifest();done={fp.stem for fp in RESULTS.glob('*.json')};print(json.dumps({'shards':len(p['shards']),'submitted_shards':len(done),'pending_shards':[s['shard_id'] for s in p['shards'] if s['shard_id'] not in done],'total_cases':p['total_cases'],'no_provider_API_calls':True}))


def aggregate():
    p=manifest();metadata=json.loads((PRIVATE/'metadata.json').read_text());missing=[s['shard_id'] for s in p['shards'] if not (RESULTS/(s['shard_id']+'.json')).exists()]
    assert not missing,'Hosted review incomplete; use status for remaining shards'
    hosted={};provenance=[]
    for s in p['shards']:
        response=json.loads((RESULTS/(s['shard_id']+'.json')).read_text());assert response['public_shard_sha256']==s['sha256'];hosted.update(response['grades']);provenance.append(response['registry_provenance'])
    assert set(hosted)==set(metadata);control=[];natural=[]
    for cid,meta in metadata.items():
        grade=hosted[cid]['grade']
        if meta['kind']=='synthetic':control.append({'name':meta['name'],'expected':meta['expected_grade'],'observed':grade,'exact_pass':grade==meta['expected_grade'],'false_full':grade=='F' and meta['expected_grade']!='F'})
        else:natural.append(dict(meta,hosted_grade=grade))
    byref=collections.defaultdict(dict)
    for r in natural:byref[r['fold'],r['reference_id']][r['condition']]=r
    comparisons=[];coverage=[]
    for metric in ['full','substantive']:
        def bit(g):return None if g=='U' else int(g=='F') if metric=='full' else int(g in ['F','P'])
        for mode in ['primary','hosted','agreement_only']:
            values={}
            for r in natural:
                d,g=bit(r['primary_grade']),bit(r['hosted_grade'])
                if mode=='primary':values[r['task_id']]={d} if d is not None else {0,1}
                elif mode=='hosted':values[r['task_id']]={g} if g is not None else {0,1}
                else:values[r['task_id']]={d} if d is not None and g is not None and d==g else {0,1}
            for fold in range(5):
                rr=[v for (f,_),v in byref.items() if f==fold]
                for cond in ['ordinary','private','direct']:
                    vv=[values[r[cond]['task_id']] for r in rr];coverage.append({'metric':metric,'mode':mode,'fold':fold,'condition':cond,'lower':statistics.mean(min(v) for v in vv),'upper':statistics.mean(max(v) for v in vv)})
                for a,b in [('ordinary','private'),('ordinary','direct'),('private','direct')]:
                    vv=[]
                    for r in rr:
                        x,y=r[a]['task_id'],r[b]['task_id'];vx,vy=values[x],values[y];vv.append((0,0) if x==y else (min(vx)-max(vy),max(vx)-min(vy)))
                    comparisons.append({'metric':metric,'mode':mode,'comparison':a+'_minus_'+b,'fold':fold,'lower_pp':100*statistics.mean(v[0] for v in vv),'upper_pp':100*statistics.mean(v[1] for v in vv)})
    summaries=[]
    for key in sorted({(r['metric'],r['mode'],r['comparison']) for r in comparisons}):
        rr=[r for r in comparisons if (r['metric'],r['mode'],r['comparison'])==key];summaries.append({'metric':key[0],'mode':key[1],'comparison':key[2],'lower_pp':statistics.mean(r['lower_pp'] for r in rr),'upper_pp':statistics.mean(r['upper_pp'] for r in rr),'folds':rr})
    report={'status':'complete hosted blind review','natural_cases':len(natural),'synthetic_cases':len(control),'shards':len(p['shards']),'model_level_reviewers':1,'fresh_contexts':len(p['shards']),
        'provenance':provenance,'controls':control,'grade_table':dict(collections.Counter(r['primary_grade']+'/'+r['hosted_grade'] for r in natural)),'comparisons':summaries,'coverage':coverage,
        'interpretation':['Fresh contexts are not independent annotators. Hosted GPT review is distinct from Sonnet/Opus API evidence.','Agreement-only ranges retain disagreement or unresolved status and do not establish human accuracy.',_prompt('parallel-rq-closure-20261120', 'audit_hosted_packets.226.238'),'Case and annotation files remain on the cluster, but raw pages transit the tool bridge to hosted inference. No provider API spend is not zero account/quota usage.'],
        'no_Anthropic_or_DeepSeek_API_calls':True,'no_local_case_files':True,'raw_pages_transit_tool_bridge':True,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False}
    write_new(ROOT/'hosted-audit-results.json',report);print(json.dumps({'complete':True,'natural_cases':len(natural),'synthetic_cases':len(control),'control_exact_passes':sum(c['exact_pass'] for c in control),'false_full_controls':sum(c['false_full'] for c in control),'report_path':str(ROOT/'hosted-audit-results.json')}))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','manifest','read','register','validate','submit','validate-page','submit-page','status','aggregate']);parser.add_argument('--shard');parser.add_argument('--page',type=int,default=0);parser.add_argument('--page-size',type=int,default=5);parser.add_argument('--reviewer');parser.add_argument('--agent-task',default='parent-assigned');parser.add_argument('--model-label',default='Hosted Codex/GPT runtime; exact version not exposed');parser.add_argument('--response-b64');args=parser.parse_args()
    assert sys.platform!='darwin','Case/annotation operations are remote only'
    if args.command=='prepare':prepare()
    elif args.command=='manifest':print(json.dumps(manifest()))
    elif args.command=='read':read(args.shard,args.page,args.page_size)
    elif args.command=='register':register(args.shard,args.reviewer,args.agent_task,args.model_label)
    elif args.command in ['validate','submit']:submit(args.shard,args.reviewer,args.response_b64,args.command=='submit')
    elif args.command in ['validate-page','submit-page']:submit_page(args.shard,args.reviewer,args.page,args.page_size,args.response_b64,args.command=='submit-page')
    elif args.command=='status':status()
    else:aggregate()


if __name__=='__main__':main()

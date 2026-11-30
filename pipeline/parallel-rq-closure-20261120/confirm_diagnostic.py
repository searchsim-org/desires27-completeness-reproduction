"""Prepare only: blinded evidence diagnosis, immutable original ordinal criterion.

Remote cases remain remote. This instrument is not a third independent model,
majority vote, replacement primary grade, semantic revision, or held-out release.
"""
from study_prompts import prompt as _prompt
import argparse,base64,collections,hashlib,json,os,pathlib,random,re,sys,time,types
sys.path.append('__COMPLETENESS_ARCHIVE__/interview-design-20261118/parallel-rq-closure-code-v1')
import audit_hosted_packets as h
BASE=h.BASE;OLD=h.ROOT;ROOT=BASE/'parallel-rq-closure-v1/hosted-evidence-diagnostic-v1'
PUBLIC=ROOT/'public';PRIVATE=ROOT/'private';RESULTS=PRIVATE/'responses'
SEED=202611201655
load_original_rubric=h.load_rubric
REASONS={'MATERIAL_MISSING','ACTOR','FORCE','POLARITY','SCOPE','CONDITION','BINDING','FRAGMENT','MENTION_ONLY','MAP_EXTRA','MAP_MISSING','MAP_BINDING','SEMANTIC_UNCLEAR'}
INSTRUCTIONS=_prompt('parallel-rq-closure-20261120', 'confirm_diagnostic.14.13')
REFERENCE_INSTRUCTIONS=_prompt('parallel-rq-closure-20261120', 'confirm_diagnostic.15.23')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump_new(p,v):
    with p.open('x') as f:json.dump(v,f,indent=2)
def opaque(kind,key):return h.digest(['evidence-diagnostic-v1',SEED,kind,key])[:24]
def words(s):return list(re.finditer(r'\S+',s))
def quoted_span(text,item):
    assert isinstance(item,dict) and set(item)=={'s','e','q'}
    a,b=item['s'],item['e'];ww=words(text);assert type(a) is type(b) is int and 0<=a<=b<len(ww)
    exact=text[ww[a].start():ww[b].end()];assert item['q']==exact and exact.strip();return exact
def source_spans(case,items,witness=None):
    assert isinstance(items,list)
    for item in items:
        assert isinstance(item,dict) and set(item)=={'b','s','e','q'} and type(item['b']) is int
        block=str(item['b']);assert block in case['source_blocks']
        quoted_span(case['source_blocks'][block],{k:item[k] for k in ['s','e','q']})
        if witness is not None:assert witness[0]<=item['b']<=witness[1]
def reasons(items):assert isinstance(items,list) and len(items)==len(set(items)) and set(items)<=REASONS
def validate_evidence(case,row):
    assert set(row)=={'id','v','r','w','e','binding','map_flags','reference_issues','note'}
    assert row['id']==case['id'] and isinstance(row['note'],str) and len(row['note'])<=280
    states=dict(row['r']);assert isinstance(row['e'],list) and len(row['e'])==len(case['requirements'])
    assert sorted(x['k'] for x in row['e'])==list(range(len(case['requirements'])))
    for item in row['e']:
        assert set(item)=={'k','reference','source','reasons'};k=item['k'];assert type(k) is int;reasons(item['reasons'])
        if item['reference'] is not None:quoted_span(case['reference'],item['reference'])
        source_spans(case,item['source'],row['w'] if row['v'] in ['F','P'] else None)
        if states[k]=='E':assert item['reference'] is not None and item['source']
        if states[k] in ['P','C']:assert item['source']
        if states[k] in ['M','U']:assert item['reasons']
        if item['reference'] is None:assert 'MAP_EXTRA' in item['reasons'] or states[k]=='U'
    b=row['binding'];assert isinstance(b,dict) and set(b)=={'state','source','reasons'} and b['state'] in ['E','M','C','U','NA'];reasons(b['reasons']);source_spans(case,b['source'],row['w'] if row['v'] in ['F','P'] else None)
    if row['v']=='F':assert b['state']=='E' and b['source']
    if b['state'] in ['M','C','U']:assert b['reasons']
    assert isinstance(row['map_flags'],list) and len(row['map_flags'])==len(set(row['map_flags'])) and set(row['map_flags'])<={'MAP_EXTRA','MAP_MISSING','MAP_BINDING','SEMANTIC_UNCLEAR'}
    assert isinstance(row['reference_issues'],list)
    for span in row['reference_issues']:quoted_span(case['reference'],span)
    if set(row['map_flags'])&{'MAP_MISSING','MAP_BINDING'}:assert row['reference_issues']
    return True

def validate_reference(reference,row):
    assert set(row)=={'id','requirements','omissions','binding','note'} and row['id']==reference['id']
    assert row['binding'] in ['FAITHFUL','PROBLEM','UNCLEAR'] and isinstance(row['note'],str) and len(row['note'])<=280
    assert isinstance(row['requirements'],list) and len(row['requirements'])==len(reference['requirements']) and sorted(r['k'] for r in row['requirements'])==list(range(len(reference['requirements'])))
    for r in row['requirements']:
        assert set(r)=={'k','status','reference'} and type(r['k']) is int and r['status'] in ['SUPPORTED','EXTRA','UNCLEAR']
        if r['reference'] is not None:quoted_span(reference['reference'],r['reference'])
        if r['status']=='SUPPORTED':assert r['reference'] is not None
    assert isinstance(row['omissions'],list)
    for r in row['omissions']:
        assert set(r)=={'reason','reference','note'} and r['reason'] in ['MAP_MISSING','MAP_BINDING'] and isinstance(r['note'],str) and len(r['note'])<=160;quoted_span(reference['reference'],r['reference'])
    if row['binding']=='PROBLEM':assert any(r['reason']=='MAP_BINDING' for r in row['omissions'])
    return True

def reference_diagnosis(row):
    flags=[]
    if any(r['status']=='EXTRA' for r in row['requirements']):flags.append('MAP_EXTRA')
    if row['binding']=='PROBLEM':flags.append('MAP_BINDING')
    if row['binding']=='UNCLEAR' or any(r['status']=='UNCLEAR' for r in row['requirements']):flags.append('SEMANTIC_UNCLEAR')
    flags+=list({r['reason'] for r in row['omissions']});return sorted(set(flags)),[r['reference'] for r in row['omissions']]

def choose_cases(metadata,hosted):
    disagreement=[];unknown=[];agree_full=[];agree_nonfull=[];controls=[]
    for cid,m in sorted(metadata.items()):
        if m['kind']=='synthetic':controls.append(cid);continue
        a,b=m['primary_grade'],hosted[cid]['grade']
        assert b in ['F','P','A'], 'Preparation expected completed natural hosted assessment'
        if a=='U':unknown.append(cid)
        elif (a=='F')!=(b=='F'):disagreement.append(cid)
        elif a=='F':agree_full.append(cid)
        else:agree_nonfull.append(cid)
    assert [len(disagreement),len(unknown),len(controls)]==[110,12,21]
    rng=random.Random(SEED);rng.shuffle(agree_full);rng.shuffle(agree_nonfull)
    strata={cid:'binary_disagreement' for cid in disagreement};strata.update({cid:'original_unknown' for cid in unknown});strata.update({cid:'agreement_full_check' for cid in agree_full[:11]});strata.update({cid:'agreement_nonfull_check' for cid in agree_nonfull[:11]});strata.update({cid:'logical_control' for cid in controls})
    assert len(strata)==165;return strata
def partition(ids):
    order=sorted(ids);random.Random(SEED+1).shuffle(order);n,r=divmod(len(order),6);result=[];offset=0
    for i in range(6):
        size=n+(i<r);result.append({'id':opaque('shard',i),'case_ids':order[offset:offset+size]});offset+=size
    assert sorted(len(x['case_ids']) for x in result)==[27,27,27,28,28,28];return result

def prepare():
    assert os.environ.get('SLURM_JOB_ID') and not ROOT.exists()
    rubric=load_original_rubric();old_manifest=json.loads((OLD/'public/manifest.json').read_text());old_freeze=json.loads((OLD/'private/freeze.json').read_text());assert sha(OLD/'public/manifest.json')==old_freeze['public_manifest_sha256']
    assert hashlib.sha256(rubric.GRADE.encode()).hexdigest()==old_manifest['criterion_sha256']
    metadata_path=OLD/'private/metadata.json';metadata=json.loads(metadata_path.read_text());old_cases={};hosted={};sources={str(OLD/'public/manifest.json'):sha(OLD/'public/manifest.json'),str(OLD/'private/freeze.json'):sha(OLD/'private/freeze.json'),str(metadata_path):sha(metadata_path),str(OLD/'hosted-audit-results.json'):sha(OLD/'hosted-audit-results.json')}
    for s in old_manifest['shards']:
        fp=OLD/'public'/(s['shard_id']+'.json');assert sha(fp)==s['sha256'];p=json.loads(fp.read_text());assert p['criterion']==rubric.GRADE
        old_cases.update({c['id']:c for c in p['cases']});response_path=OLD/'private/responses'/(s['shard_id']+'.json');response=json.loads(response_path.read_text());assert response['public_shard_sha256']==s['sha256'];hosted.update(response['grades']);sources[str(fp)]=sha(fp);sources[str(response_path)]=sha(response_path)
    assert set(metadata)==set(old_cases)==set(hosted) and len(metadata)==858
    selection=choose_cases(metadata,hosted);PUBLIC.mkdir(parents=True);RESULTS.mkdir(parents=True);new_cases={};private={};references={};case_references={}
    for old_id,stratum in selection.items():
        cid=opaque('case',old_id);case=dict(old_cases[old_id],id=cid)
        # Only original public content is copied. Conditions and all old labels remain private.
        assert set(case)=={'id','question','reference','requirements','source_blocks'}
        reference={k:case[k] for k in ['question','reference','requirements']};rid=opaque('reference',reference);reference['id']=rid
        if rid in references:assert references[rid]==reference
        references[rid]=reference;case_references[cid]=rid
        new_cases[cid]=case;private[cid]={'stratum':stratum,'old_case_id':old_id,'metadata':metadata[old_id],'hosted_grade':hosted[old_id]['grade'],'reference_id':rid}
    shards=partition(new_cases);shard_manifest=[];case_index={}
    for s in shards:
        packet={'version':'evidence-diagnostic-v1','shard_id':s['id'],'criterion':rubric.GRADE,'criterion_sha256':old_manifest['criterion_sha256'],'instructions':INSTRUCTIONS,'reason_codes':sorted(REASONS),'cases':[new_cases[cid] for cid in s['case_ids']]};fp=PUBLIC/(s['id']+'.json');dump_new(fp,packet);shard_manifest.append({'shard_id':s['id'],'cases':len(s['case_ids']),'sha256':sha(fp),'bytes':fp.stat().st_size});case_index.update({cid:s['id'] for cid in s['case_ids']})
    reforder=sorted(references);random.Random(SEED+2).shuffle(reforder);refshards=[];n,r=divmod(len(reforder),6);offset=0
    (PUBLIC/'reference-packets').mkdir();(PRIVATE/'reference-responses').mkdir();(PRIVATE/'reference-proposals').mkdir()
    for i in range(6):
        size=n+(i<r);sid=opaque('reference-shard',i);rr=[references[rid] for rid in reforder[offset:offset+size]];offset+=size;fp=PUBLIC/'reference-packets'/(sid+'.json');dump_new(fp,{'shard_id':sid,'criterion':rubric.GRADE,'instructions':REFERENCE_INSTRUCTIONS,'references':rr});refshards.append({'shard_id':sid,'references':size,'sha256':sha(fp)})
    pub={'version':'evidence-diagnostic-v1','criterion_sha256':old_manifest['criterion_sha256'],'total_cases':165,'shards':shard_manifest,'reference_shards':refshards,'unique_references':len(references),'source_phase_requires_all_reference_assessments_committed':True,'response_format':{'cases':[{'id':'opaque','v':'F|P|A|U','r':[[0,'E']],'w':[0,0],'e':[{'k':0,'reference':{'s':0,'e':0,'q':'copy committed reference evidence'},'source':[{'b':0,'s':0,'e':0,'q':'exact source words'}],'reasons':[]}],'binding':{'state':'E|M|C|U|NA','source':[],'reasons':[]},'map_flags':[],'reference_issues':[],'note':'compact evidence diagnosis, not a replacement primary grade'}]},'data_handling':'Remote-only case/annotation files. Raw pages transit tool bridge into hosted contexts. No paid provider API calls; account quota usage is not measured. Blinding is procedural, not an ACL.'}
    dump_new(PUBLIC/'manifest.json',pub);dump_new(PUBLIC/'case-index.json',case_index);dump_new(PUBLIC/'case-reference-index.json',case_references);dump_new(PRIVATE/'metadata.json',private);dump_new(PRIVATE/'registry.json',{});dump_new(PRIVATE/'reference-registry.json',{})
    sources[str(pathlib.Path(h.__file__))]=sha(pathlib.Path(h.__file__));sources[str(pathlib.Path(rubric.__file__))]=sha(pathlib.Path(rubric.__file__))
    freeze={'status':'prepared; execution requires explicit parent review release','execution_permitted':False,'public_manifest_sha256':sha(PUBLIC/'manifest.json'),'public_case_index_sha256':sha(PUBLIC/'case-index.json'),'public_case_reference_index_sha256':sha(PUBLIC/'case-reference-index.json'),'input_file_sha256':sources,'criterion_sha256':old_manifest['criterion_sha256'],'code_sha256':sha(pathlib.Path(__file__)),'total_cases':165,'natural_cases':144,'synthetic_cases':21,'shards':6,'reference_shards':6,'unique_references':len(references),'reference_assessment_precedes_any_source_exposure':True,'shared_reference_assessment_reused_unchanged':True,'selection_counts':dict(collections.Counter(selection.values())),'selection_seed':SEED,'global_shuffle_seed':SEED+1,'no_prior_labels_or_conditions_in_public_packets':True,'no_semantic_rubric_change':True,'original_primary_grades_unchanged':True,'first_semantic_attempt_retained':True,'all_cases_before_aggregate':True,'no_majority_or_truth_adjudication':True,'fresh_contexts_not_independent_models':True,'no_provider_API_calls':True,'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False}
    dump_new(PRIVATE/'freeze.json',freeze);print(json.dumps({'prepared':True,'root':str(ROOT),'freeze_sha256':sha(PRIVATE/'freeze.json'),'public_manifest_sha256':freeze['public_manifest_sha256'],'cases':165,'shards':6,'shard_sizes':[s['cases'] for s in shard_manifest],'unique_references':len(references),'reference_shards':6,'selection_counts':freeze['selection_counts'],'execution_permitted':False,'no_provider_API_calls':True}))

def check_freeze(execution=False):
    f=json.loads((PRIVATE/'freeze.json').read_text());assert sha(PUBLIC/'manifest.json')==f['public_manifest_sha256'] and sha(PUBLIC/'case-index.json')==f['public_case_index_sha256'] and sha(PUBLIC/'case-reference-index.json')==f['public_case_reference_index_sha256'] and sha(pathlib.Path(__file__))==f['code_sha256']
    for path,expected in f['input_file_sha256'].items():assert sha(pathlib.Path(path))==expected,'Frozen source changed'
    if execution:
        release=json.loads((PRIVATE/'diagnostic-execution-release.json').read_text());assert release=={'reviewed_by':'/root','preparation_freeze_sha256':sha(PRIVATE/'freeze.json'),'execution_approved':True,'diagnostic_only':True,'no_primary_replacement':True,'no_paid_provider_API':True,'no_reserved_release':True}
    return f
def get_case(cid):
    index=json.loads((PUBLIC/'case-index.json').read_text());p=h.packet(index[cid]);return next(c for c in p['cases'] if c['id']==cid)
def reference_packet(sid):
    p=h.manifest();entry=next(x for x in p['reference_shards'] if x['shard_id']==sid);fp=PUBLIC/'reference-packets'/(sid+'.json');assert sha(fp)==entry['sha256'];return json.loads(fp.read_text())
def reference_status():
    p=h.manifest();done={fp.stem for fp in (PRIVATE/'reference-responses').glob('*.json')};return {'reference_assessments':p['unique_references'],'committed':len(done),'complete':len(done)==p['unique_references']}
def require_reference_complete():
    assert reference_status()['complete'],'All immutable reference-only assessments must precede any source exposure'
    snapshots={fp.stem:sha(fp) for fp in sorted((PRIVATE/'reference-responses').glob('*.json'))};fp=PRIVATE/'reference-phase-freeze.json'
    if not fp.exists():
        try:dump_new(fp,{'reference_response_sha256':snapshots,'committed_before_source_access':True})
        except FileExistsError:pass
    assert snapshots==json.loads(fp.read_text())['reference_response_sha256'],'A committed reference assessment changed'
def reference_for_case(cid):
    rid=json.loads((PUBLIC/'case-reference-index.json').read_text())[cid];return json.loads((PRIVATE/'reference-responses'/(rid+'.json')).read_text())['response']
def read_cases(sid,page,page_size):
    require_reference_complete();assert 1<=page_size<=3
    # Delegate existing immutable reader, then add only already-committed reference evidence.
    import contextlib,io
    with contextlib.redirect_stdout(io.StringIO()) as output:h.read(sid,page,page_size)
    out=json.loads(output.getvalue())
    for case in out.get('cases',[]):
        case['reference_assessment']=reference_for_case(case['id']);case['source_word_ids']={b:[[i,m.group()] for i,m in enumerate(words(text))] for b,text in case['source_blocks'].items()}
    if 'cases' in out:out['reference_evidence_rule']=_prompt('parallel-rq-closure-20261120', 'confirm_diagnostic.157.53')
    print(json.dumps(out,ensure_ascii=False))
def register_reference(sid,reviewer,agent_task,model_label):
    reference_packet(sid);assert re.fullmatch(r'[A-Za-z0-9_-]{1,80}',reviewer)
    with (PRIVATE/'reference-registry.lock').open('a') as lock:
        h.fcntl.flock(lock,h.fcntl.LOCK_EX);path=PRIVATE/'reference-registry.json';registry=json.loads(path.read_text());assert reviewer not in registry and not any(v['shard_id']==sid for v in registry.values())
        registry[reviewer]={'shard_id':sid,'agent_task':agent_task,'hosted_model_label':model_label,'parent_registered':True,'registered_time':time.time(),'phase':'reference-only','not_independent_model':True};temp=path.with_suffix('.tmp');temp.write_text(json.dumps(registry,indent=2));temp.replace(path)
    print(json.dumps({'registered':True,'reviewer_id':reviewer,'reference_shard':sid}))
def read_references(sid,page,page_size):
    assert 1<=page_size<=3 and page>=0;p=reference_packet(sid);rr=p['references'][page*page_size:(page+1)*page_size];assert rr
    pending=[r for r in rr if not (PRIVATE/'reference-responses'/(r['id']+'.json')).exists()]
    for ref in pending:ref['reference_word_ids']=[[i,m.group()] for i,m in enumerate(words(ref['reference']))]
    out={'shard_id':sid,'page':page,'page_size':page_size,'pages':(len(p['references'])+page_size-1)//page_size,'references':pending,'do_not_rereview_committed':True}
    if page==0:out.update(criterion=p['criterion'],instructions=p['instructions'])
    print(json.dumps(out,ensure_ascii=False))
def submit_references(sid,reviewer,page,page_size,encoded,write):
    aid=h.attempt('submit-reference-page' if write else 'validate-reference-page',sid,reviewer,encoded,page,page_size);p=reference_packet(sid);byid={r['id']:r for r in p['references'][page*page_size:(page+1)*page_size]};assert byid and 1<=page_size<=3 and page>=0
    registry=json.loads((PRIVATE/'reference-registry.json').read_text());assert reviewer in registry and registry[reviewer]['shard_id']==sid
    payload=json.loads(base64.b64decode(encoded,validate=True));rows=payload.get('references');assert isinstance(rows,list) and rows and len({r.get('id') for r in rows})==len(rows) and all(r.get('id') in byid for r in rows)
    errors=[];stored=0
    for row in rows:
        rid=row['id'];proposal=PRIVATE/'reference-proposals'/(rid+'.json');signature={'requirements':[(r.get('k'),r.get('status')) for r in row.get('requirements',[]) if isinstance(r,dict)],'omissions':[(r.get('reason'),r.get('note')) for r in row.get('omissions',[]) if isinstance(r,dict)],'binding':row.get('binding'),'note':row.get('note')}
        if not proposal.exists():
            try:dump_new(proposal,{'first_response':row,'semantic_signature':signature,'time':time.time()})
            except FileExistsError:pass
        if json.loads(proposal.read_text())['semantic_signature']!=json.loads(json.dumps(signature)):
            errors.append({'id':rid,'error':'Reference necessity cannot change after first proposal; only quote/index repair allowed'});continue
        try:validate_reference(byid[rid],row)
        except (ValueError,KeyError,TypeError,AssertionError):errors.append({'id':rid,'error':_prompt('parallel-rq-closure-20261120', 'confirm_diagnostic.185.94')});continue
        target=PRIVATE/'reference-responses'/(rid+'.json')
        if target.exists():
            if json.loads(target.read_text())['response']!=row:errors.append({'id':rid,'error':'Committed reference assessment immutable'})
            continue
        if write:dump_new(target,{'reference_id':rid,'response':row,'reviewer_id':reviewer,'registry_provenance':registry[reviewer],'time':time.time(),'reference_packet_sha256':sha(PUBLIC/'reference-packets'/(sid+'.json')),'source_answers_seen':False});stored+=1
    print(json.dumps({'attempt_id':aid,'stored':stored,'errors':errors,'phase':'reference-only',**reference_status()}))
def load_diagnostic_rubric():
    original=load_original_rubric()
    def grade_result(text,source,n):
        v=original.grade_result(text,source,n)
        if not v['valid']:return v
        try:
            require_reference_complete();row=original.obj(text);case=get_case(row['id']);assert source==''.join(case['source_blocks'][str(i)] for i in range(len(case['source_blocks']))) and n==len(case['requirements']);validate_evidence(case,row)
            reference=reference_for_case(row['id']);spans={r['k']:r['reference'] for r in reference['requirements']};assert all(e['reference']==spans[e['k']] for e in row['e']),'Answer-driven reference assessment change'
            flags,issues=reference_diagnosis(reference);assert sorted(row['map_flags'])==flags and row['reference_issues']==issues,'Map diagnosis changed after seeing answer'
        except (ValueError,KeyError,TypeError,AssertionError):return {'valid':False,'grade':'U','record':None}
        return v
    return types.SimpleNamespace(grade_result=grade_result,GRADE=original.GRADE)
def retain_proposal(cid,row):
    root=RESULTS/'proposals';root.mkdir(exist_ok=True);fp=root/(cid+'.json');signature={'v':row.get('v'),'r':row.get('r'),'e_reason_codes':[(x.get('k'),x.get('reasons')) for x in row.get('e',[]) if isinstance(x,dict)],'binding_state':row.get('binding',{}).get('state'),'binding_reasons':row.get('binding',{}).get('reasons'),'map_flags':row.get('map_flags')}
    signature=json.loads(json.dumps(signature))
    if not fp.exists():
        try:dump_new(fp,{'case_id':cid,'first_proposal':row,'semantic_signature':signature,'received_time':time.time()})
        except FileExistsError:pass
    old=json.loads(fp.read_text());return row.get('v')=='U' or old['semantic_signature']==signature
def aggregate():
    f=check_freeze(True);require_reference_complete();p=h.manifest();private=json.loads((PRIVATE/'metadata.json').read_text());allrows={}
    for s in p['shards']:
        fp=RESULTS/(s['shard_id']+'.json');assert fp.exists(),'No diagnostic outcomes before all six shards complete';response=json.loads(fp.read_text());assert response['public_shard_sha256']==s['sha256'];allrows.update(response['grades'])
    assert set(allrows)==set(private);reasons_count=collections.Counter();map_flags=collections.Counter();transitions=collections.Counter();strata=collections.defaultdict(collections.Counter);controls=[]
    for cid,v in allrows.items():
        m=private[cid];r=v['record'];assert v['valid'];strata[m['stratum']][v['grade']]+=1
        for x in r['e']:reasons_count.update(x['reasons'])
        map_flags.update(r['map_flags']);transitions[(m['metadata'].get('primary_grade','control'),m['hosted_grade'],v['grade'])]+=1
        if m['stratum']=='logical_control':controls.append({'name':m['metadata']['name'],'expected':m['metadata']['expected_grade'],'observed':v['grade'],'exact_pass':v['grade']==m['metadata']['expected_grade']})
    report={'status':'complete single diagnostic pass','cases':165,'natural_cases':144,'controls':controls,'stratum_grade_counts':{k:dict(v) for k,v in strata.items()},'requirement_reason_counts':dict(reasons_count),'case_map_flag_counts':dict(map_flags),'descriptive_grade_transitions':{'/'.join(k):v for k,v in transitions.items()},'selection_counts':f['selection_counts'],'unique_reference_assessments':f['unique_references'],'reference_phase_freeze_sha256':sha(PRIVATE/'reference-phase-freeze.json'),'reference_assessed_before_any_source_exposure':True,'criterion_sha256':f['criterion_sha256'],'freeze_sha256':sha(PRIVATE/'freeze.json'),'not_independent_third_model':True,'not_majority_or_truth':True,'not_representative_accuracy_sample':True,'no_primary_grade_replacement':True,'no_treatment_effects_from_selected_frame':True,'no_provider_API_calls':True,'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False}
    dump_new(ROOT/'diagnostic-aggregate.json',report);print(json.dumps({'complete':True,'cases':165,'report_path':str(ROOT/'diagnostic-aggregate.json')}))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','manifest','read','register','read-reference','register-reference','validate-reference-page','submit-reference-page','validate-page','submit-page','status','aggregate']);parser.add_argument('--shard');parser.add_argument('--page',type=int,default=0);parser.add_argument('--page-size',type=int,default=2);parser.add_argument('--reviewer');parser.add_argument('--agent-task',default='parent-assigned');parser.add_argument('--model-label',default='Hosted Codex route; exact version not exposed');parser.add_argument('--response-b64');a=parser.parse_args();assert sys.platform!='darwin','Research case operations must remain remote'
    if a.command=='prepare':return prepare()
    check_freeze(a.command not in ['manifest','status']);h.ROOT,h.PUBLIC,h.PRIVATE,h.RESULTS=ROOT,PUBLIC,PRIVATE,RESULTS;h.load_rubric=load_diagnostic_rubric;h.retain_proposal=retain_proposal
    if a.command=='manifest':print(json.dumps(h.manifest()))
    elif a.command=='status':h.status();print(json.dumps(reference_status()))
    elif a.command=='read':read_cases(a.shard,a.page,a.page_size)
    elif a.command=='register':h.register(a.shard,a.reviewer,a.agent_task,a.model_label)
    elif a.command=='read-reference':read_references(a.shard,a.page,a.page_size)
    elif a.command=='register-reference':register_reference(a.shard,a.reviewer,a.agent_task,a.model_label)
    elif a.command in ['validate-reference-page','submit-reference-page']:submit_references(a.shard,a.reviewer,a.page,a.page_size,a.response_b64,a.command=='submit-reference-page')
    elif a.command in ['validate-page','submit-page']:h.submit_page(a.shard,a.reviewer,a.page,a.page_size,a.response_b64,a.command=='submit-page')
    else:aggregate()

if __name__=='__main__':main()

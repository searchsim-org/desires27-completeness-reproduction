"""Freeze the measured replay-v3 protocol with explicit provenance-preserving reuse."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,shutil,sqlite3,sys
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'replay-v3-replications-v1';A=BASE/'development-replications-v1';SCORED=BASE/'facilitator-replay-v3';CODE=pathlib.Path(__file__).parent
sys.path.append(str(CODE.parent));sys.path.append(str(CODE))
from confirm_design import PINS,digest,seed_for
from identified_inputs import identified_inputs

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def save_new(p,v):
    with p.open('x') as f:json.dump(v,f,indent=2)
def ident(stage,issue,repetition,candidate=None,selector=None,condition=None):return {'namespace':'replay-v3-replications-v1','stage':stage,'issue':issue,'repetition':repetition,'candidate':candidate,'selector':selector,'condition':condition}
def event_id(stage,issue,repetition,candidate=None,selector=None,condition=None):return digest(ident(stage,issue,repetition,candidate,selector,condition))
def expected(plan,stage,family,issue=None):
    ids=set()
    for rep in [1,2]:
        for c in plan['cells']:
            q,s=c['issue'],c['selector']
            if issue is not None and q!=issue:continue
            if stage=='update':
                for cid in c['candidate_ids']:
                    if cid.split(':',1)[0]!=family:continue
                    for condition in ['private','ordinary']:ids.add(event_id(stage,q,rep,cid,None if condition=='private' else s,condition))
            else:
                assert stage=='final' and family=='qwen'
                for condition in ['private','ordinary']:ids.add(event_id(stage,q,rep,selector=s,condition=condition))
    return ids
def read_db(p):
    db=sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True);rows={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};meta=dict(db.execute('select key,value from meta'));db.close();return rows,meta
def checked_plan():
    p=load(ROOT/'plan.json')
    for path,value in p['code_sha256'].items():assert sha(pathlib.Path(path))==value,'Frozen correction code changed'
    for name,value in p['source_material_sha256'].items():assert sha(ROOT/name)==value,'Frozen correction material changed'
    for path,value in p['borrowed_database_sha256'].items():assert sha(pathlib.Path(path))==value,'Borrowed physical source changed'
    return p
def initial_bank(plan):
    result={}
    for family in ['qwen','mistral']:
        p=A/'outputs'/('initial-'+family+'.sqlite');rows,_=read_db(p)
        for key,e in rows.items():
            i=e['identity'];assert i['stage']=='initial' and i['repetition'] in [1,2] and not e['references_used'];result[i['issue'],i['repetition'],i['candidate']]=e
    assert len(result)==320;return result
def prompt_identity(c,m):return m['generation_notice']+'\nAssigned name: '+c['initial_display_name']+'\nAnalytical role: '+c['role']+'\nStandpoint brief: '+c['standpoint_brief']
def main():
    assert os.environ.get('SLURM_JOB_ID') and sys.platform!='darwin' and not ROOT.exists();old=load(SCORED/'plan.json');a=load(A/'plan.json');recovery=load(SCORED/'recovery-summary.json')
    assert sha(CODE/'identified_inputs.py')==recovery['code_sha256']['identified_inputs.py'];assert sha(CODE/'facilitator_contract.py')==sha(BASE/'interaction-code/facilitator_contract.py')
    assert a['development_only'] and a['repetitions']==[1,2] and len(a['allowed_issues'])==5;assert {(c['issue'],c['selector']):c['candidate_ids'] for c in a['cells']}=={(c['issue'],c['selector']):c['candidate_ids'] for c in old['cells']}
    for key in ['temperature','top_p','max_input_tokens','rounds','finalizer_family']:assert a[key]==old[key]
    ROOT.mkdir();(ROOT/'outputs').mkdir();(ROOT/'logs').mkdir();paths={}
    for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']:
        assert sha(A/name)==sha(SCORED/name);shutil.copyfile(A/name,ROOT/name)
    m=load(ROOT/'persona-manifest.json');candidates={c['candidate_id']:c for c in m['candidates']};templates=load(ROOT/'prompt-templates.json')['templates'];questions={q['issue_sha256']:q['question'] for q in load(ROOT/'questions-only.json')};assert set(questions)==set(a['allowed_issues'])
    initial=initial_bank(a);borrow=[];oldinitial={};old_updates={}
    for family in ['qwen','mistral']:
        fp=A/'outputs'/('initial-'+family+'.sqlite');paths[str(fp)]=sha(fp);older,meta=read_db(SCORED/'outputs'/('initial-'+family+'.sqlite'));recipe=json.loads(meta['recipe']);assert (recipe['model_id'],recipe['revision'])==PINS[family][:2]
        oldinitial.update({(e['identity']['issue'],e['identity']['candidate']):e for e in older.values()});uu,_=read_db(SCORED/'outputs'/('update-'+family+'.sqlite'));old_updates.update({(e['identity']['issue'],e['identity']['candidate'],e['identity']['selector'],e['identity']['condition']):e for e in uu.values()})
        rows,_=read_db(fp)
        for key,e in rows.items():
            i=e['identity'];assert e['prompt']==oldinitial[i['issue'],i['candidate']]['prompt'] and e['cap']==256 and (e['model_id'],e['revision'])==PINS[family][:2] and e['seed']==seed_for('initial',i['issue'],i['repetition'],i['candidate'])
            borrow.append({'kind':'initial','source_id':key,'source_database':str(fp),'source_database_sha256':paths[str(fp)],'identity':i,'seed':e['seed'],'prompt_sha256':hashlib.sha256(e['prompt'].encode()).hexdigest(),'text_sha256':hashlib.sha256(e['text'].encode()).hexdigest(),'payload_sha256':digest(e),'new_generation':False})
    direct_db=A/'outputs/final-qwen.sqlite';paths[str(direct_db)]=sha(direct_db);finals,_=read_db(direct_db);direct=[]
    for key,e in finals.items():
        i=e['identity']
        if i['condition']!='direct':continue
        cell=next(c for c in a['cells'] if c['issue']==i['issue'] and c['selector']==i['selector']);supplied={cid:initial[i['issue'],i['repetition'],cid]['text'] for cid in cell['candidate_ids']};prompt='Question: '+questions[i['issue']]+'\n'+templates['final_synthesis']+'\nContributions:\n'+json.dumps(supplied)
        assert e['prompt']==prompt and e['cap']==768 and (e['model_id'],e['revision'])==PINS['qwen'][:2] and e['seed']==seed_for('final',i['issue'],i['repetition'],selector=i['selector']) and not e['references_used']
        direct.append(key);borrow.append({'kind':'direct','source_id':key,'source_database':str(direct_db),'source_database_sha256':paths[str(direct_db)],'identity':i,'seed':e['seed'],'prompt_sha256':hashlib.sha256(e['prompt'].encode()).hexdigest(),'text_sha256':hashlib.sha256(e['text'].encode()).hexdigest(),'payload_sha256':digest(e),'new_generation':False})
    assert len(borrow)==350 and len(direct)==30
    # Reconstruct the complete actual scored protocol on its OWN original starts.
    logical_checks=0
    for cell in old['cells']:
        q,s=cell['issue'],cell['selector'];supplied={cid:oldinitial[q,cid]['text'] for cid in cell['candidate_ids']}
        for condition in ['private','ordinary']:
            for cid in cell['candidate_ids']:
                inputs=identified_inputs(supplied,cid,condition);assert list(inputs)==['contributions','facilitator','your_contribution_id'] and inputs['your_contribution_id']==cid
                prompt=prompt_identity(candidates[cid],m)+'\nQuestion: '+questions[q]+'\n'+templates['ordinary_update']+'\nInputs:\n'+json.dumps(inputs);assert prompt==old_updates[q,cid,None if condition=='private' else s,condition]['prompt'];logical_checks+=1
    codepaths=[CODE/n for n in ['confirm_explicit_prepare.py','confirm_explicit_runner.py','confirm_explicit_merge.py','confirm_explicit_launch.py','confirm_explicit_env.py','identified_inputs.py','facilitator_contract.py']]+[CODE.parent/'confirm_design.py']
    plan={'version':'replay-v3-replications-v1','development_only':True,'allowed_issues':a['allowed_issues'],'cells':a['cells'],'repetitions':[1,2],'conditions':['private','ordinary','direct'],'new_generation_conditions':['private','ordinary'],'temperature':.7,'top_p':.9,'max_input_tokens':8192,'rounds':1,'finalizer_family':'qwen','output_caps':{'initial':256,'update':256,'final':768},'source_material_sha256':{n:sha(ROOT/n) for n in ['persona-manifest.json','prompt-templates.json','questions-only.json']},'borrowed_database_sha256':paths,'source_protocol_sha256':sha(SCORED/'plan.json'),'source_a_plan_sha256':sha(A/'plan.json'),'code_sha256':{str(p):sha(p) for p in codepaths},'seed_schedule':'Same numerical per-request seeds as frozen implicit-identity new runs; borrowed actual seeds retained. New physical IDs use a distinct protocol namespace.','self_identity_field':'Append your_contribution_id after facilitator in every private/ordinary update input, exact measured replay-v3 protocol.','no_retagged_borrowed_generations':True,'borrowed_initial_records':320,'borrowed_direct_records':30,'expected_new_updates':508,'expected_new_final_readouts':60,'expected_new_calls':568,'expected_logical_endpoints':90,'reserved_questions_opened':False,'provider_API_calls':0,'measured_source_prompt_reconstruction_checks':logical_checks}
    assert sum(len(expected(plan,'update',f)) for f in ['qwen','mistral'])==508 and len(expected(plan,'final','qwen'))==60
    save_new(ROOT/'reuse-manifest.remote.json',{'records':borrow,'borrowed_initial':320,'borrowed_direct':30,'actual_new_generations':False});plan['reuse_manifest_sha256']=sha(ROOT/'reuse-manifest.remote.json');save_new(ROOT/'plan.json',plan)
    print(json.dumps({'prepared':True,'root':str(ROOT),'plan_sha256':sha(ROOT/'plan.json'),'reuse_manifest_sha256':plan['reuse_manifest_sha256'],'borrowed_initial':320,'borrowed_direct':30,'expected_new_updates':508,'expected_new_final_readouts':60,'expected_new_calls':568,'scored_protocol_actual_prompt_checks':logical_checks,'provider_API_calls':0}))

if __name__=='__main__':main()

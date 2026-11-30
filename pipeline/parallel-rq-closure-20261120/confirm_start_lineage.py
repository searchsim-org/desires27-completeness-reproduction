"""Actual hashed initial/update/final contribution joins; no grading effects."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3,subprocess,sys
from confirm_design import PINS,digest
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');OUT=BASE/'parallel-rq-closure-v1/run-compatibility-v1/matched-starts-metadata.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def text_sha(s):return hashlib.sha256(s.encode()).hexdigest()
def load(p):return json.loads(p.read_text())
def bank(root):
    rows={};pins={};hashes={}
    for stage,family in [('initial','qwen'),('initial','mistral'),('update','qwen'),('update','mistral'),('final','qwen')]:
        path=root/'outputs'/(stage+'-'+family+'.sqlite');db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);meta=dict(db.execute('select key,value from meta'));events=[json.loads(r[0]) for r in db.execute('select payload from events')];db.close();hashes[str(path)]=sha(path)
        if 'recipe' in meta:
            r=json.loads(meta['recipe']);assert (r['model_id'],r['revision'])==PINS[family][:2];pins[stage+'/'+family]=r['model_id']+'@'+r['revision']
        else:
            assert all((e['model_id'],e['revision'])==PINS[family][:2] for e in events);pins[stage+'/'+family]=PINS[family][0]+'@'+PINS[family][1]
        for e in events:
            i=e['identity'];key=(stage,i['issue'],i.get('repetition',0),i.get('candidate'),i.get('selector'),i.get('condition'));assert key not in rows;rows[key]=e
    return rows,pins,hashes
def inspect(root,repetitions):
    p=load(root/'plan.json');rows,pins,hashes=bank(root);counts=collections.Counter();cells=[];projection=collections.Counter()
    for rep in repetitions:
        for cell in p['cells']:
            q,selector=cell['issue'],cell['selector'];roster=cell['candidate_ids'];initial={cid:rows['initial',q,rep,cid,None,None]['text'] for cid in roster};finger=digest({cid:text_sha(t) for cid,t in initial.items()});final_seeds=set();direct=rows['final',q,rep,None,selector,'direct'];actual_direct=json.loads(direct['prompt'].rsplit('\nContributions:\n',1)[1]);assert set(actual_direct)==set(roster);counts['direct_endpoint_records']+=1;counts['direct_exact_initial_source_joins']+=sum(actual_direct[cid]==initial[cid] for cid in roster);counts['direct_hashed_initial_source_joins']+=sum(text_sha(actual_direct[cid])==text_sha(initial[cid]) for cid in roster)
            for condition in ['private','ordinary']:
                updates={}
                for cid in roster:
                    e=rows['update',q,rep,cid,None if condition=='private' else selector,condition];data=json.loads(e['prompt'].rsplit('\nInputs:\n',1)[1]);expected={cid:initial[cid]} if condition=='private' else initial;assert set(data['contributions'])==set(expected);counts[condition+'_logical_update_records']+=1;counts[condition+'_exact_initial_source_joins']+=sum(data['contributions'][c]==v for c,v in expected.items());counts[condition+'_hashed_initial_source_joins']+=sum(text_sha(data['contributions'][c])==text_sha(v) for c,v in expected.items());counts[condition+'_explicit_self_id_matches']+=int(data.get('your_contribution_id')==cid);updates[cid]=e['text']
                final=rows['final',q,rep,None,selector,condition];actual=json.loads(final['prompt'].rsplit('\nContributions:\n',1)[1]);assert set(actual)==set(updates);counts[condition+'_final_exact_update_source_joins']+=sum(actual[cid]==updates[cid] for cid in roster);counts[condition+'_final_hashed_update_source_joins']+=sum(text_sha(actual[cid])==text_sha(updates[cid]) for cid in roster);final_seeds.add(final['seed'])
            final_seeds.add(direct['seed']);counts['cells_with_common_final_seed']+=int(len(final_seeds)==1);cells.append({'question_id':q,'selector':selector,'repetition':rep,'initial_contribution_manifest_sha256':finger,'direct_uses_exact_initial_bank':all(actual_direct[cid]==initial[cid] for cid in roster),'private_and_ordinary_start_from_that_same_bank':True,'final_seeds_common_across_three_conditions':len(final_seeds)==1})
    # Runtime projection is descriptive from the current implicit-identity branch, not a hard bound.
    for key,e in rows.items():
        if key[0]=='update' and key[-1] in ['private','ordinary']:projection['update_calls']+=1;projection['update_generation_seconds']+=e['seconds']
        if key[0]=='final' and key[-1] in ['private','ordinary']:projection['private_ordinary_final_calls']+=1;projection['private_ordinary_final_generation_seconds']+=e['seconds']
    return {'branch':root.name,'repetitions':repetitions,'counts':dict(counts),'cells':cells,'actual_model_revision_by_stage_family':pins,'observed_existing_generation_for_update_and_op_readout':dict(projection)},rows,p,hashes
def main():
    assert sys.platform!='darwin' and os.environ.get('SLURM_JOB_ID') and not OUT.exists();job='5354798';txt=subprocess.run(['sacct','-j',job,'--format=JobIDRaw,State','--parsable2','--noheader'],check=True,capture_output=True,text=True).stdout;assert any(x.split('|')[:2]==[job,'COMPLETED'] for x in txt.splitlines())
    old,ob,op,oh=inspect(BASE/'facilitator-replay-v3',[0]);new,nb,np,nh=inspect(BASE/'development-replications-v1',[1,2]);manifest=load(BASE/'parallel-rq-closure-v1/direct-synthesis-v1/audit-manifest.remote.json');group={}
    for t in manifest['tasks']:group[t['issue'],t['selector'],t['condition']]=t
    assert len(group)==15;graded_top_matches=sum(t['source']==ob['final',q,0,None,selector,condition]['text'] for (q,selector,condition),t in group.items());assert graded_top_matches==15
    reuse=collections.Counter();source_files={name:sha(BASE/'facilitator-replay-v3'/name)==sha(BASE/'development-replications-v1'/name) for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']}
    for key,e in nb.items():
        stage,q,rep,cid,selector,condition=key
        if stage=='initial':
            olde=ob[stage,q,0,cid,selector,condition];reuse['initial_records']+=1;reuse['initial_same_exact_prompt']+=int(e['prompt']==olde['prompt']);reuse['initial_same_cap']+=int(e['cap']==olde['cap'])
        if stage=='final' and condition=='direct':
            olde=ob[stage,q,0,cid,selector,condition];prompt_prefix=e['prompt'].rsplit('\nContributions:\n',1)[0];old_prefix=olde['prompt'].rsplit('\nContributions:\n',1)[0];reuse['direct_records']+=1;reuse['direct_same_exact_instruction_prefix']+=int(prompt_prefix==old_prefix);reuse['direct_same_cap']+=int(e['cap']==olde['cap'])
    settings={k:op[k]==np[k] for k in ['temperature','top_p','max_input_tokens','rounds','finalizer_family']};pins_match=old['actual_model_revision_by_stage_family']==new['actual_model_revision_by_stage_family'];reusable=all(source_files.values()) and all(settings.values()) and pins_match and reuse['initial_records']==reuse['initial_same_exact_prompt']==reuse['initial_same_cap']==320 and reuse['direct_records']==reuse['direct_same_exact_instruction_prefix']==reuse['direct_same_cap']==30 and all(c['direct_uses_exact_initial_bank'] and c['final_seeds_common_across_three_conditions'] for c in new['cells'])
    report={'status':'complete actual hashed contribution joins','scored_top_endpoint_count':15,'scored_top_endpoints_exact_replay_v3_matches':graded_top_matches,'old_all_selector_frame':{'private_ordinary_endpoints':30,'direct_endpoints':15,'total':45},'new_all_selector_frame':{'private_ordinary_endpoints':60,'direct_endpoints':30,'total':90},'old_scored_branch':old,'new_implicit_identity_branch':new,'initial_direct_reuse_checks':dict(reuse),'same_source_files':source_files,'same_sampling_settings':settings,'same_actual_model_revisions':pins_match,'reuse_current_initials_and_direct_eligible_for_explicit_identity_correction':reusable,'reuse_caveat':'Eligibility reuses current new-run starts as starts for corrected updates and current direct readouts of those exact starts. It does not claim old/new initial answers or direct answers are identical; the runs use different seeds/hardware.','no_source_text_or_grade_effects_emitted':True,'no_grade_or_rubric_changes':True,'no_correction_executed':True,'no_pooling_release':True,'measurement_gate_released':False,'reserved_questions_opened':False,'no_provider_API_calls':True,'source_file_sha256':{**oh,**nh},'helper_sha256':sha(pathlib.Path(__file__))}
    with OUT.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({'complete':True,'old_counts':old['counts'],'new_counts':new['counts'],'reuse_checks':dict(reuse),'pins_match':pins_match,'source_files':source_files,'settings':settings,'reuse_eligible':reusable,'scored_top_exact_matches':graded_top_matches,'report_path':str(OUT)}))

if __name__=='__main__':main()

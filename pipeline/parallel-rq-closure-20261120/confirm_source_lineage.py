"""Append-only metadata diagnosis of failed original source equality. No scores."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3,subprocess,sys
from confirm_design import digest
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');OUT=BASE/'parallel-rq-closure-v1/run-compatibility-v1/source-lineage-diagnostic.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def states_closed(ids):
    txt=subprocess.run(['sacct','-j',','.join(ids),'--format=JobIDRaw,State','--parsable2','--noheader'],check=True,capture_output=True,text=True).stdout;states={r[0]:r[1] for r in (x.split('|') for x in txt.splitlines()) if r[0] in ids};assert set(states)==set(ids) and all(s=='COMPLETED' for s in states.values());return states
def classification(a,b):
    if a==b:return 'exact'
    if a.strip()==b.strip():return 'strip_only'
    line=lambda s:s.replace('\r\n','\n').replace('\r','\n')
    if line(a)==line(b):return 'newline_only'
    if ' '.join(a.split())==' '.join(b.split()):return 'whitespace_only'
    if a.startswith(b) or b.startswith(a):return 'exact_prefix_difference'
    if a.strip().startswith(b.strip()) or b.strip().startswith(a.strip()):return 'stripped_prefix_difference'
    return 'content_difference'
def records(root,stage,family):
    path=root/'outputs'/(stage+'-'+family+'.sqlite');db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);rows={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};meta=dict(db.execute('select key,value from meta'));db.close();return rows,meta,path
def main():
    assert sys.platform!='darwin' and os.environ.get('SLURM_JOB_ID') and not OUT.exists()
    closed=states_closed(['5354798','5354596']);failed=OUT.parent/'compatibility-aggregate.json';failed_sha=sha(failed);manifestpath=BASE/'parallel-rq-closure-v1/direct-synthesis-v1/audit-manifest.remote.json';manifest=load(manifestpath);references={r['id']:r for r in manifest['references']};audit_tasks=manifest['tasks'];assert len(audit_tasks)==837
    oldplanpath=BASE/'graded-matching-v1/plan.remote.json';directplanpath=BASE/'parallel-rq-closure-v1/direct-synthesis-v1/plan.remote.json';tasks=load(oldplanpath)['tasks']+load(directplanpath)['tasks'];assert len(tasks)==2511
    groups=collections.defaultdict(list);reference_consistency=True
    for t in tasks:
        r=references[t['map_id']];reference_consistency &= t['issue']==r['issue'] and t['reference_id']==r['reference_id'] and t['fold']==r['fold'] and hashlib.sha256(r['question'].encode()).hexdigest()==r['issue'];groups[t['issue'],t['selector'],t['condition']].append(t)
    assert len(groups)==45 and all(len({t['source_id'] for t in tt})==len({t['source'] for t in tt})==1 for tt in groups.values())
    legacy_path=BASE/'rq-development-closure-v1/single-case-census-v1/plan.remote.json';legacy=load(legacy_path);legacy_tasks={t['task_id']:t for t in legacy['tasks']};branches={};hashes={str(manifestpath):sha(manifestpath),str(legacy_path):sha(legacy_path),str(failed):failed_sha};hardware=[]
    for name in ['interaction-development-v1','facilitator-replay-v3']:
        root=BASE/name;events,meta,path=records(root,'final','qwen');hashes[str(path)]=sha(path);by={(e['identity']['issue'],e['identity']['selector'],e['identity']['condition']):e for e in events.values()};caseclasses=collections.Counter();endpointclasses=collections.Counter();bycondition=collections.defaultdict(collections.Counter);joins=collections.Counter()
        for key,tt in groups.items():
            t=tt[0];event=by[key];cl=classification(t['source'],event['text']);caseclasses[cl]+=len(tt);endpointclasses[cl]+=1;bycondition[key[2]][cl]+=len(tt)
            source_key=digest(event['identity']);oldsource=legacy['sources'].get(source_key);joins['identity_key_present_in_legacy_sources']+=int(oldsource is not None)
            if oldsource is not None:
                joins['legacy_task_id_equals_graded_source_id']+=int(oldsource['task_id']==t['source_id']);oldtask=legacy_tasks[oldsource['task_id']];joins['legacy_public_source_equals_graded_source']+=int(oldtask['public']['source']==t['source']);joins['generation_equals_legacy_public_source']+=int(event['text']==oldtask['public']['source'])
        branches[name]={'natural_pair_classification':dict(caseclasses),'unique_endpoint_classification':dict(endpointclasses),'by_condition_pair_counts':{k:dict(v) for k,v in bycondition.items()},'identity_join_counts_of45':dict(joins)}
    input_shapes={};cross_update_comparison=collections.Counter();all_banks={};all_plans={};caps={};models={}
    for name in ['interaction-development-v1','facilitator-replay-v3','development-replications-v1']:
        root=BASE/name;shape=collections.Counter();physical=0;bank={};generation={};plan=load(root/'plan.json');all_plans[name]=plan;caps[name]=collections.defaultdict(collections.Counter);models[name]=collections.defaultdict(collections.Counter)
        for stage,family in [('initial','qwen'),('initial','mistral'),('update','qwen'),('update','mistral'),('final','qwen')]:
            events,meta,path=records(root,stage,family);hashes[str(path)]=sha(path)
            if 'recipe' in meta:
                recipe=json.loads(meta['recipe']);models[name][stage+'/'+family][recipe['model_id']+'@'+recipe['revision']]+=len(events)
            else:
                for e in events.values():models[name][stage+'/'+family][e['model_id']+'@'+e['revision']]+=1
            for e in events.values():
                i=e['identity'];key=(stage,i['issue'],i.get('repetition',0),i.get('candidate'),i.get('selector'),i.get('condition'));generation[key]=e;caps[name][stage][str(e['cap'])]+=1
            if 'model_load' in meta:hardware.append({'branch':name,'stage':stage,'family':family,**json.loads(meta['model_load'])})
            if 'merge_provenance' in meta:
                for src in json.loads(meta['merge_provenance']):
                    p=root/'outputs'/src['file'];assert sha(p)==src['sha256'];db=sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True);sm=dict(db.execute('select key,value from meta'));db.close()
                    if 'model_load' in sm:hardware.append({'branch':name,'stage':stage,'family':family,**json.loads(sm['model_load'])})
            if stage=='update':
                for e in events.values():
                    if e['identity']['condition'] not in ['ordinary','private']:continue
                    data=json.loads(e['prompt'].rsplit('\nInputs:\n',1)[1]);has='your_contribution_id' in data;shape['with_explicit_self_id' if has else 'without_explicit_self_id']+=1;shape['explicit_id_matches_candidate']+=int(has and data['your_contribution_id']==e['identity']['candidate']);physical+=1;bank[digest(e['identity'])]=(e,data)
        input_shapes[name]={'physical_private_ordinary_updates':physical,'counts':dict(shape)}
        all_banks[name]=generation
        if name=='interaction-development-v1':first_bank=bank
        elif name=='facilitator-replay-v3':
            for key,(e,data) in bank.items():
                if key not in first_bank:cross_update_comparison['missing_identity']+=1;continue
                old,olddata=first_bank[key];dd=dict(data);dd.pop('your_contribution_id',None);cross_update_comparison['same_identity']+=1;cross_update_comparison['same_input_after_removing_explicit_self_id']+=int(olddata==dd);cross_update_comparison['same_pre_inputs_prompt']+=int(e['prompt'].rsplit('\nInputs:\n',1)[0]==old['prompt'].rsplit('\nInputs:\n',1)[0]);cross_update_comparison['same_generation_seed']+=int(e['seed']==old['seed'])
    replaybank=all_banks['facilitator-replay-v3'];newbank=all_banks['development-replications-v1'];new_to_replay=collections.Counter()
    for key,e in newbank.items():
        stage,issue,rep,cid,selector,condition=key;oldkey=(stage,issue,0,cid,selector,condition)
        if stage=='update' and condition not in ['ordinary','private']:continue
        if stage=='final' and condition not in ['ordinary','private','direct']:continue
        old=replaybank[oldkey];new_to_replay[stage+'_records']+=1;new_to_replay[stage+'_same_cap']+=int(e['cap']==old['cap'])
        if stage=='initial':new_to_replay['initial_exact_prompt_match']+=int(e['prompt']==old['prompt'])
        elif stage=='update':
            a=json.loads(e['prompt'].rsplit('\nInputs:\n',1)[1]);b=json.loads(old['prompt'].rsplit('\nInputs:\n',1)[1]);new_to_replay['update_same_before_inputs_prompt']+=int(e['prompt'].rsplit('\nInputs:\n',1)[0]==old['prompt'].rsplit('\nInputs:\n',1)[0]);new_to_replay['update_same_contribution_id_set']+=int(set(a['contributions'])==set(b['contributions']));new_to_replay['update_same_key_set_after_removing_explicit_self_id']+=int(set(a)==set(b)-{'your_contribution_id'})
        else:
            new_to_replay['final_same_before_contributions_prompt']+=int(e['prompt'].split('\nContributions:\n',1)[0]==old['prompt'].split('\nContributions:\n',1)[0])
    rp=all_plans['facilitator-replay-v3'];np=all_plans['development-replications-v1'];rosters=lambda p:{(c['issue'],c['selector']):c['candidate_ids'] for c in p['cells']};protocol_metadata={'same_rosters_and_order':rosters(rp)==rosters(np),'same_source_file_hashes':{name:sha(BASE/'facilitator-replay-v3'/name)==sha(BASE/'development-replications-v1'/name) for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']},'same_recorded_sampling_settings':{key:rp[key]==np[key] for key in ['temperature','top_p','max_input_tokens','rounds','finalizer_family']},'same_recorded_common_caps':{key:rp['output_caps'][key]==np['output_caps'][key] for key in ['initial','update','final']},'actual_new_to_scored_branch_record_checks':dict(new_to_replay)}
    shared_initial={f:sha(BASE/'interaction-development-v1/outputs'/('initial-'+f+'.sqlite'))==sha(BASE/'facilitator-replay-v3/outputs'/('initial-'+f+'.sqlite')) for f in ['qwen','mistral']}
    replay_plan=load(BASE/'facilitator-replay-v3/plan.json');recovery=load(BASE/'facilitator-replay-v3/recovery-summary.json');code_hashes={name:sha(BASE/'five-milestones-code'/name)==value for name,value in recovery['code_sha256'].items()};hashes[str(BASE/'facilitator-replay-v3/plan.json')]=sha(BASE/'facilitator-replay-v3/plan.json');hashes[str(BASE/'facilitator-replay-v3/recovery-summary.json')]=sha(BASE/'facilitator-replay-v3/recovery-summary.json')
    assert sha(failed)==failed_sha
    report={'status':'closed metadata-only source-lineage diagnosis','closed_jobs':closed,'failed_report_sha256_unchanged':failed_sha,'reference_identity_join_passed':reference_consistency,'source_groups':45,'private_ordinary_source_groups':30,'direct_source_groups':15,'natural_pairs':2511,'branches':branches,'update_input_shape_metadata':input_shapes,'v1_to_replay_update_comparison':dict(cross_update_comparison),'new_to_scored_branch_protocol_metadata':protocol_metadata,'actual_cap_counts':{k:{s:dict(v) for s,v in vv.items()} for k,vv in caps.items()},'actual_model_revision_counts':{k:{s:dict(v) for s,v in vv.items()} for k,vv in models.items()},'replay_initials_exactly_shared_with_v1':shared_initial,'replay_code_hash_checks':code_hashes,'legacy_recorded_generation_version':legacy.get('generation',{}).get('version'),'replay_recorded_version':replay_plan['version'],'replay_recorded_self_identity_policy':replay_plan.get('replay',{}).get('self_identity'),'replay_recorded_baseline_outputs_reused':replay_plan.get('replay',{}).get('baseline_outputs_reused'),'actual_hardware_records':hardware,'no_grade_effects_read_or_emitted':True,'no_source_strings_or_quotes_emitted':True,'failed_compatibility_report_preserved':True,'no_pooling_release':True,'measurement_gate_released':False,'reserved_questions_opened':False,'no_provider_API_calls':True,'manuscript_modified':False,'overleaf_synced':False,'source_file_sha256':hashes,'helper_sha256':sha(pathlib.Path(__file__))}
    with OUT.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({'complete':True,'branches':branches,'update_input_shape_metadata':input_shapes,'v1_to_replay_update_comparison':dict(cross_update_comparison),'new_to_scored_branch_protocol_metadata':protocol_metadata,'reference_identity_join_passed':reference_consistency,'report_path':str(OUT),'no_grade_effects_read_or_emitted':True}))

if __name__=='__main__':main()

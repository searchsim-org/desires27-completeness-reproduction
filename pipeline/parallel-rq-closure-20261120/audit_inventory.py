"""Read-only paid-call inventory and frozen paired audit preparation. No API client calls.

Run on the cluster in Slurm. Participant text and raw case packets never leave the server.
"""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,random,statistics,sys

BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
GRADED=BASE/'graded-matching-v1'
FINAL=GRADED/'literal-completion-v1/positive-class-audit-v1'
API=BASE.parent/'frontier-followup-20261117'
OUT=BASE/'parallel-rq-closure-v1/audit-preparation-v2'
DIRECT=BASE/'parallel-rq-closure-v1/direct-synthesis-v1'


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def grade_schema():
    return {'type':'object','properties':{'v':{'type':'string','enum':['F','P','A','U']},'r':{'type':'array','items':{'type':'array','items':{'anyOf':[{'type':'integer'},{'type':'string','enum':['E','P','M','C','U']}]}}},'w':{'anyOf':[{'type':'null'},{'type':'array','items':{'type':'integer'}}]}},'required':['v','r','w'],'additionalProperties':False}


def body(prompt,cap=512,structured=True):
    config={'effort':'low'}
    if structured:config['format']={'type':'json_schema','schema':grade_schema()}
    return {'model':'claude-sonnet-5-5','max_tokens':cap,'messages':[{'role':'user','content':prompt}],'output_config':config}


def known_request_candidates(tid,prompt):
    qid=digest(['grade',tid])
    native=body(prompt,256,False);tag='graded-matching-v1:'+qid
    yield {'kind':'original_graded','body':native,'key':digest([tag,native]),'path':API/'calls'/(digest([tag,native])+'.json')}
    for ident,cap,root,kind in [(qid,512,GRADED/'format-recovery-v1','capped_record_recovery'),('literal-completion:'+tid,512,GRADED/'literal-completion-v1','literal_completion'),('positive-class:'+tid,128,FINAL,'positive_class')]:
        b=body(prompt,cap,True);key=digest(['graded-format-recovery-v1',ident,b])
        yield {'kind':kind,'body':b,'key':key,'path':root/'raw.remote'/(key+'.json')}


def audit_design(plan,measure,misses_per_question=3,full_census=False):
    """Census positive-any reference units, SRS negatives; both endpoints every time."""
    cells=collections.defaultdict(dict)
    for t in plan['tasks']:
        if t['selector']=='top_individual':cells[t['fold'],t['reference_id']][t['condition']]=t
    cases=[];strata=[]
    if full_census:
        conditions=sorted({t['condition'] for t in plan['tasks'] if t['selector']=='top_individual'})
        for fold in range(5):
            rr=[(rid,pair) for (f,rid),pair in sorted(cells.items()) if f==fold]
            strata.append({'fold':fold,'stratum':'all_original_reference_units','population':len(rr),'sample':len(rr),'reference_inclusion_probability':1.})
            for rid,pair in rr:
                assert sorted(pair)==conditions
                for condition in conditions:
                    t=pair[condition];grade=measure['deepseek'].get(t['id'],{}).get('grade','pending_direct_primary')
                    cases.append({'task_id':t['id'],'map_id':t['map_id'],'fold':fold,'reference_id':rid,'condition':condition,'stratum':'all_original_reference_units','primary_grade':grade})
        return cases,strata
    for fold in range(5):
        present=[];absent=[]
        for (f,rid),pair in sorted(cells.items()):
            if f!=fold:continue
            assert set(pair)=={'ordinary','private'}
            (present if any(measure['deepseek'][t['id']]['grade']=='F' for t in pair.values()) else absent).append(rid)
        chosen=list(absent) if full_census else random.Random(202611201201+fold).sample(absent,min(misses_per_question,len(absent)))
        strata.extend([{'fold':fold,'stratum':'primary_full_in_either_endpoint','population':len(present),'sample':len(present),'reference_inclusion_probability':1.0},
            {'fold':fold,'stratum':'neither_endpoint_primary_full','population':len(absent),'sample':len(chosen),'reference_inclusion_probability':len(chosen)/len(absent) if absent else None}])
        for rid in present+chosen:
            pair=cells[fold,rid];stratum='primary_full_in_either_endpoint' if rid in present else 'neither_endpoint_primary_full'
            for condition in ['ordinary','private']:
                t=pair[condition]
                cases.append({'task_id':t['id'],'map_id':t['map_id'],'fold':fold,'reference_id':rid,'condition':condition,'stratum':stratum,'primary_grade':measure['deepseek'][t['id']]['grade']})
    return cases,strata


def main():
    assert os.environ.get('SLURM_JOB_ID') and sys.platform!='darwin','Raw processing must remain remote'
    sys.path.insert(0,str(BASE/'graded-matching-code-v1'))
    import run,rubric,normalize_absent
    assert not OUT.exists();OUT.mkdir(parents=True)
    manifest_path=DIRECT/'audit-manifest.remote.json';assert manifest_path.exists(),'Direct agent immutable manifest must exist before audit preparation'
    plan=json.loads(manifest_path.read_text());assert len(plan['tasks'])==837 and len(plan['references'])==279
    measure=json.loads((FINAL/'measurement.remote.json').read_text());maps_path=pathlib.Path(plan['maps_path']);assert sha(maps_path)==plan['maps_sha256']
    assert hashlib.sha256(rubric.GRADE.encode()).hexdigest()==plan['grade_rubric_sha256']
    maps=json.loads(maps_path.read_text());refs={r['id']:r for r in plan['references']};tasks={t['id']:t for t in plan['tasks']}
    ledger=json.loads((API/'pilot-budget.json').read_text());ledger_hash=sha(API/'pilot-budget.json')
    cases,strata=audit_design(plan,measure,full_census=True);cache=[];requests=[];graded_secondary=[]
    for row in cases:
        t=tasks[row['task_id']];r=refs[t['map_id']];mm=maps[t['map_id']]['map'];prompt=run.grade_prompt(r,t,mm);target=body(prompt);hits=[]
        for c in known_request_candidates(t['id'],prompt):
            entry=ledger['calls'].get(c['key'])
            if not entry or entry.get('status')!='completed' or not c['path'].exists():continue
            raw=json.loads(c['path'].read_text())
            if 'prompt' in raw and raw['prompt']!=prompt:raise AssertionError('Cached prompt mismatch')
            capped=raw.get('stop') in ['max_tokens','length']
            if capped:
                if measure['sonnet'].get(t['id'],{}).get('grade')!='U':continue
                v={'grade':'U','valid':False}
            else:v=rubric.grade_result(raw.get('text',''),t['source'],len(mm['required']))
            if not v['valid']:
                if not capped:
                    candidate=dict(raw,state='measured');v=normalize_absent.normalize(candidate,t['source'],len(mm['required'])) or v
            if not v.get('valid'):
                prior=measure['sonnet'].get(t['id'])
                if prior is None or prior.get('grade')!='U':continue
                # An already completed but inconsistent/unclear Sonnet attempt is
                # retained as unresolved and routed to Opus, never asked again.
                v={'grade':'U','valid':False}
            hits.append({'kind':c['kind'],'request_key':c['key'],'request_body_sha256':digest(c['body']),'target_body_identical':c['body']==target,'grade':v['grade'],'parsed_valid':v.get('valid',False),
                'served_model':raw.get('served_model') or raw.get('raw',{}).get('model'),'stop':raw.get('stop'),'preserved_unresolved_attempt':not v.get('valid',False),'raw_path':str(c['path']),'raw_sha256':sha(c['path'])})
        exact=[h for h in hits if h['target_body_identical']]
        # Same semantic prompt and a completed compatible grade may be retained even
        # when a prior output allowance/envelope differed. Never rerun a valid vote.
        retained=sorted(hits,key=lambda h:(not h['parsed_valid'],not h['target_body_identical'],h['kind']))[:1]
        cache.append(dict(row,verified_completed_candidates=hits,exact_target_cache=exact,retained_same_criterion=retained))
        requests.append(dict(row,body=target,body_sha256=digest(target),cached_request_key=retained[0]['request_key'] if retained else None,
            cached_grade=retained[0]['grade'] if retained else None,cached_transport=retained[0]['kind'] if retained else None))
        if t['id'] in measure['sonnet']:graded_secondary.append(dict(row,secondary_grade=measure['sonnet'][t['id']]['grade'],exact_target_cache=bool(exact)))
    # Independently judged earlier instruments are evidence of method sensitivity only.
    oldroot=BASE/'rq-development-closure-v1';oldplan=json.loads((oldroot/'plan.remote.json').read_text());oldtasks={t['task_id']:t for t in oldplan['tasks']}
    target_pairs={(t['source_id'],t['reference_id']):t for t in plan['tasks'] if t['selector']=='top_individual'}
    legacy=[]
    def add_legacy(tid,rid,value,model,instrument):
        if type(value) is not bool or (tid,rid) not in target_pairs:return
        t=target_pairs[tid,rid];old=oldtasks[tid];reference=next(r['text'] for r in old['public']['references'] if r['id']==rid);ref=refs[t['map_id']]
        assert old['public']['source']==t['source'] and reference==ref['reference'],'Legacy pair identity mismatch'
        primary=measure['deepseek'].get(t['id'],{}).get('grade','pending_direct_primary');now_full=None if primary in ['U','pending_direct_primary'] else primary=='F'
        legacy.append({'task_id':t['id'],'fold':t['fold'],'condition':t['condition'],'instrument':instrument,'model':model,'full_vote':value,'primary_grade':primary,'contradicts_primary_full':now_full is not None and value!=now_full,
            'exchangeable_with_current_request':False,'reason':_prompt('parallel-rq-closure-20261120', 'audit_inventory.125.63')})
    for root,name in [(oldroot,'initial_full_source_audit'),(oldroot/'single-case-census-v1','single_pair_census_audit')]:
        selected=json.loads((root/'audit-selection.remote.json').read_text());votes=json.loads((root/'audit-summary.json').read_text())['results'];assert len(selected)==len(votes)
        for a,v in zip(selected,votes):add_legacy(a['task_id'],a['reference_id'],v.get('secondary'),'claude-sonnet-5-5',name)
    resolution=BASE/'matching-resolution-v1';rp=json.loads((resolution/'plan.remote.json').read_text())
    for r in rp['requests']:
        if r['kind']=='control' or not r['model'].startswith('claude'):continue
        fp=resolution/'decisions.remote'/(r['id']+'.json')
        if not fp.exists():continue
        d=json.loads(fp.read_text());meta=r['metadata']
        if r['kind']=='probability':value=d.get('value') if not d.get('capped') else None
        else:
            v=d.get('diagnosis',{}).get('v') if d.get('valid_structure') and not d.get('capped') else None
            value=True if v=='full' else False if v in ['partial','absent'] else None
        add_legacy(meta['task_id'],meta['reference_id'],value,r['model'],'matching_resolution_'+r['kind'])
    # Sensitivity uses any observed legacy contradiction as unknown full status, not adjudicated correction.
    primarysets={t['id']:({0,1} if measure['deepseek'].get(t['id'],{}).get('grade','U')=='U' else {int(measure['deepseek'][t['id']]['grade']=='F')}) for t in target_pairs.values()}
    contradicted={r['task_id'] for r in legacy if r['contradicts_primary_full']};sensitivity={k:({0,1} if k in contradicted else v) for k,v in primarysets.items()};frontier_plus_legacy={}
    for tid,vv in primarysets.items():
        dg=measure['deepseek'].get(tid,{}).get('grade','U');sg=measure['sonnet'].get(tid,{}).get('grade')
        if dg=='U' or sg=='U':base={0,1}
        elif sg is not None:base={int(dg=='F'),int(sg=='F')}
        else:base=set(vv)
        frontier_plus_legacy[tid]={0,1} if tid in contradicted else base
    folds=[];current_folds=[]
    byref=collections.defaultdict(dict)
    for t in target_pairs.values():byref[t['fold'],t['reference_id']][t['condition']]=t['id']
    for fold in range(5):
        vv=[];cc=[]
        for (f,rid),pair in byref.items():
            if f==fold:
                a,b=sensitivity[pair['ordinary']],sensitivity[pair['private']];vv.append((min(a)-max(b),max(a)-min(b)))
                a,b=frontier_plus_legacy[pair['ordinary']],frontier_plus_legacy[pair['private']];cc.append((min(a)-max(b),max(a)-min(b)))
        folds.append({'fold':fold,'reference_count':len(vv),'lower_pp':100*statistics.mean(v[0] for v in vv),'upper_pp':100*statistics.mean(v[1] for v in vv)})
        current_folds.append({'fold':fold,'reference_count':len(cc),'lower_pp':100*statistics.mean(v[0] for v in cc),'upper_pp':100*statistics.mean(v[1] for v in cc)})
    point=json.loads((FINAL/'report.json').read_text());cost_each=point['independent_audit']['positive_class_check']['spent']/8
    exact_count=sum(bool(c['exact_target_cache']) for c in cache);retained_count=sum(bool(c['retained_same_criterion']) for c in cache);bound={'uncached_target_requests':len(requests)-retained_count,'observed_historical_usd_per_case':cost_each,'projected_usd':(len(requests)-retained_count)*cost_each,'with25pct_buffer_usd':(len(requests)-retained_count)*cost_each*1.25,'stage_caps':{'sonnet':3.5,'opus':1.5},'stage_total':5.,'not_a_new_authorization':True}
    summary={'status':'prepared; no paid requests made','providers':ledger['providers'],'audit_reference_units':len({(r['fold'],r['reference_id']) for r in cases}),'audit_pairs':len(cases),'strata':strata,
        'primary_full_pairs_in_existing_conditions':sum(measure['deepseek'].get(t['id'],{}).get('grade')=='F' for t in target_pairs.values()),'exact_target_body_cache_pairs':exact_count,'retained_same_criterion_pairs':retained_count,'same_prompt_different_envelope_pairs':sum(any(not x['target_body_identical'] for x in c['verified_completed_candidates']) for c in cache),
        'existing_current_graded_secondary_pairs_in_design':len(graded_secondary),'current_primary_full_pairs_with_existing_secondary':sum(measure['deepseek'].get(t['id'],{}).get('grade')=='F' and t['id'] in measure['sonnet'] for t in target_pairs.values()),'preserved_unresolved_prior_attempts':sum(bool(c['retained_same_criterion']) and not c['retained_same_criterion'][0]['parsed_valid'] for c in cache),'legacy_frontier_pairs':len(legacy),'legacy_contradicted_primary_pairs':len(contradicted),
        'legacy_only_primary_sensitivity':{'lower_pp':statistics.mean(r['lower_pp'] for r in folds),'upper_pp':statistics.mean(r['upper_pp'] for r in folds),'folds':folds,'not_accuracy_or_current_judge_validation':True},
        'current_frontier_plus_legacy_sensitivity':{'lower_pp':statistics.mean(r['lower_pp'] for r in current_folds),'upper_pp':statistics.mean(r['upper_pp'] for r in current_folds),'folds':current_folds,'not_accuracy_or_current_judge_validation':True},'cost':bound,
        'no_API_calls':True,'ledger_modified':False,'reserved_questions_opened':False,'raw_processing_remote':True,'manuscript_modified':False,'overleaf_synced':False}
    summary['ledger_snapshot_sha256']=ledger_hash
    summary['ledger_changed_while_reading']=sha(API/'pilot-budget.json')!=ledger_hash
    summary['ledger_concurrency_note']='This script performs no ledger writes. Other authorized workstreams may change the shared ledger concurrently.'
    (OUT/'audit-requests.remote.json').write_text(json.dumps(requests,indent=2));(OUT/'audit-cache.remote.json').write_text(json.dumps(cache,indent=2));(OUT/'audit-legacy.remote.json').write_text(json.dumps(legacy,indent=2));(OUT/'audit-summary.json').write_text(json.dumps(summary,indent=2))
    (OUT/'audit-freeze.json').write_text(json.dumps({'selection':strata,'request_sha256':digest(requests),'parent_plan_sha256':sha(GRADED/'plan.remote.json'),'audit_manifest_sha256':sha(manifest_path),'code_sha256':sha(pathlib.Path(__file__)),'cache_rule':'Retain completed uncapped same-model exact-semantic-prompt compatible parsed votes; record output envelope separately. Genuine unresolved votes are not rerun. Same-source legacy evidence stays separate.','paid_execution_authorized':False,'preferred_design':'All279reference units, Top ordinary/private/direct; no reference sampling'},indent=2))
    print(json.dumps(summary))


if __name__=='__main__':main()

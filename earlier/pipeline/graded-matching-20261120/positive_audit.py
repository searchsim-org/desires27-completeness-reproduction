"""Fixed positive-class check closes the audit's lack of full examples; no new conditions."""
import collections,json,os,random,statistics,hashlib
import run,rubric,recover_format,analyze_results
OLD=run.OUT;SRC=OLD/'literal-completion-v1';DEST=SRC/'positive-class-audit-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID') and not DEST.exists();DEST.mkdir();(DEST/'raw.remote').mkdir()
    p=json.loads((OLD/'plan.remote.json').read_text());m=json.loads((SRC/'measurement.remote.json').read_text());maps=json.loads((SRC/'maps.remote.json').read_text());refs={r['id']:r for r in p['references']}
    qs=random.Random(202611201010).sample(range(5),4);sample=[];strata=[]
    for fold in qs:
        for grade in ['F','P']:
            pool=sorted(t['id'] for t in p['tasks'] if t['fold']==fold and m['deepseek'][t['id']]['grade']==grade and t['id'] not in m['sonnet']);assert pool
            tid=random.Random(202611201011+fold*2+int(grade=='F')).choice(pool);sample.append((tid,grade));strata.append({'fold':fold,'primary_grade':grade,'population':len(pool),'sample':1,'question_inclusion_probability':.8})
    freeze={'cases':8,'full':4,'partial':4,'strata':strata,'cap':.044,'selection':'Fixed random4 of5 questions, one probability-sampled primary full and partial case per question, excluding previous secondary judgments. Not selected by RQ sign or condition.',
        'motivation':'The complete-reference audit contained no primary full examples. This supplemental positive-class audit checks that missing category. No population precision claim from eight cases.'}
    run.save(DEST/'audit-freeze.json',freeze);budget={'spent':0.,'requests':{}};recover_format.DEST=DEST;recover_format.CAP=.044
    schema={'type':'object','properties':{'v':{'type':'string','enum':['F','P','A','U']},'r':{'type':'array','items':{'type':'array','items':{'anyOf':[{'type':'integer'},{'type':'string','enum':['E','P','M','C','U']}]}}},'w':{'anyOf':[{'type':'null'},{'type':'array','items':{'type':'integer'}}]}},'required':['v','r','w'],'additionalProperties':False}
    results=[]
    for tid,grade in sample:
        t=next(t for t in p['tasks'] if t['id']==tid);mm=maps[t['map_id']]['map'];body={'model':'claude-sonnet-5-5','max_tokens':128,'messages':[{'role':'user','content':run.grade_prompt(refs[t['map_id']],t,mm)}],'output_config':{'effort':'low','format':{'type':'json_schema','schema':schema}}}
        raw=recover_format.call(body,'positive-class:'+tid,budget);v=rubric.grade_result(raw.get('text',''),t['source'],len(mm['required'])) if raw and run.raw_ok(raw) else {'valid':False,'grade':'U'};m['sonnet'][tid]=v
        results.append({'fold':t['fold'],'primary':grade,'secondary':v['grade'],'resolved':v['valid'] and v['grade']!='U','selector':t['selector'],'condition':t['condition']})
    for name in ['plan.remote.json','maps.remote.json','map-audits.remote.json','controls.json','allocation.json','freeze.json']:(DEST/name).symlink_to(SRC/name)
    run.save(DEST/'measurement.remote.json',m);s=json.loads((SRC/'summary.json').read_text());s.update(secondary_records=len(m['sonnet']),anthropic_spent=s['anthropic_spent']+budget['spent'],positive_class_audit_spent=budget['spent']);run.save(DEST/'summary.json',s)
    run.save(DEST/'positive-audit-summary.json',{'results':results,'table':dict(collections.Counter(a['primary']+'/'+a['secondary'] for a in results)),'spent':budget['spent'],'freeze':freeze,'population_accuracy_established':False})
    analyze_results.OUT=DEST;analyze_results.main();report=json.loads((DEST/'report.json').read_text());report['independent_audit']['sample_contrasts']=[]
    report['independent_audit']['audit_designs']=[{'frame':'Unused development reference units, stratified by question','references':5,'output_pairs':30}, {'frame':'Reference-map input failures, SRS2 of32','references':2,'output_pairs':12}, {'frame':'Primary-positive class stratified by question and full/partial grade','pairs':8,'question_sample':4}]
    report['independent_audit']['positive_class_check']=json.loads((DEST/'positive-audit-summary.json').read_text());report['independent_audit']['pooling_warning']='Pooled agreements are descriptive only. No mixed-frame sampling variance or population correction applied.'
    report['reference_completion']={'literal_identity_maps':32,'automatically_extracted_maps':247,'first_source_judgments_for_ungraded_references':192,'all_original_references_retained':True,'original_analyses_preserved':True};run.save(DEST/'report.json',report)
    receipt=json.loads((DEST/'receipt.json').read_text());receipt['aggregate_sha256']['report.json']=hashlib.sha256((DEST/'report.json').read_bytes()).hexdigest();receipt['aggregate_sha256']['positive-audit-summary.json']=hashlib.sha256((DEST/'positive-audit-summary.json').read_bytes()).hexdigest();run.save(DEST/'receipt.json',receipt)
    print(json.dumps({'positive_table':report['independent_audit']['positive_class_check']['table'],'spent':budget['spent'],'providers':report['providers']}))


if __name__=='__main__':main()

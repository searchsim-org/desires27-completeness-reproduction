"""First source judgments for ungraded references, using an exact literal requirement."""
from study_prompts import prompt as _prompt
import collections,json,os,random,sqlite3,statistics
import run,rubric,recover_format,normalize_absent,analyze_results
OLD=run.OUT;SRC=OLD/'format-recovery-v1/negative-alias-v1';DEST=OLD/'literal-completion-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID') and not DEST.exists();DEST.mkdir();(DEST/'raw.remote').mkdir()
    p=json.loads((OLD/'plan.remote.json').read_text());maps=json.loads((OLD/'maps.remote.json').read_text());m=json.loads((SRC/'measurement.remote.json').read_text());ma=json.loads((SRC/'map-audits.remote.json').read_text());refs={r['id']:r for r in p['references']}
    missing=sorted(mid for mid,v in maps.items() if not v['valid'] or v['unresolved']);tasks=[t for t in p['tasks'] if t['map_id'] in missing]
    db=sqlite3.connect('file:'+str(OLD/'requests.sqlite')+'?mode=ro',uri=True)
    for t in tasks:
        assert m['deepseek'][t['id']].get('map_unresolved') and db.execute('select 1 from requests where id=?',(run.digest(['grade',t['id']]),)).fetchone() is None,'Never repeat completed semantic source judgments'
    db.close();selected=random.Random(202611200940).sample(missing,2)
    freeze={'parent_plan_sha256':run.digest(p),'ungraded_reference_count':len(missing),'first_source_judgments':len(tasks),'audit_reference_sample':selected,
        'inclusion_probability':2/len(missing),'deepseek_cap':.30,'anthropic_cap':.055,'criterion':_prompt('graded-matching-20261120', 'complete_unmapped.16.99'),
        'selection':'All reference-map input failures, regardless of endpoint direction; no valid semantic label repeated. Original missing-data primary and usable-map diagnostic preserved.',
        'scope':_prompt('graded-matching-20261120', 'complete_unmapped.18.16')}
    freeze['plan_sha256']=run.digest(freeze);run.save(DEST/'freeze.json',freeze)
    for mid in missing:
        text=refs[mid]['reference'];maps[mid]={'valid':True,'unresolved':False,'literal_identity_requirement':True,'map':{'required':[{'t':text,'s':0,'e':len(rubric.words(text))-1,'reference_quote':text}],'optional':[],'unclear':False}}
    run.OUT=DEST;run.DCAP=.30;d=run.Deep();requests=[run.req('grade',t['id'],run.grade_prompt(refs[t['map_id']],t,maps[t['map_id']]['map']),256) for t in tasks];raw=d.batch(requests);normalizations=0
    for t,q in zip(tasks,requests):
        x=raw[q['id']];v=rubric.grade_result(x.get('text',''),t['source'],1) if run.raw_ok(x) else {'valid':False,'grade':'U'}
        if not v['valid']:
            fixed=normalize_absent.normalize(x,t['source'],1)
            if fixed is not None:v=fixed;normalizations+=1
        m['deepseek'][t['id']]=dict(v,literal_identity_requirement=True)
    d.close();budget={'spent':0.,'requests':{}};recover_format.DEST=DEST;recover_format.CAP=.055
    schema={'type':'object','properties':{'v':{'type':'string','enum':['F','P','A','U']},'r':{'type':'array','items':{'type':'array','items':{'anyOf':[{'type':'integer'},{'type':'string','enum':['E','P','M','C','U']}]}}},'w':{'anyOf':[{'type':'null'},{'type':'array','items':{'type':'integer'}}]}},'required':['v','r','w'],'additionalProperties':False}
    for mid in selected:
        r=refs[mid];ma[mid]={'valid':True,'audit':{'literal_identity':True},'fold':r['fold'],'reference_id':r['reference_id'],'fidelity_check':'Exact original-reference identity, not model extraction review'}
        for t in [t for t in tasks if t['map_id']==mid]:
            body={'model':'claude-sonnet-5-5','max_tokens':512,'messages':[{'role':'user','content':run.grade_prompt(r,t,maps[mid]['map'])}],'output_config':{'effort':'low','format':{'type':'json_schema','schema':schema}}}
            x=recover_format.call(body,'literal-completion:'+t['id'],budget);v=rubric.grade_result(x.get('text',''),t['source'],1) if x and run.raw_ok(x) else {'valid':False,'grade':'U'};m['sonnet'][t['id']]=v
    (DEST/'completion-freeze.json').write_text((DEST/'freeze.json').read_text());(DEST/'freeze.json').unlink();(DEST/'freeze.json').symlink_to(OLD/'freeze.json')
    for name in ['plan.remote.json','allocation.json']:(DEST/name).symlink_to(OLD/name)
    (DEST/'controls.json').symlink_to(SRC/'controls.json')
    run.save(DEST/'maps.remote.json',maps);run.save(DEST/'measurement.remote.json',m);run.save(DEST/'map-audits.remote.json',ma)
    summary=json.loads((SRC/'summary.json').read_text());summary.update(maps_valid=len(maps),secondary_records=len(m['sonnet']),map_audits=len(ma),map_audits_passed=sum(a['valid'] for a in ma.values()),deepseek_spent=summary['deepseek_spent']+d.spent,anthropic_spent=summary['anthropic_spent']+budget['spent'],literal_completion_deepseek=d.spent,literal_completion_anthropic=budget['spent'],literal_reference_maps=len(missing),additional_negative_enum_normalizations=normalizations,independent_extracted_map_reviews=5,deterministic_identity_fidelity_checks=2)
    run.save(DEST/'summary.json',summary);analyze_results.OUT=DEST;analyze_results.main()
    # These audit frames have different inclusion designs. Never pool them as one SRS.
    report=json.loads((DEST/'report.json').read_text())
    report['independent_audit']['sample_contrasts']=[]
    report['independent_audit']['audit_designs']=[{'frame':'Previously unused reference units, stratified by question','sample':5,'allocation':'One per question; original cost-only allocation retained'},
        {'frame':'Previously ungraded reference-map failures','sample':2,'population':len(missing),'inclusion_probability':2/len(missing),'selection':'SRSWOR; all six final outputs per reference'}]
    report['independent_audit']['pooling_warning']='Pooled agreement counts are descriptive only. No mixed-frame SRS variance, accuracy estimate, or population correction is asserted.'
    report['reference_completion']={'literal_requirement_maps':len(missing),'first_new_rubric_source_judgments':len(tasks),'original_maps_retained':len(maps)-len(missing),'criterion_changed':False,'original_versions_preserved':True}
    run.save(DEST/'report.json',report)
    receipt=json.loads((DEST/'receipt.json').read_text());receipt['aggregate_sha256']['report.json']=__import__('hashlib').sha256((DEST/'report.json').read_bytes()).hexdigest();run.save(DEST/'receipt.json',receipt)
    print(json.dumps({'first_judgments':len(tasks),'literal_references':len(missing),'independent_source_pairs':12,'deepseek_spent':d.spent,'anthropic_spent':budget['spent']}))


if __name__=='__main__':main()

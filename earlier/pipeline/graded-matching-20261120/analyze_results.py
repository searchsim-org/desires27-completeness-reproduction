"""Complete graded endpoint RQ comparisons and independent-reference audit, no API calls."""
import collections,hashlib,json,math,os,pathlib,statistics,sys
import rubric
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');OUT=BASE/'graded-matching-v1'
sys.path.insert(1,str(BASE/'rq-closure-code-v1'));import analyze
API=BASE.parent/'frontier-followup-20261117';OLD=analyze.OUT/'single-case-census-v1'


def linear_bounds(sets,terms,metric):
    weights=collections.Counter()
    for key,w in terms:weights[key]+=w
    lo=hi=0
    for key,w in weights.items():
        vv=[int(v=='F') if metric=='full' else int(v in ['F','P']) for v in sets[key]]
        a,b=min(vv),max(vv);lo+=w*(a if w>=0 else b);hi+=w*(b if w>=0 else a)
    return lo,hi


def main():
    assert os.environ.get('SLURM_JOB_ID');p=json.loads((OUT/'plan.remote.json').read_text());f=json.loads((OUT/'freeze.json').read_text());s=json.loads((OUT/'summary.json').read_text());measure=json.loads((OUT/'measurement.remote.json').read_text());maps=json.loads((OUT/'maps.remote.json').read_text());ma=json.loads((OUT/'map-audits.remote.json').read_text());controls=json.loads((OUT/'controls.json').read_text())
    assert analyze.digest(p)==f['plan_sha256'] and len(measure['deepseek'])==len({t['id'] for t in p['tasks']})
    refs={r['id']:r for r in p['references']};bycell={(t['fold'],t['reference_id'],t['selector'],t['condition']):t['id'] for t in p['tasks']};bank={name:{} for name in ['primary','audit_sensitivity']}
    allgrades={'F','P','A'};audit_table=collections.Counter();audit_vectors=[];badmaps={mid for mid,v in ma.items() if not v['valid']}
    for t in p['tasks']:
        tid=t['id'];d=measure['deepseek'][tid]['grade'];vals={d} if d!='U' else allgrades.copy();bank['primary'][tid]=vals.copy()
        if t['map_id'] in badmaps:vals=allgrades.copy()
        elif tid in measure['sonnet']:
            secondary=measure['sonnet'][tid]['grade'];audit_table[d+'/'+secondary]+=1
            vals=allgrades.copy() if d=='U' or secondary=='U' else {d,secondary}
        bank['audit_sensitivity'][tid]=vals
    coverage=[];contrasts=[];specs=[]
    for cond in ['ordinary','private']:
        for other in ['top_individual','random']:
            specs.append(('selection_'+cond+'_minus_'+other,lambda fold,rid,cond=cond,other=other:[(bycell[fold,rid,'complementary',cond],1),(bycell[fold,rid,other,cond],-1)]))
    for sel in ['complementary','top_individual','random']:
        specs.append(('ordinary_minus_private_'+sel,lambda fold,rid,sel=sel:[(bycell[fold,rid,sel,'ordinary'],1),(bycell[fold,rid,sel,'private'],-1)]))
    for other in ['top_individual','random']:
        specs.append(('selection_by_exposure_'+other,lambda fold,rid,other=other:[(bycell[fold,rid,'complementary','ordinary'],1),(bycell[fold,rid,other,'ordinary'],-1),(bycell[fold,rid,'complementary','private'],-1),(bycell[fold,rid,other,'private'] ,1)]))
    for mode,sets in bank.items():
        for metric in ['full','substantive']:
            for fold in range(5):
                rr=[r for r in p['references'] if r['fold']==fold];N=len(rr)
                for sel in ['complementary','top_individual','random']:
                    for cond in ['ordinary','private']:
                        vv=[linear_bounds(sets,[(bycell[fold,r['reference_id'],sel,cond],1)],metric) for r in rr]
                        coverage.append({'mode':mode,'metric':metric,'fold':fold,'selector':sel,'condition':cond,'lower':statistics.mean(v[0] for v in vv),'upper':statistics.mean(v[1] for v in vv)})
                for name,terms in specs:
                    vv=[linear_bounds(sets,terms(fold,r['reference_id']),metric) for r in rr]
                    contrasts.append({'mode':mode,'metric':metric,'fold':fold,'comparison':name,'lower_pp':100*statistics.mean(v[0] for v in vv),'upper_pp':100*statistics.mean(v[1] for v in vv)})
    def summarize(rows,keys,lo,hi):
        out=[]
        for kk in sorted({tuple(r[k] for k in keys) for r in rows}):
            rr=[r for r in rows if tuple(r[k] for k in keys)==kk]
            d=dict(zip(keys,kk));d.update(lower=statistics.mean(r[lo] for r in rr),upper=statistics.mean(r[hi] for r in rr),folds=rr)
            d['leave_one_question_out_lower_min']=min(statistics.mean(v[lo] for v in rr if v['fold']!=r['fold']) for r in rr);d['leave_one_question_out_upper_max']=max(statistics.mean(v[hi] for v in rr if v['fold']!=r['fold']) for r in rr);out.append(d)
        return out
    # Complete six-output vectors for each audited reference; retain ordinal disagreement.
    audit_rows=[]
    for mid,a in ma.items():
        ts=[t for t in p['tasks'] if t['map_id']==mid];pairs=[(measure['deepseek'][t['id']]['grade'],measure['sonnet'][t['id']]['grade']) for t in ts]
        audit_vectors.append({'fold':a['fold'],'map_valid':a['valid'],'pairs':len(pairs),'grade_agreements':sum(x==y and x!='U' for x,y in pairs),'all_six_agree':all(x==y and x!='U' for x,y in pairs),'unknown_pairs':sum(x=='U' or y=='U' for x,y in pairs)})
    # Sonnet-defined contrasts are evaluated on whole reference vectors, not marginal pair error corrections.
    for name,terms in specs:
        for metric in ['full','substantive']:
            rows=[]
            for fold in range(5):
                selected=[mid for mid,a in ma.items() if a['fold']==fold];vv=[];res=[]
                for mid in selected:
                    rid=refs[mid]['reference_id'];terms_here=terms(fold,rid);sb={}
                    for tid,_ in terms_here:
                        g=measure['sonnet'][tid]['grade'];sb[tid]={g} if g!='U' and mid not in badmaps else allgrades
                    y=linear_bounds(sb,terms_here,metric);x=linear_bounds(bank['primary'],terms_here,metric);vv.append(y);res.append((y,x))
                N=p['eligible_reference_counts'][refs[selected[0]]['issue']];n=len(selected);exact=all(y[0]==y[1] and x[0]==x[1] for y,x in res)
                residual=[y[0]-x[0] for y,x in res];variance=(1-n/N)*statistics.variance(residual)/n if exact and n>=2 else None
                rows.append({'fold':fold,'n':n,'eligible_N':N,'lower_pp':100*statistics.mean(v[0] for v in vv),'upper_pp':100*statistics.mean(v[1] for v in vv),'paired_residual_sampling_variance':variance})
            audit_rows.append({'metric':metric,'comparison':name,'sample_mean_lower_pp':statistics.mean(v['lower_pp'] for v in rows),'sample_mean_upper_pp':statistics.mean(v['upper_pp'] for v in rows),'folds':rows,'population_correction_applied':False})
    ledger=json.loads((API/'pilot-budget.json').read_text());oldreceipt=json.loads((OLD/'receipt.json').read_text());unchanged=hashlib.sha256((OLD/'requests.sqlite').read_bytes()).hexdigest()==oldreceipt['subledger_sha256']
    report={'summary':s,'controls':controls,'control_failures':[c for c in controls if not c['pass']],
        'coverage':summarize(coverage,['mode','metric','selector','condition'],'lower','upper'),
        'comparisons':summarize(contrasts,['mode','metric','comparison'],'lower_pp','upper_pp'),
        'grade_distribution':dict(collections.Counter(v['grade'] for v in measure['deepseek'].values())),
        'independent_audit':{'grade_table_excluding_invalid_maps':dict(audit_table),'vectors':audit_vectors,'rejected_maps':len(badmaps),'sample_contrasts':audit_rows,'allocation':json.loads((OUT/'allocation.json').read_text())},
        'operational_gate':{'all_controls_pass':all(c['pass'] for c in controls),'critical_false_full_controls':sum(c['critical_false_full'] for c in controls),'all_reviewed_maps_pass':not badmaps,'semantic_accuracy_established':False},
        'providers':ledger['providers'],'integrity':{'primary_census_unchanged':unchanged,'endpoint_pairs':len(p['tasks']),'distinct_endpoint_pairs':len(measure['deepseek']),'frozen_plan_unchanged':analyze.digest(p)==f['plan_sha256']},
        'limitations':['Full and substantive expression are separate estimands. Partial is not assigned half credit.',
            'Unreviewed map and label errors are not bounded by audit sensitivity. Automated agreement is not human truth.',
            'Audit excludes earlier calibration references and does not identify a population-wide correction.',
            'No initial/update labels are mixed with this new endpoint instrument. No retained-flow replication claim.',
            'Five fixed questions; dependent sources and one realization per cell. No independent-agent tests or reserved evaluation.'],
        'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False,'raw_processing_remote':True}
    (OUT/'report.json').write_text(json.dumps(report,indent=2));assert unchanged
    receipt={'aggregate_sha256':{n:hashlib.sha256((OUT/n).read_bytes()).hexdigest() for n in ['report.json','summary.json','controls.json','allocation.json','freeze.json']},'code_sha256':{q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in pathlib.Path(__file__).parent.glob('*.py')},'providers':ledger['providers'],'primary_census_unchanged':unchanged,'raw_processing_remote':True}
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps({'summary':s,'gate':report['operational_gate'],'providers':ledger['providers']}))


if __name__=='__main__':main()

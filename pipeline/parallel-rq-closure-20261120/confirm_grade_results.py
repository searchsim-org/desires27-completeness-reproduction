"""Paired RQ results from completed dev replications; source texts stay remote."""
import collections,hashlib,json,os,pathlib,statistics
from confirm_design import digest
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');OUT=BASE/'development-replication-measurement-v1'


def options(grade):return {'F','P','A'} if grade=='U' else {grade}
def linear(bank,terms,metric):
    weights=collections.Counter()
    for key,w in terms:weights[key]+=w
    lo=hi=0.
    for key,w in weights.items():
        vv=[int(g=='F') if metric=='full' else int(g in ['F','P']) for g in bank[key]];a,b=min(vv),max(vv);lo+=w*(a if w>=0 else b);hi+=w*(b if w>=0 else a)
    return lo,hi


def main():
    assert os.environ.get('SLURM_JOB_ID')
    p=json.loads((OUT/'plan.remote.json').read_text());freeze=json.loads((OUT/'freeze.json').read_text());s=json.loads((OUT/'summary.json').read_text());values=json.loads((OUT/'decisions.remote.json').read_text());allocation=json.loads((OUT/'allocation.json').read_text());conditions=allocation['conditions']
    assert conditions in [['private','ordinary','direct'],['private','ordinary']], 'No completed paired RQ allocation'
    bank={tid:options(v['grade']) for tid,v in values.items()};by={(r['issue'],r['repetition'],r['condition'],r['reference_id']):r['task_id'] for r in p['links'] if r['condition'] in conditions};frames={q:sorted({r['reference_id'] for r in p['links'] if r['issue']==q}) for q in p['issues']}
    coverage=[];rows=[];comparators=['private']+(['direct'] if 'direct' in conditions else [])
    for metric in ['full','substantive']:
        for q,refs in frames.items():
            for repetition in [1,2]:
                for condition in conditions:
                    vv=[linear(bank,[(by[q,repetition,condition,r],1)],metric) for r in refs]
                    coverage.append({'issue':q,'repetition':repetition,'condition':condition,'metric':metric,'lower':statistics.mean(v[0] for v in vv),'upper':statistics.mean(v[1] for v in vv),'reference_count':len(refs)})
                for comparator in comparators:
                    vv=[linear(bank,[(by[q,repetition,'ordinary',r],1),(by[q,repetition,comparator,r],-1)],metric) for r in refs]
                    rows.append({'question_id':q,'seed':repetition,'contrast':'ordinary_minus_'+comparator,'metric':metric,'lower':statistics.mean(v[0] for v in vv),'upper':statistics.mean(v[1] for v in vv),'reference_count':len(refs)})
    summaries=[]
    for metric in ['full','substantive']:
        for comparator in comparators:
            rr=[r for r in rows if r['metric']==metric and r['contrast']=='ordinary_minus_'+comparator]
            question=[{'fold':i,'lower_pp':100*statistics.mean(r['lower'] for r in rr if r['question_id']==q),'upper_pp':100*statistics.mean(r['upper'] for r in rr if r['question_id']==q)} for i,q in enumerate(p['issues'])]
            summaries.append({'metric':metric,'comparison':'ordinary_minus_'+comparator,'repetitions':[1,2],'mean_lower_pp':statistics.mean(r['lower_pp'] for r in question),'mean_upper_pp':statistics.mean(r['upper_pp'] for r in question),
                'per_question':question,'per_repetition':[{'repetition':k,'lower_pp':100*statistics.mean(r['lower'] for r in rr if r['seed']==k),'upper_pp':100*statistics.mean(r['upper'] for r in rr if r['seed']==k)} for k in [1,2]],
                'leave_one_question_out_lower_min':min(statistics.mean(x['lower_pp'] for x in question if x['fold']!=r['fold']) for r in question),'leave_one_question_out_upper_max':max(statistics.mean(x['upper_pp'] for x in question if x['fold']!=r['fold']) for r in question)})
    integrity={'logical_selected_pairs':len([r for r in p['links'] if r['condition'] in conditions]),'selected_conditions':conditions,'expected_private_ordinary_pairs':1116,'expected_with_direct_pairs':1674,'all_selected_pairs_recorded':all(r['task_id'] in values for r in p['links'] if r['condition'] in conditions),
        'measurement_rule_sha256':freeze['measurement_rule_sha256'],'generation_database_sha256':freeze['generation_database_sha256'],'reserved_questions_opened':False,'paid_anthropic_calls':0}
    # Only aggregates may be downloaded; source IDs remain pseudonymous and no text/quotes exported.
    report={'summary':s,'paired_comparisons':summaries,'coverage':coverage,'paired_question_seed_records':rows,'integrity':integrity,
        'generation_variation':'Two new seed/run realizations on recorded A100 hardware, versus original L40S study. Not pure seed variance. All conditions within each new run share hardware class and initial answers.',
        'interpretation':'Development replication under the exact frozen automated measurement. Five questions remain the units; agents/seeds are not independent questions. Label ranges are not confidence intervals or truth bounds. No new frontier grading was funded.',
        'original_seed_combined':False,'reason_not_combined':'Original0 may be compared separately only after exact measurement-rule and source-map hash verification; no silent pooling across hardware or annotation versions.',
        'manuscript_modified':False,'overleaf_synced':False,'raw_processing_remote':True}
    (OUT/'report.json').write_text(json.dumps(report,indent=2));receipt={'aggregate_sha256':{name:hashlib.sha256((OUT/name).read_bytes()).hexdigest() for name in ['report.json','summary.json','allocation.json','freeze.json']},'code_sha256':{q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in pathlib.Path(__file__).parent.glob('confirm*.py')},'raw_processing_remote':True}
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps({'paired_comparisons':summaries,'integrity':integrity}))


if __name__=='__main__':main()

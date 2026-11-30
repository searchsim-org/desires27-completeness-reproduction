"""Development aggregate-only power/resource sensitivity. No reserved data opened."""
from study_prompts import prompt as _prompt
import csv,json,math,pathlib,random,statistics
from confirm_design import planning_precision,one_reference_anchor
ROOT=pathlib.Path(__file__).resolve().parents[2];OUT=ROOT/'results/parallel-rq-closure-20261120'


def normal_cdf(z):return (1+math.erf(z/math.sqrt(2)))/2


def main():
    r=json.loads((ROOT/'results/graded-matching-20261120/final/report.json').read_text());context=json.loads((ROOT/'results/rq-development-closure-20261119/census/context-report.json').read_text())
    rows=[];variability={}
    for metric in ['full','substantive']:
        result=next(x for x in r['comparisons'] if x['mode']=='audit_sensitivity' and x['metric']==metric and x['comparison']=='ordinary_minus_private_top_individual')
        variability[metric]={assignment:statistics.stdev([f[key] if key!='midpoint' else (f['lower_pp']+f['upper_pp'])/2 for f in result['folds']]) for assignment,key in [('lower_assignment','lower_pp'),('midpoint_diagnostic','midpoint'),('upper_assignment','upper_pp')]}
        sd=variability[metric]['midpoint_diagnostic']
        for n in [5,25,55]:
            for k in [1,3,5]:
                for rho in [.25,.5,.75,1.]:
                    for inflation in [1.,1.5,2.]:
                        se=planning_precision(sd*inflation,n,k,rho)
                        for effect in [0.,.5,1.,1.5,2.,3.,5.]:
                            # Two-sided95% lower bound >0, normal planning approximation.
                            power=1-normal_cdf(1.96-effect/se)
                            rows.append({'metric':metric,'questions':n,'seeds':k,'assumed_between_fraction':rho,'sd_inflation':inflation,'assumed_true_effect_pp':effect,'standard_error_pp':se,'approx95_halfwidth_pp':1.96*se,'probability_lower_bound_above_zero':power})
    deep_rate=(.6008733-.0343389)/1674;sonnet_rate=.027238/8
    budgets=[]
    for refs in [30.,55.8,80.]:
        for seeds in [1,3,5]:
            pairs=55*seeds*9*refs;primary=pairs*deep_rate
            # Candidate deeper positive/miss primary audit, others a smaller complete-vector audit.
            primary_audit=55*6*3*seeds;other_audit=55*1*6*seeds;frontier_pairs=primary_audit+other_audit
            frontier=frontier_pairs*sonnet_rate
            maps=55*refs*(.0343389/279)
            budgets.append({'questions':55,'seeds':seeds,'assumed_references_per_question':refs,'endpoint_pairs':round(pairs),'primary_source_label_cost':primary,'reference_map_cost_proxy':maps,
                'primary_total_30pct_buffer':1.3*(primary+maps),'frontier_audit_pairs':frontier_pairs,'frontier_label_cost':frontier,'frontier_total_30pct_buffer':1.3*(frontier+1.0),
                'confirmation_only_primary_cumulative_cap_needed':10.0859448+1.3*(primary+maps),'confirmation_only_anthropic_cumulative_cap_needed':50.982238+1.3*(frontier+1.0),
                'full_program_primary_cumulative_cap_needed':10.0859448+.55+2.25+1.3*(primary+maps),
                'full_program_anthropic_cumulative_cap_needed':50.982238+5+.9+1.3*(frontier+1.0)})
    logical_seconds=sum(statistics.mean(x['generation_seconds'] for x in context['resources'] if x['condition']==cond)*3 for cond in ['private','ordinary','direct'])
    benchmark={'logical_generation_seconds_per_question_seed':logical_seconds,'confirmation55_3seed_gpu_hours_without_cache_credit':logical_seconds*55*3/3600,
        'with30pct_time_buffer':logical_seconds*55*3/3600*1.3,'development5_2newseed_hours_without_cache_credit':logical_seconds*5*2/3600,
        'requested_dev_job_upper_gpu_hours':5.833333333333333,'requested_confirmation_job_upper_gpu_hours':110,'current_live_availability':'Authentication restored. Clean A100 CUDA/bf16 probe5354162 on rhaegal; RTX3090 CUDA initialization failed before generation. Development one-question A100 shards5354194–5354218 queued. Queue estimates are not execution evidence.',
        'limitations':'Generation-time extrapolation is not a hard runtime bound. It double counts shared cached work, excludes queue/load/I/O, and uses only five development questions.'}
    result={'status':'Planning sensitivity, not observed confirmation evidence','reserved_data_opened':False,'development_single_run_sd_pp':variability,'dev_one_reference_anchor_pp':100*one_reference_anchor([62,68,45,57,47]),
        'variance_assumptions':_prompt('parallel-rq-closure-20261120', 'confirm_planning.46.31'),
        'precision_rows':rows,'budgets':budgets,'generation_resources':benchmark,'reference_counts':'Reserved counts intentionally unknown;30/55.8/80 are scenarios. Actual metadata guard required after scientific release, before paid work.',
        'development_two_seed_annotation':{'full_three_roster_pairs':5022,'full_three_roster_deepseek_before_buffer':5022*deep_rate,'full_three_roster_deepseek_with30pct_buffer':5022*deep_rate*1.3,'full_three_roster_stage_cap_historical_proposal':2.25,'full_three_roster_funding_approved':False,
            'current_top_only_pairs':1674,'current_top_only_before_buffer':1674*deep_rate,'current_top_only_with10pct_buffer':1674*deep_rate*1.1,'released_stage_cap_ceiling':.631,'fallback_private_ordinary_pairs':1116,'anthropic_calls_authorized':0},
        'current_authorization':{'deepseek_cumulative_cap':11.,'anthropic_cumulative_cap':51.,'cap_increase_approved':False,'deepseek_actual_after_direct':10.3635633,'remaining_after_direct':.6364367,'development_top_grading_ceiling':.631,'confirmation_activation_authorized':False},
        'full_program_stage_cap_plan':{'existing_deepseek':10.0859448,'existing_anthropic':50.982238,'direct_synthesis_deepseek':.55,'development_repeat_grading_deepseek':2.25,'development_match_audit_anthropic':5.,'development_repeat_audit_anthropic':.9,'confirmation_primary_deepseek':37.,'confirmation_audit_anthropic':22.,
            'full_deepseek_cumulative':10.0859448+.55+2.25+37.,'full_anthropic_cumulative':50.982238+5.+.9+22.,'candidate_cumulative_caps':{'deepseek':50.,'anthropic':80.},'current_caps_are_not_raised_by_this_plan':True},
        'power_limitations':'Normal/exchangeable-question planning approximation. It does not account for annotation bias, stochastic judgment instability, model drift, correlated human panel effects, or uncertainty from only five calibration questions.'}
    OUT.mkdir(exist_ok=True);(OUT/'confirm-planning.json').write_text(json.dumps(result,indent=2))
    with (OUT/'confirm-precision-sensitivity.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps({'development_sd':variability,'anchor_pp':result['dev_one_reference_anchor_pp'],'budgets_3seed':[r for r in budgets if r['seeds']==3],'generation_resources':benchmark}))


if __name__=='__main__':main()

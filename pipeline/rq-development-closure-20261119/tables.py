"""Local, aggregate-only RQ tables. No texts, identities or raw annotations."""
from study_prompts import prompt as _prompt
import csv,json,pathlib,statistics as S
ROOT=pathlib.Path(__file__).resolve().parents[2]/'results/rq-development-closure-20261119/census'


def main():
    r=json.loads((ROOT/'rq-report.json').read_text());c=json.loads((ROOT/'context-report.json').read_text())
    e=json.loads((ROOT/'exact-expectations.json').read_text());b=json.loads((ROOT/'robustness-report.json').read_text())
    lines=['# Development RQ tables','', _prompt('rq-development-closure-20261119', 'tables.9.41'),'']
    def section(title,head,rows):
        lines.extend(['## '+title,'','| '+' | '.join(head)+' |','| '+' | '.join(['---']*len(head))+' |'])
        lines.extend('| '+' | '.join(str(v) for v in row)+' |' for row in rows);lines.append('')
    def interval(lo,hi):return f'{lo:.2f} to {hi:.2f}'
    def coverage(sel,stage):
        rows=[a for a in r['coverage'] if a['selector']==sel and a['stage']==stage]
        return interval(*(100*S.mean(a[k] for a in rows) for k in ['lower','upper']))
    selectors=['random','top_individual','complementary']
    stages=['initial','update_private','update_ordinary','update_facilitated','public_private','public_ordinary','public_facilitated','readout_private','readout_ordinary','readout_facilitated','direct','single']
    section('Coverage (%)',['Stage']+selectors,[[stage]+[coverage(sel,stage) for sel in selectors] for stage in stages])
    section('All fixed contrasts (percentage points)',['Membership','Contrast','Primary unknown-label range','After observed audit disagreements become unknown'],
        [[a['selector'],a['comparison'],interval(a['primary_lower_pp'],a['primary_upper_pp']),interval(a['audited_uncertainty_lower_pp'],a['audited_uncertainty_upper_pp'])] for a in b['comparisons']])
    section('Discovery and loss (% of all reference positions)',['Membership','Update condition','New in updates','Initial views lost at update','Update views absent from final answer'],
        [[sel,cond]+[interval(*(100*S.mean(a[k+'_'+v]/a['reference_count'] for a in r['flows'] if a['selector']==sel and a['condition']==cond) for v in ['lower','upper'])) for k in ['update_new','update_initial_lost','update_to_readout_lost']] for sel in selectors for cond in ['private','ordinary','facilitated']])
    section('Exact fixed-pool expectations (%)',['Population','Number of answers','Reference recall','Expected input + output tokens'],
        [[pop,n,interval(*(100*S.mean(a[k] for a in e['accumulation'] if a['population']==pop and a['k']==n) for k in ['lower','upper'])),round(S.mean(a['generation_tokens'] for a in e['accumulation'] if a['population']==pop and a['k']==n))] for pop in ['all','qwen','mistral'] for n in [1,2,5,10,16,32] if any(a['population']==pop and a['k']==n for a in e['accumulation'])])
    section('Exact ten-member family expectations (%)',['Population','Recall'],[[pop,interval(*(100*S.mean(a[k] for a in e['matched_role_family_supply'] if a['population']==pop) for k in ['lower','upper']))] for pop in ['qwen_only','mistral_only','mixed']])
    section('Realized deployment expenditure, excluding screening',['Membership','Condition','Logical calls','Mean input tokens','Mean output tokens','Final outputs reaching cap'],
        [[sel,cond]+[round(S.mean(a[k] for a in c['resources'] if a['selector']==sel and a['condition']==cond)) for k in ['logical_calls','input_tokens','output_tokens']]+[sum(a['final_at_cap'] for a in c['resources'] if a['selector']==sel and a['condition']==cond)] for sel in selectors for cond in ['private','ordinary','facilitated','direct','single']])
    (ROOT/'rq-tables.md').write_text('\n'.join(lines)+'\n')
    rows=[dict(selector=a['selector'],comparison=a['comparison'],**{k:v for k,v in f.items() if k not in ['selector','comparison']}) for a in r['comparisons'] for f in a['folds']]
    with (ROOT/'question-level-contrasts.tsv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t');writer.writeheader();writer.writerows(rows)


if __name__=='__main__':main()

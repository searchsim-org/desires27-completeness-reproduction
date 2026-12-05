"""Read-only current-day tariff audit; no ledger mutation or new API calls."""
import datetime, json, pathlib
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__/frontier-followup-20261117')
OUT=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118/rq-development-closure-v1')


def main():
    state=json.loads((ROOT/'pilot-budget.json').read_text());refund=0.;rows=[]
    for k,v in state['calls'].items():
        if v.get('model')!='deepseek-flash' or v.get('status')!='completed':continue
        ts=datetime.datetime.fromtimestamp(v['time'],datetime.timezone.utc)
        if ts.date().isoformat()!='2026-11-19':continue
        r=json.loads((ROOT/'calls'/(k+'.json')).read_text());u=r['usage'];it=u.get('prompt_tokens',u.get('input_tokens'));ot=u.get('completion_tokens',u.get('output_tokens'))
        hit=u.get('prompt_cache_hit_tokens',0);miss=u.get('prompt_cache_miss_tokens',it-hit);assert hit+miss==it
        peak=ts.weekday()<5 and (1<=ts.hour<4 or 6<=ts.hour<10);factor=1 if peak else .5
        price=(miss*.3+hit*.006+ot*1.2)*factor/1e6;old=v['cost_upper_usd'];assert price<=old+1e-9
        refund+=old-price;rows.append({'request':k,'old':old,'tariff_upper':price,'savings':old-price})
    old=state['providers']['deepseek']['charged_or_reserved']
    result={'completed_today_calls':len(rows),'old_charged_or_reserved':old,'computed_today_tariff_savings':refund,
            'reconciled_upper_proposal':old-refund,'ledger_modified':False,'basis':'Official current-day peak/offpeak and cache rates. Earlier dates retain original conservative charges. Holidays treated as weekdays, conservatively.',
            'source':'https://api-docs.deepseek.com/quick_start/pricing/','checked_date':'2026-11-19'}
    (OUT/'billing-audit-details.remote.json').write_text(json.dumps(rows,indent=2));(OUT/'billing-audit-proposal.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':main()

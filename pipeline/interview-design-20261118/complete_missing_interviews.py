"""One bounded completion of structurally missing labels; no valid semantic vote replaced."""
import collections,hashlib,json,pathlib,sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__')
BASE=ROOT/'interview-design-20261118/interview-measurement-v1'
sys.path.insert(0,str(ROOT/'frontier-followup-20261117/code'))
sys.path.insert(0,str(ROOT/'interview-design-20261118'))
from run import Client,reserve
from recover_interview_labels import recover_rows
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    old=BASE/'recovered-v1';dest=BASE/'missing-completion-v1';dest.mkdir(exist_ok=False)
    plan=json.loads((old/'plan.json').read_text());packets=json.loads((old/'packets.remote.json').read_text())
    (dest/'plan.json').write_text(json.dumps(plan));(dest/'packets.remote.json').symlink_to(BASE/'packets.remote.json')
    (dest/'claude-sonnet-5-5').symlink_to(old/'claude-sonnet-5-5',target_is_directory=True)
    directory=dest/'deepseek-flash';directory.mkdir();jobs=[];maximum=0
    for packet in packets:
        pid=packet['packet_id'];file=old/'deepseek-flash'/(pid+'.json');o=json.loads(file.read_text());present={r['id'] for r in o['decisions']}
        missing=[r for r in packet['public']['references'] if r['id'] not in present]
        if not missing:(directory/file.name).symlink_to(file);continue
        public={**packet['public'],'references':missing}
        prompt=plan['rubric']+'\n'+plan['transport']+'\nDATA:\n'+json.dumps(public)
        body={'model':'deepseek-flash','max_tokens':2000,'thinking':{'type':'disabled'},'messages':[{'role':'user','content':prompt}]}
        amount=reserve(body,'deepseek-flash');maximum+=amount;jobs.append((packet,o,public,prompt,amount))
    assert maximum<=.2
    frozen={'version':'structurally-missing-interview-completion-v1','eligible':'Only reference IDs absent from recovered valid decisions; retain explicit unclear votes and all valid original decisions.',
            'packets':len(jobs),'target_decisions':sum(len(j[2]['references']) for j in jobs),'max_reserved_usd':maximum,
            'ranker':'Existing five-development-topic folds, fixed quotas, comparators, seeds and ties unchanged. DeepSeek remains a single-judge exploratory channel.',
            'old_plan_sha256':sha(old/'plan.json'),'worker_sha256':sha(pathlib.Path(__file__)),'no_confirmatory_roster':True}
    (dest/'completion-freeze.json').write_text(json.dumps(frozen,indent=2));client=Client();total=0;counts=collections.Counter()
    for packet,o,public,prompt,amount in jobs:
        raw=None;valid=[];original=[];offsets=[];errors={}
        try:
            raw=client.call('deepseek-flash',prompt,2000,'interview:missing-completion-v1:'+packet['packet_id'])
            refs={r['id']:r['text'] for r in public['references']}
            valid,original,offsets,errors=recover_rows(raw['text'],refs,public['SOURCE'])
        except Exception as e:errors={'call_error_type':type(e).__name__}
        total+=raw['cost_upper_usd'] if raw else amount
        result={**o,'decisions':o['decisions']+valid,'original_decisions':o.get('original_decisions',[])+original,
                'completion':{'added_decisions':len(valid),'offsets':offsets,'errors':errors,'no_old_vote_replaced':True}}
        expected={r['id'] for r in packet['public']['references']};known={r['id'] for r in result['decisions']}
        assert len(known)==len(result['decisions']) and known<=expected
        result['unresolved_reference_ids']=sorted(expected-known);result['state']='complete' if known==expected else 'partial'
        (directory/(packet['packet_id']+'.json')).write_text(json.dumps(result));counts['added']+=len(valid);counts['remaining_missing']+=len(expected-known)
    summary={**counts,'cost_or_reserve':total,'originals_unchanged':True,'explicit_unclear_not_rejudged':True,'freeze':frozen}
    (dest/'completion-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':main()

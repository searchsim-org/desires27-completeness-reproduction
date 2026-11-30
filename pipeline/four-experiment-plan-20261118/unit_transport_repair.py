"""One preregistered transport-only repair: one source per case, unchanged semantics."""
from study_prompts import prompt as _prompt
import concurrent.futures,hashlib,json,pathlib,sys,collections
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__');OUT=ROOT/'four-experiment-plan-20261118'
sys.path.insert(0,str(ROOT/'frontier-followup-20261117/code'))
sys.path.insert(0,str(ROOT/'interview-design-20261118'))
from run import Client,parse_json,reserve
from measure_interviews import project
def main():
    original=json.loads((OUT/'audit-freeze.json').read_text());cases=json.loads((OUT/'audit-cases.remote.json').read_text())
    dest=OUT/'unit-transport-repair-v1';dest.mkdir(exist_ok=False)
    transport=_prompt('four-experiment-plan-20261118', 'unit_transport_repair.11.14')
    jobs=[];maximum=0
    for start in range(0,len(cases),10):
        chunk=[{'id':p['id'],'QUESTION':p['question'],'SOURCE':p['unit'],'TARGET':p['target']} for p in cases[start:start+10]]
        prompt=original['rubric']+'\n'+transport+'\nDATA:\n'+json.dumps(chunk)
        body={'model':'deepseek-flash','max_tokens':3500,'thinking':{'type':'disabled'},'messages':[{'role':'user','content':prompt}]}
        amount=reserve(body,'deepseek-flash');maximum+=amount;jobs.append((start,chunk,prompt,amount))
    assert maximum<=.7
    freeze={'version':'unit-only-transport-repair-v1','semantic_rule_sha256':original['rubric_source_sha256'],'cases_sha256':original['cases_sha256'],'change':'Remove full source from extracted-unit case to prevent cross-source witness substitution. Original failed decisions preserved. One additional pass only.','max_reserved_usd':maximum,'new_hypotheses':False,'model':'deepseek-flash','script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
    (dest/'freeze.json').write_text(json.dumps(freeze,indent=2));client=Client()
    def work(job):
        start,chunk,prompt,amount=job;raw=None;out={'batch':start//10,'decisions':[],'invalid':[]}
        try:
            raw=client.call('deepseek-flash',prompt,3500,'audit:unit-transport-v1:'+str(start))
            rows=parse_json(raw['text'])['cases'];ids=[r['id'] for r in rows]
            assert len(ids)==len(set(ids))==len(chunk) and set(ids)=={r['id'] for r in chunk}
            byid={r['id']:r for r in rows};out['original_decisions']=rows
            for p in chunk:
                try:out['decisions'].append({'id':p['id'],**project(byid[p['id']],p['SOURCE'],p['TARGET'])})
                except (AssertionError,KeyError,TypeError,ValueError) as e:out['invalid'].append({'id':p['id'],'error':type(e).__name__})
        except Exception as e:out['error']=type(e).__name__
        out['cost_or_reserve']=raw['cost_upper_usd'] if raw else amount
        (dest/(str(start//10).zfill(2)+'.json')).write_text(json.dumps(out,indent=2));return out
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:results=list(executor.map(work,jobs))
    summary={'cases':315,'valid':sum(len(r['decisions']) for r in results),'invalid':sum(len(r['invalid']) for r in results),'failed_batches':sum('error' in r for r in results),'cost_or_reserve':sum(r['cost_or_reserve'] for r in results),'no_semantic_retry':True}
    (dest/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':main()

"""Count actual current-criterion requests behind all50 logical secondary entries.

Read-only provider ledger and remote artifacts. No model requests or ledger writes.
"""
import collections,json,os,pathlib,sys
import audit_inventory as a


def main():
    assert os.environ.get('SLURM_JOB_ID') and sys.platform!='darwin'
    sys.path.insert(0,str(a.BASE/'graded-matching-code-v1'));import run,rubric,normalize_absent
    p=json.loads((a.GRADED/'plan.remote.json').read_text());tasks={t['id']:t for t in p['tasks']};refs={r['id']:r for r in p['references']};maps=json.loads((a.FINAL/'maps.remote.json').read_text());m=json.loads((a.FINAL/'measurement.remote.json').read_text());ledger=json.loads((a.API/'pilot-budget.json').read_text())
    rows=[]
    for tid,logical in m['sonnet'].items():
        t=tasks[tid];prompt=run.grade_prompt(refs[t['map_id']],t,maps[t['map_id']]['map']);candidates=[]
        for c in a.known_request_candidates(tid,prompt):
            entry=ledger['calls'].get(c['key'])
            if not entry or entry.get('status')!='completed' or not c['path'].exists():continue
            raw=json.loads(c['path'].read_text());capped=raw.get('stop') in ['max_tokens','length']
            if 'prompt' in raw and raw['prompt']!=prompt:continue
            d={'valid':False,'grade':'U'} if capped else rubric.grade_result(raw.get('text',''),t['source'],len(maps[t['map_id']]['map']['required']))
            if not d['valid'] and not capped:d=normalize_absent.normalize(dict(raw,state='measured'),t['source'],len(maps[t['map_id']]['map']['required'])) or d
            candidates.append({'request_key':c['key'],'kind':c['kind'],'stop':raw.get('stop'),'valid':d['valid'],'grade':d['grade'],'capped':capped,'served_model':raw.get('served_model') or raw.get('raw',{}).get('model')})
        usable=sorted(candidates,key=lambda c:(c['capped'],not c['valid'],c['kind']))
        qid=a.digest(['grade',tid]);identifiers={qid,'literal-completion:'+tid,'positive-class:'+tid}
        any_tags=[v for v in ledger['calls'].values() if v.get('tag')=='graded-matching-v1:'+qid or any(v.get('tag')=='graded-format-recovery-v1:'+ident for ident in identifiers)]
        if usable:
            best=usable[0];status='resolved' if best['valid'] and best['grade']!='U' else 'genuine_unclear' if best['valid'] else 'capped_attempt' if best['capped'] else 'completed_invalid_record'
        else:best=None;status='incompatible_or_uncertain_request' if any_tags else 'no_request_placeholder'
        rows.append({'task_id':tid,'fold':t['fold'],'selector':t['selector'],'condition':t['condition'],'primary_grade':m['deepseek'][tid]['grade'],'logical_secondary_grade':logical['grade'],'classification':status,'best_candidate':best,'candidate_count':len(candidates),'case_request_tags':len(any_tags)})
    def summary(rr):
        return {'logical_entries':len(rr),'status_counts':dict(collections.Counter(r['classification'] for r in rr)),
            'verified_current_request_cases':sum(r['best_candidate'] is not None for r in rr),'primary_full_entries':sum(r['primary_grade']=='F' for r in rr),
            'primary_full_cases_with_verified_request':sum(r['primary_grade']=='F' and r['best_candidate'] is not None for r in rr),
            'resolved_table':dict(collections.Counter(r['primary_grade']+'/'+r['best_candidate']['grade'] for r in rr if r['classification']=='resolved'))}
    target=[r for r in rows if r['selector']=='top_individual'];positive=json.loads((a.FINAL/'positive-audit-summary.json').read_text())
    # Positive audit entries are identifiable by their hashed call family, even
    # when a stage-budget refusal left only a logical U placeholder.
    supplementary=[]
    for r in rows:
        t=tasks[r['task_id']];ident='positive-class:'+t['id'];case_tag='graded-format-recovery-v1:'+ident
        if any(v.get('tag')==case_tag for v in ledger['calls'].values()):supplementary.append(r)
    out=a.OUT;out.mkdir(parents=True,exist_ok=True)
    aggregate={'all_secondary':summary(rows),'top_three_endpoint_design':summary(target),'positive_supplement_planned_cases':positive['freeze']['cases'],'positive_supplement_actual_request_cases':len(supplementary),'positive_supplement_actual_status':summary(supplementary),
        'placeholder_counts_by_selector':{sel:sum(r['classification']=='no_request_placeholder' and r['selector']==sel for r in rows) for sel in ['complementary','top_individual','random']},
        'interpretation':'Logical U placeholders are not independent judgments. Same-criterion completed ambiguous votes remain distinct from no-call placeholders. Counts do not establish semantic truth.',
        'providers':ledger['providers'],'no_API_calls':True,'ledger_modified':False,'raw_processing_remote':True}
    (out/'audit-secondary-coverage.remote.json').write_text(json.dumps(rows,indent=2));(out/'audit-secondary-coverage-summary.json').write_text(json.dumps(aggregate,indent=2));print(json.dumps(aggregate))


if __name__=='__main__':main()

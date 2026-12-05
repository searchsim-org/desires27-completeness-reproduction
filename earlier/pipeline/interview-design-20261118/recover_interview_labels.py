"""Recover intact original decisions only; no inference, normalization, or ID repair."""
import collections,hashlib,json,os,pathlib,re
from measure_interviews import project
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__')
BASE=ROOT/'interview-design-20261118/interview-measurement-v1'

def intact_objects(text):
    decoder=json.JSONDecoder();found=[]
    for match in re.finditer(r'\{',text):
        try:obj,end=decoder.raw_decode(text,match.start())
        except ValueError:continue
        if isinstance(obj,dict) and 'id' in obj:
            found.append((obj,match.start(),end))
    return found

def recover_rows(text,refs,source):
    grouped=collections.defaultdict(list);failures=collections.Counter();offsets={};invalid=set()
    for row,start,end in intact_objects(text):
        rid=row.get('id')
        if not isinstance(rid,str) or rid not in refs:failures['unknown_or_wrong_type_id']+=1;continue
        try:derived=project(row,source,refs[rid])
        except (AssertionError,KeyError,TypeError,ValueError):
            failures['original_validator_rejected']+=1;invalid.add(rid);continue
        grouped[rid].append((row,derived));offsets.setdefault(rid,[]).append([start,end])
    valid=[];original=[];witnesses=[]
    for rid,rows in grouped.items():
        if rid in invalid:failures['duplicate_with_invalid_object']+=1;continue
        # A conflicting original decision cannot be resolved by choosing one.
        if any(row!=rows[0] for row in rows):failures['conflicting_duplicate']+=1;continue
        row,derived=rows[0];valid.append({'id':rid,**derived});original.append(row)
        witnesses.append({'id':rid,'raw_character_offsets':offsets[rid]})
    return valid,original,witnesses,dict(failures)

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((BASE/'plan.json').read_text());assert sha(BASE/'packets.remote.json')==plan['packet_file_sha256']
    packets=json.loads((BASE/'packets.remote.json').read_text())
    dest=BASE/'recovered-v1';dest.mkdir(exist_ok=False)
    (dest/'plan.json').write_text(json.dumps(plan,indent=2));(dest/'packets.remote.json').symlink_to(BASE/'packets.remote.json')
    ledger=json.loads((ROOT/'frontier-followup-20261117/pilot-budget.json').read_text())
    tags={entry['tag']:(key,entry) for key,entry in ledger['calls'].items() if entry['tag'].startswith('interview:measure-v1:')}
    freeze={'version':'intact-decision-recovery-v1','new_API_calls':0,'same_projector_sha256':sha(pathlib.Path(__file__).with_name('measure_interviews.py')),
      'recovery_sha256':sha(pathlib.Path(__file__)),'original_plan_sha256':sha(BASE/'plan.json'),
      'rules':['Only independently JSON-decodable original objects','Exact expected string IDs; no repairs or type coercion','Unchanged original validation and coverage projection','Conflicting duplicates unresolved','No replacement of missing fields','Original judgments and files unchanged']}
    (dest/'recovery-freeze.json').write_text(json.dumps(freeze,indent=2))
    summary=[];provenance=[]
    for judge in plan['judges']:
      directory=dest/judge;directory.mkdir();counts=collections.Counter();before_unknown=0;after_unknown=0;before_packets=0;after_packets=0
      for packet in packets:
        pid=packet['packet_id'];public=packet['public'];refs={r['id']:r['text'] for r in public['references']}
        original_path=BASE/judge/(pid+'.json');old=json.loads(original_path.read_text()) if original_path.exists() else {}
        source_hash=sha(original_path) if original_path.exists() else None
        if old.get('state')=='complete':
            result=old;counts['canonical_complete_packets']+=1;before_packets+=1;after_packets+=1
            unresolved=sum(r['unresolved'] for r in old['decisions']);before_unknown+=unresolved;after_unknown+=unresolved
        else:
            before_unknown+=len(refs);tag='interview:measure-v1:'+pid+':'+judge
            valid=[];original=[];offsets=[];errors={};raw_hash=None
            if tag in tags:
                key,entry=tags[tag];raw_path=ROOT/'frontier-followup-20261117/calls'/(key+'.json')
                if entry['status']=='completed' and raw_path.exists():
                    raw_hash=sha(raw_path);raw=json.loads(raw_path.read_text())
                    valid,original,offsets,errors=recover_rows(raw['text'],refs,public['SOURCE'])
                    assert sha(raw_path)==raw_hash
                    counts['recoverable_completed_responses']+=1
            missing=set(refs)-{r['id'] for r in valid}
            after_unknown+=len(missing)+sum(r['unresolved'] for r in valid)
            if not missing:after_packets+=1;counts['recovered_complete_packets']+=1
            elif valid:counts['recovered_partial_packets']+=1
            else:counts['no_recovered_decisions_packets']+=1
            counts['recovered_valid_decisions']+=len(valid)
            result={'state':'complete' if not missing else 'partial','packet_id':pid,'judge':judge,'decisions':valid,
              'original_decisions':original,'unresolved_reference_ids':sorted(missing),'raw_sha256':raw_hash,
              'object_provenance':offsets,'validation_failure_counts':errors,'semantic_retry':False,'id_repairs':0}
        with (directory/(pid+'.json')).open('x') as f:json.dump(result,f)
        if original_path.exists():assert sha(original_path)==source_hash
        provenance.append({'packet_id':pid,'judge':judge,'original_file_sha256':source_hash})
      summary.append({'judge':judge,'expected_packets':160,'complete_packets_before':before_packets,'complete_packets_after':after_packets,
        'unresolved_decisions_before':before_unknown,'unresolved_decisions_after':after_unknown,'counts':dict(counts)})
    (dest/'original-file-provenance.remote.json').write_text(json.dumps(provenance))
    (dest/'recovery-summary.json').write_text(json.dumps({'judges':summary,'new_API_calls':0,'originals_unchanged':True,'semantic_rules_unchanged':True},indent=2))
    print(json.dumps(summary))
if __name__=='__main__':main()

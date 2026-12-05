"""Fixed interview measurements with explicit per-campaign and cumulative caps."""
import argparse,hashlib,json,os,pathlib,sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__');DEST=ROOT/'interview-design-20261118/interview-measurement-v1'
sys.path.insert(0,str(ROOT/'frontier-followup-20261117/code'))
sys.path.append(str(pathlib.Path(__file__).resolve().parent.parent/'frontier-pilot-20261118'))
from run import Client,parse_json,reserve,provider

def normalize(s):
 s=s.strip()
 pairs={'"':'"',"'":"'",'“':'”','‘':'’'}
 if len(s)>1 and s[0] in pairs and s[-1]==pairs[s[0]]:s=s[1:-1].strip()
 if s.endswith('.'):s=s[:-1]
 return s.strip()
def project(row,source,target):
 assert type(row['semantic_content_faithful']) is bool
 assert row['status'] in ['full','partial','qualified','absent','unclear']
 assert (row['status']=='full')==row['semantic_content_faithful']
 assert row['view_form'] in ['asserted','reported','hypothetically_depicted','bare_denial','none']
 assert row['uncertainty_scope'] in ['none','holder_identity','holder_existence','proposition_content','unclear']
 view=row['view_text'];assert isinstance(view,str) and isinstance(row['notes'],str)
 assert not view or view in source
 eligible=row['view_form'] in ['asserted','reported','hypothetically_depicted'] and bool(view)
 identity=eligible and normalize(view)==normalize(target)
 full=bool(eligible and (row['semantic_content_faithful'] or identity))
 return {'full':full,'identity_override':bool(identity and not row['semantic_content_faithful']),
  'unresolved':row['status']=='unclear' and not identity,'original_status':row['status']}
def main(judge):
 assert os.environ.get('SLURM_JOB_ID')
 plan=json.loads((DEST/'plan.json').read_text());assert judge in plan['judges']
 assert hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()==plan['worker_sha256']
 rawfile=DEST/'packets.remote.json';assert hashlib.sha256(rawfile.read_bytes()).hexdigest()==plan['packet_file_sha256']
 packets=json.loads(rawfile.read_text());out=DEST/judge;out.mkdir(exist_ok=True)
 client=Client();envelope=0;prov=provider(judge);states=[]
 for p in packets:
  public=p['public'];pid=p['packet_id'];f=out/(pid+'.json')
  prompt=plan['rubric']+'\n'+plan['transport']+'\nDATA:\n'+json.dumps(public)
  body={'model':judge,'max_tokens':8192,'messages':[{'role':'user','content':prompt}]}
  if prov=='anthropic':body['output_config']={'effort':'low'}
  else:body['thinking']={'type':'disabled'}
  reservation=reserve(body,judge)
  # Envelope follows actual completed spend plus each next conservative reservation.
  if f.exists():
   prev=json.loads(f.read_text());envelope+=prev.get('cost_upper_usd',reservation);states.append(prev['state']);continue
  if envelope+reservation>plan['local_campaign_reserve_limits_usd'][prov]:states.append('campaign_budget_stop');break
  response=None
  try:
   response=client.call(judge,prompt,8192,'interview:measure-v1:'+pid+':'+judge)
   envelope+=response['cost_upper_usd'];rows=parse_json(response['text'])['decisions'];refs={r['id']:r['text'] for r in public['references']}
   ids=[r['id'] for r in rows];assert len(ids)==len(set(ids))==len(refs) and set(ids)==set(refs)
   decisions=[{'id':r['id'],**project(r,public['SOURCE'],refs[r['id']])} for r in rows]
   result={'state':'complete','packet_id':pid,'judge':judge,'decisions':decisions,'original_decisions':rows,
    'cost_upper_usd':response['cost_upper_usd'],'raw_digest':hashlib.sha256(json.dumps(response,sort_keys=True).encode()).hexdigest()}
  except Exception as error:
   if isinstance(error,RuntimeError) and 'budget' in str(error).lower():states.append('shared_budget_stop');break
   # Unknown transport failures remain reserved in the shared client ledger.
   envelope+=reservation if response is None else 0
   result={'state':'unresolved','packet_id':pid,'judge':judge,'error_type':type(error).__name__,'missing_is_not_negative':True,
    'cost_upper_usd':reservation if response is None else response['cost_upper_usd']}
  with f.open('x') as handle:json.dump(result,handle)
  states.append(result['state'])
  (DEST/('status-'+judge+'.json')).write_text(json.dumps({'attempted':len(states),'expected':160,'complete':states.count('complete'),'unresolved':states.count('unresolved'),'envelope_usd':envelope,'last':states[-1]},indent=2))
 (DEST/('status-'+judge+'.json')).write_text(json.dumps({'attempted':len(states),'expected':160,'complete':states.count('complete'),'unresolved':states.count('unresolved'),'envelope_usd':envelope,'last':states[-1] if states else None},indent=2))
 print(json.dumps({'judge':judge,'complete':states.count('complete'),'states':len(states),'last':states[-1]}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('judge');main(p.parse_args().judge)

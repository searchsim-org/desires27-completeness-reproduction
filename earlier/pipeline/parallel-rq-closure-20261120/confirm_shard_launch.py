"""Resource slicing only, prior to any generation: five identical scientific subgraphs."""
import hashlib,json,pathlib,shlex,subprocess,time
from confirm_design import expected_ids
from confirm_runner import shard_plan
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'development-replications-v1';CODE=BASE/'parallel-rq-code-v1'
def call(args):return subprocess.run(args,check=True,capture_output=True,text=True).stdout.strip()
def states(ids):
    rows=call(['sacct','-j',','.join(ids),'--format=JobIDRaw,State,Start','--parsable2','--noheader'])
    return {r[0]:{'state':r[1],'start':r[2]} for r in [x.split('|') for x in rows.splitlines()] if r[0] in ids}
def main():
    old=json.loads((ROOT/'submission.json').read_text());assert old['hardware']=='a100-sxm';oldids=list(old['jobs'].values());before=states(oldids)
    assert len(before)==5 and all((v['state']=='PENDING' or v['state'].startswith('CANCELLED')) and v['start'] in ['Unknown','None',''] for v in before.values())
    assert not list((ROOT/'outputs').glob('*.sqlite')),'No resharding after any physical generation storage is opened'
    plan=json.loads((ROOT/'plan.json').read_text());assert plan['development_only'];manifest=json.loads((ROOT/'persona-manifest.json').read_text());whole=expected_ids(plan,manifest);union={k:set() for k in whole}
    for shard in range(5):
        part,_=shard_plan(plan,shard)
        for key,ids in expected_ids(part,manifest).items():assert not union[key]&ids;union[key]|=ids
    assert union==whole and sum(map(len,whole.values()))==918
    backup=ROOT/'plan-before-resource-sharding.json'
    if not backup.exists():backup.write_bytes((ROOT/'plan.json').read_bytes());(ROOT/'submission-a100-unstarted.json').write_text(json.dumps(old,indent=2))
    original_plan_hash=hashlib.sha256(backup.read_bytes()).hexdigest()
    runner=CODE/'confirm_runner.py';plan['code_sha256']['confirm_runner.py']=hashlib.sha256(runner.read_bytes()).hexdigest()
    for name,value in plan['code_sha256'].items():assert hashlib.sha256((CODE/name).read_bytes()).hexdigest()==value
    for name,value in plan['source_material_sha256'].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value
    amendment={'reason':'Question-level scheduling permits short A100 backfill; no generation was issued before re-slicing.','authorization':'Root approved November20 one-question development sharding, same scientific settings, within10 requested GPUhours.','old_graph_state':before,'original_plan_sha256':original_plan_hash,'unchanged_scientific_fields':{k:v for k,v in plan.items() if k!='code_sha256'},'identity_union_matches':True,'physical_calls':918,'shards':5,'hardware':'a100-sxm','per_shard_stage_minutes':{'initial':10,'update':15,'final':20},'requested_max_gpu_hours':5*(10*2+15*2+20)/60,'no_reserved_data_read':True}
    # Amendment contains raw development identifiers, so remains remote.
    (ROOT/'resource-slicing-amendment.remote.json').write_text(json.dumps(amendment,indent=2));(ROOT/'plan.json').write_text(json.dumps(plan,indent=2))
    pending_cpu=['5354179','5354180','5354185'];cpu=states(pending_cpu);assert len(cpu)==3 and all((v['state']=='PENDING' or v['state'].startswith('CANCELLED')) and v['start'] in ['Unknown','None',''] for v in cpu.values())
    to_cancel=[j for j,v in {**before,**cpu}.items() if v['state']=='PENDING']
    if to_cancel:call(['scancel','--state=PENDING',*to_cancel])
    for _ in range(10):
        after=states(oldids+pending_cpu)
        if all(v['state'].startswith('CANCELLED') for v in after.values()):break
        time.sleep(.5)
    assert all(v['state'].startswith('CANCELLED') and v['start'] in ['Unknown','None',''] for v in after.values())
    receipt={'mode':'development','hardware':'a100-sxm','question_shards':5,'jobs':{},'requested_max_gpu_hours':amendment['requested_max_gpu_hours'],'original_graph_cancelled_unstarted':after,'annotation_cap_ceiling':.631}
    def submit(stage,family,shard,deps=None):
        # The same script establishes offline/cache environment. exec is replaced only to pass the resource shard argument.
        env='export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4; '
        cache=BASE/'cache'/family
        for key,folder in [('TRITON_CACHE_DIR','triton'),('TORCHINDUCTOR_CACHE_DIR','inductor'),('CUDA_CACHE_PATH','cuda'),('XDG_CACHE_HOME','xdg')]:env+='export '+key+'='+shlex.quote(str(cache/folder))+'; '
        shell=env+' '.join(shlex.quote(x) for x in ['__COMPLETENESS_GPU_PYTHON__',str(CODE/'confirm_gpu_env.py'),stage,family])+' && exec '+' '.join(shlex.quote(x) for x in ['__COMPLETENESS_GPU_PYTHON__',str(CODE/'confirm_runner.py'),'development',stage,family,'--shard',str(shard)])
        minutes={'initial':10,'update':15,'final':20}[stage];args=['sbatch','--parsable','--account=__COMPLETENESS_SLURM_ACCOUNT__','--partition=gpu','--qos=normal','--gres=gpu:a100-sxm:1','--cpus-per-task=4','--mem=31G','--time='+str(minutes),'--job-name','soa-d'+str(shard)+'-'+stage+'-'+family,'--output',str(ROOT/'logs'/(stage+'-'+family+'-shard-'+str(shard)+'-%j.log'))]
        if deps:args+=['--dependency','afterok:'+':'.join(deps)]
        j=call(args+['--wrap',shell]).split(';')[0];assert j.isdigit();receipt['jobs'][str(shard)+'-'+stage+'-'+family]=j;(ROOT/'submission.json').write_text(json.dumps(receipt,indent=2));return j
    finals=[]
    for shard in range(5):
        iq=submit('initial','qwen',shard);im=submit('initial','mistral',shard);uq=submit('update','qwen',shard,[iq,im]);um=submit('update','mistral',shard,[iq,im]);finals.append(submit('final','qwen',shard,[uq,um]))
    def cpu(name,script,deps,extra=None):
        shell=' '.join(shlex.quote(x) for x in ['python3',str(CODE/script),*(extra or [])]);j=call(['sbatch','--parsable','--account=__COMPLETENESS_SLURM_ACCOUNT__','--partition=general','--cpus-per-task=1','--mem=3G','--time=40','--dependency=afterok:'+':'.join(deps),'--job-name',name,'--output',str(CODE/(name+'-%j.log')),'--wrap',shell]).split(';')[0];assert j.isdigit();receipt['jobs'][name]=j;(ROOT/'submission.json').write_text(json.dumps(receipt,indent=2));return j
    merge=cpu('confirm-merge','confirm_merge.py',finals);prep=cpu('confirm-grade-prepare','confirm_grade.py',[merge],['prepare','--release',str(ROOT/'dev-measurement-release.json')]);grade=cpu('confirm-grade-execute','confirm_grade.py',[prep],['execute']);cpu('confirm-grade-results','confirm_grade_results.py',[grade]);receipt['status']='25 disjoint GPU stages plus merge and guarded grading';(ROOT/'submission.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))

if __name__=='__main__':main()

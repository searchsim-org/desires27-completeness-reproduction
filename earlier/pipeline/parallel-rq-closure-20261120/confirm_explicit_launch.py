"""Submit approved15-stage A100 correction plus CPUbank closure; no annotation."""
import json,os,pathlib,shlex,subprocess
from confirm_explicit_prepare import BASE,ROOT,CODE,checked_plan,save_new,sha

def main():
    assert os.environ.get('SLURM_JOB_ID');p=checked_plan();assert not (ROOT/'submission.json').exists();receipt={'protocol':'replay-v3-explicit-self-id','jobs':{},'generation_job_ids':[],'requested_gpu_hours':5*(17+17+12)/60,'expected_new_generation_calls':568,'borrowed_initial':320,'borrowed_direct':30,'annotation_launched':False,'provider_API_calls':0,'source_plan_sha256':sha(ROOT/'plan.json')}
    def record():
        temp=ROOT/'submission.tmp';temp.write_text(json.dumps(receipt,indent=2));temp.replace(ROOT/'submission.json')
    def submit(stage,family,shard,deps=None):
        cache=BASE/'cache'/family;env='export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4; '
        for name,folder in [('TRITON_CACHE_DIR','triton'),('TORCHINDUCTOR_CACHE_DIR','inductor'),('CUDA_CACHE_PATH','cuda'),('XDG_CACHE_HOME','xdg')]:env+='export '+name+'='+shlex.quote(str(cache/folder))+'; '
        py='__COMPLETENESS_GPU_PYTHON__';probe=[py,str(CODE/'confirm_explicit_env.py'),stage,family,str(shard)];run=[py,str(CODE/'confirm_explicit_runner.py'),stage,family,'--shard',str(shard)];shell=env+' '.join(map(shlex.quote,probe))+' && exec '+' '.join(map(shlex.quote,run));minutes=17 if stage=='update' else 12
        args=['sbatch','--parsable','--account=__COMPLETENESS_SLURM_ACCOUNT__','--partition=gpu','--qos=normal','--gres=gpu:a100-sxm:1','--ntasks=1','--cpus-per-task=4','--mem=31G','--time='+str(minutes),'--chdir='+str(CODE),'--job-name','soa-exp'+str(shard)+'-'+stage+'-'+family,'--output',str(ROOT/'logs'/(stage+'-'+family+'-shard-'+str(shard)+'-%j.log'))]
        if deps:args+=['--dependency','afterok:'+':'.join(deps)]
        job=subprocess.run(args+['--wrap',shell],check=True,capture_output=True,text=True).stdout.strip().split(';')[0];assert job.isdigit();receipt['jobs'][str(shard)+'-'+stage+'-'+family]=job;receipt['generation_job_ids'].append(job);record();return job
    finals=[]
    for shard in range(5):uq=submit('update','qwen',shard);um=submit('update','mistral',shard);finals.append(submit('final','qwen',shard,[uq,um]))
    shell='python3 '+shlex.quote(str(CODE/'confirm_explicit_merge.py'));job=subprocess.run(['sbatch','--parsable','--account=__COMPLETENESS_SLURM_ACCOUNT__','--partition=general','--ntasks=1','--cpus-per-task=1','--mem=3G','--time=10','--chdir='+str(CODE),'--dependency=afterok:'+':'.join(finals),'--job-name','soa-explicit-bank','--output',str(ROOT/'logs/merge-%j.log'),'--wrap',shell],check=True,capture_output=True,text=True).stdout.strip().split(';')[0];assert job.isdigit();receipt['jobs']['bank-merge']=job;receipt['bank_writer_job_id']=job;record();print(json.dumps(receipt))

if __name__=='__main__':main()

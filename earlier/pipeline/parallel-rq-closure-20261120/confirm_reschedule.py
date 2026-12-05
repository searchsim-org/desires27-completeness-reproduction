"""Approved resource-only reallocation of a NEVER-STARTED development graph."""
import json,pathlib,shlex,subprocess,time
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'development-replications-v1';CODE=BASE/'parallel-rq-code-v1'


def states(ids):
    out=subprocess.run(['sacct','-j',','.join(ids),'--format=JobIDRaw,State,Start','--parsable2','--noheader'],check=True,capture_output=True,text=True).stdout
    return {a[0]:{'state':a[1],'actual_start':a[2]} for a in (x.split('|') for x in out.splitlines()) if a[0] in ids}


def main():
    old=json.loads((ROOT/'submission.json').read_text());ids=list(old['jobs'].values());before=states(ids)
    assert len(before)==5 and all(v['state']=='PENDING' and v['actual_start'] in ['Unknown','None',''] for v in before.values()),'Only never-started jobs may be cancelled'
    assert not list((ROOT/'outputs').glob('*.sqlite')),'A generation stage already opened output storage'
    amendment={'authorization':'Parent/root approved RTX3090 resource-only change, same scientific generation settings, <=10requestedGPUh','before':before,'original_submission':old,
        'reason':'L40S queue predicted starts Nov21~21:45/23:46; nodeviserion had8idleRTX3090. No model code, prompt, dtype, cap, seed or source material changes.',
        'hardware':'gpu:rtx_3090:1','interpretation':'Run/seed plus hardware replication versus original L40S, not pure seed variance.'}
    (ROOT/'allocation-amendment.json').write_text(json.dumps(amendment,indent=2));(ROOT/'submission-original-l40s.json').write_text(json.dumps(old,indent=2))
    # State filter prevents a scheduler race from cancelling a job that has just started.
    subprocess.run(['scancel','--state=PENDING',*ids],check=True)
    for _ in range(5):
        after=states(ids)
        if all(v['state'].startswith('CANCELLED') for v in after.values()):break
        time.sleep(1)
    assert len(after)==5 and all(v['state'].startswith('CANCELLED') and v['actual_start'] in ['Unknown','None',''] for v in after.values()),'Do not resubmit if any original job started'
    amendment['after_cancellation']=after;(ROOT/'allocation-amendment.json').write_text(json.dumps(amendment,indent=2))
    receipt={'mode':'development','jobs':{},'requested_max_gpu_hours':10,'annotation_launched':False,'hardware':'rtx_3090','replaces_never_started':ids}
    def submit(stage,family,deps=None):
        shell=' '.join(shlex.quote(x) for x in ['__COMPLETENESS_GPU_PYTHON__',str(CODE/'confirm_gpu_env.py'),stage,family])+' && exec '+' '.join(shlex.quote(x) for x in ['bash',str(CODE/'confirm_slurm.sh'),'development',stage,family])
        cmd=['sbatch','--parsable','--account=__COMPLETENESS_SLURM_ACCOUNT__','--partition=gpu','--qos=normal','--gres=gpu:rtx_3090:1','--cpus-per-task=4','--mem=31G','--time=02:00:00','--job-name','soa-dev-'+stage+'-'+family,'--output',str(ROOT/'logs'/(stage+'-'+family+'-%j.log'))]
        if deps:cmd+=['--dependency','afterok:'+':'.join(deps)]
        cmd+=['--wrap',shell];job=subprocess.run(cmd,check=True,capture_output=True,text=True).stdout.strip().split(';')[0];assert job.isdigit()
        receipt['jobs'][stage+'-'+family]=job;(ROOT/'submission.json').write_text(json.dumps(receipt,indent=2));return job
    iq=submit('initial','qwen');im=submit('initial','mistral');uq=submit('update','qwen',[iq,im]);um=submit('update','mistral',[iq,im]);submit('final','qwen',[uq,um]);receipt['status']='resubmitted unchanged experiment on approved idle hardware';(ROOT/'submission.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))


if __name__=='__main__':main()

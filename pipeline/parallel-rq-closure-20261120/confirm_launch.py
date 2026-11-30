"""Submit the frozen staged GPU graph. No raw question/reference reads or model APIs."""
import argparse,hashlib,json,pathlib,subprocess
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')


def main(mode):
    root=BASE/('development-replications-v1' if mode=='development' else 'confirmation-v1');plan=json.loads((root/'plan.json').read_text())
    if mode=='development':assert plan['development_only'] and len(plan['allowed_issues'])==5 and plan['repetitions']==[1,2]
    else:
        assert not plan['development_only'] and len(plan['allowed_issues'])==55 and plan['repetitions']==[0,1,2]
        assert hashlib.sha256((root/'scientific-release.json').read_bytes()).hexdigest()==plan['scientific_release_sha256']
    assert not (root/'submission.json').exists(),'Do not blindly resubmit a stage graph'
    for name,expected in plan['code_sha256'].items():assert hashlib.sha256(pathlib.Path(__file__).with_name(name).read_bytes()).hexdigest()==expected
    script=pathlib.Path(__file__).with_name('confirm_slurm.sh');(root/'logs').mkdir(exist_ok=True)
    receipt={'mode':mode,'jobs':{},'requested_max_gpu_hours':10 if mode=='development' else 110,'annotation_launched':False}
    def submit(stage,family,dependency=None):
        cmd=['sbatch','--parsable','--job-name','soa-'+mode[:3]+'-'+stage+'-'+family,'--output',str(root/'logs'/(stage+'-'+family+'-%A_%a.log'))]
        if mode=='confirmation':cmd+=['--array','0-10']
        if dependency:cmd+=['--dependency','afterok:'+':'.join(dependency)]
        cmd += [str(script),mode,stage,family]
        job=subprocess.run(cmd,check=True,capture_output=True,text=True).stdout.strip().split(';')[0];assert job.isdigit()
        receipt['jobs'][stage+'-'+family]=job;(root/'submission.json').write_text(json.dumps(receipt,indent=2));return job
    iq=submit('initial','qwen');im=submit('initial','mistral')
    uq=submit('update','qwen',[iq,im]);um=submit('update','mistral',[iq,im])
    submit('final','qwen',[uq,um]);receipt['status']='submitted all five stages';(root/'submission.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['development','confirmation']);a=parser.parse_args();main(a.mode)

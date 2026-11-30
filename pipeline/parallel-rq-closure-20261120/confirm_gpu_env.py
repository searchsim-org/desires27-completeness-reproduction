"""Run-level hardware provenance; exits before the unchanged generation script starts."""
import json,os,pathlib,subprocess,sys
import torch
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118/development-replications-v1')
assert os.environ.get('SLURM_JOB_ID') and torch.cuda.is_available()
assert torch.cuda.is_bf16_supported(),'No dtype or model change is authorized'
d={'slurm_job_id':os.environ['SLURM_JOB_ID'],'stage':sys.argv[1],'family':sys.argv[2],'gpu':torch.cuda.get_device_name(0),'compute_capability':torch.cuda.get_device_capability(0),
    'gpu_memory_bytes':torch.cuda.get_device_properties(0).total_memory,'torch':torch.__version__,'torch_cuda':torch.version.cuda,'bf16_supported':torch.cuda.is_bf16_supported(),
    'driver_versions':subprocess.run(['nvidia-smi','--query-gpu=driver_version','--format=csv,noheader'],capture_output=True,text=True,check=True).stdout.strip().splitlines(),
    'scientific_variation':'New run/seed plus hardware realization versus original L40S; not pure seed variation.'}
(BASE/'logs'/('environment-'+sys.argv[1]+'-'+sys.argv[2]+'-'+d['slurm_job_id']+'.json')).write_text(json.dumps(d,indent=2));print(json.dumps(d))

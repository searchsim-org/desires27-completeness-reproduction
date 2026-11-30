"""Probe only the allocated A100 runtime before opening generation storage."""
import json,os,pathlib,subprocess,sys
import torch
from confirm_explicit_prepare import ROOT
assert os.environ.get('SLURM_JOB_ID') and torch.cuda.is_available() and torch.cuda.is_bf16_supported();assert 'A100' in torch.cuda.get_device_name(0)
d={'job_id':os.environ['SLURM_JOB_ID'],'stage':sys.argv[1],'family':sys.argv[2],'shard':int(sys.argv[3]),'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__,'torch_cuda':torch.version.cuda,'bf16':True,'driver':subprocess.run(['nvidia-smi','--query-gpu=driver_version','--format=csv,noheader'],check=True,capture_output=True,text=True).stdout.strip().splitlines()};(ROOT/'logs'/('environment-'+d['job_id']+'.json')).write_text(json.dumps(d,indent=2));print(json.dumps(d))

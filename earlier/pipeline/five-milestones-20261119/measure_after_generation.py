"""Restore persistent allowance only after generation integrity, then finish unstarted work."""
import fcntl,json,os,pathlib
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'five-milestone-measurement-v3'
assert os.environ.get('SLURM_JOB_ID');assert json.loads((BASE/'facilitator-replay-v3/integrity.json').read_text())['complete']
with (ROOT/'budget.lock').open('a') as h:
 fcntl.flock(h,fcntl.LOCK_EX);b=json.loads((ROOT/'budget.json').read_text());b['cap']=2.5;b['technical_reservation_stop']=False;b['resume_after_generation_integrity']=True;t=ROOT/'budget.tmp';t.write_text(json.dumps(b));t.replace(ROOT/'budget.json')
os.execvp('python3',['python3',str(BASE/'five-milestones-code/measure_identity.py')])

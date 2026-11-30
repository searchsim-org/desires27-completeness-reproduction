"""Exact frozen-reference RQ projections after the census writer is closed."""
from study_prompts import prompt as _prompt
import json,os,pathlib
import analyze,context
ROOT=analyze.OUT;OUT=ROOT/'single-case-census-v1'


def main():
    assert os.environ.get('SLURM_JOB_ID');summary=json.loads((OUT/'summary.json').read_text());assert summary['complete'],'Census incomplete: resume writer, do not present partial-bank RQs'
    parent=json.loads((ROOT/'plan.remote.json').read_text());validation=ROOT/'probability-validation-v1'
    # Reuse the single-case controls for this same rubric, not the failed frame-format labels.
    for t in parent['controls']:
        values={}
        for r in t['public']['references']:
            rid=analyze.digest(['validation-control',t['task_id'],r['id']]);p=validation/'decisions.remote'/(rid+'.json')
            values[r['id']]=json.loads(p.read_text()).get('value') if p.exists() else None
        (OUT/'decisions'/(t['task_id']+'.json')).write_text(json.dumps({'state':'reused_single_case_control','values':values}))
    analyze.OUT=OUT;analyze.main();context.OUT=OUT;context.main()
    p=OUT/'rq-report.json';report=json.loads(p.read_text());report.update(measurement_version='complete single-case source-reference census',
        reference_sampling_uncertainty=False,controls_reused_from_identical_single_case_protocol=True,
        note=_prompt('rq-development-closure-20261119', 'census_analyze.20.13'))
    p.write_text(json.dumps(report,indent=2))


if __name__=='__main__':main()

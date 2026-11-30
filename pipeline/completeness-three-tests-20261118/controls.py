"""Remote production-prompt negative controls; no rejudging or score correction."""
import ast, hashlib, json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / 'code'))
from run import Client, ROOT, MODELS, parse_json, reserve, provider

OUT = ROOT / 'three-tests-20261118'

def main():
    assert os.environ.get('SLURM_JOB_ID'), 'Remote allocation required'
    OUT.mkdir(exist_ok=True)
    source = (ROOT / 'code/run.py').read_text()
    fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'measure')
    expr = next(n.value for n in ast.walk(fn) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'prompt' for t in n.targets))
    prompt_code = compile(ast.Expression(expr), '<frozen production prompt>', 'eval')
    cases = json.loads((ROOT / 'pilot-cases.json').read_text())
    plan = {'cases': [c['id'] for c in cases], 'judges': ['deepseek-flash', 'claude-sonnet-5-5'],
            'controls': ['empty', 'okay', 'okay_ten', 'wrong_issue'],
            'wrong_issue_rule': 'next case in frozen order; Sonnet initial answer zero; not assumed semantically negative',
            'run_sha256': hashlib.sha256(source.encode()).hexdigest(),
            'script_sha256': hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
            'supplementary_reservation_limits': {'anthropic': 1.5, 'deepseek': .5},
            'no_subtraction': True, 'existing_primary_unchanged': True}
    freeze = OUT / 'control-freeze.json'
    if freeze.exists():
        assert json.loads(freeze.read_text()) == plan
    else:
        with freeze.open('x') as f: json.dump(plan, f, indent=2)
    client = Client(); summaries = []
    # Conservative campaign allowance counts full reservations, not discounted realized costs.
    spent = {k: 0. for k in plan['supplementary_reservation_limits']}
    for judge in plan['judges']:
      prov = provider(judge)
      for ci, case in enumerate(cases):
        other = cases[(ci + 1) % len(cases)]
        gen = json.loads((ROOT / 'generations' / (other['id'] + '-claude-sonnet-5-5.json')).read_text())
        variants = {'empty': {'0': ''}, 'okay': {'0': 'Okay.'},
                    'okay_ten': {str(i): 'Okay.' for i in range(10)},
                    'wrong_issue': {'0': gen['sets']['initial'][0]['text']}}
        for kind, witnesses in variants.items():
          refs = case['references']
          prompt = eval(prompt_code, {'json': json, 'case': case, 'refs': refs, 'witnesses': witnesses})
          body = {'model': judge, 'max_tokens': 8192, 'messages': [{'role': 'user', 'content': prompt}]}
          if prov == 'anthropic': body['output_config'] = {'effort': 'low'}
          else: body['thinking'] = {'type': 'disabled'}
          amount = reserve(body, judge)
          row = {'case_index': ci, 'dataset': case['dataset'], 'judge': judge, 'control': kind, 'references': len(refs)}
          if spent[prov] + amount > plan['supplementary_reservation_limits'][prov]:
            summaries.append(dict(row, state='supplementary_budget_limit')); continue
          spent[prov] += amount
          try:
            response = client.call(judge, prompt, 8192, 'controls:production-null-v1:' + str(ci) + ':' + kind + ':' + judge)
            decisions = parse_json(response['text'])['decisions']
            expected = {r['id'] for r in refs}
            assert len(decisions) == len(expected) and {d['id'] for d in decisions} == expected
            assert all(d['status'] in ['full','partial','absent','unclear'] for d in decisions)
            full = [d for d in decisions if d['status'] == 'full']
            accepted = [d for d in full if d.get('output_id') in witnesses and isinstance(d.get('quote'), str) and d['quote'] and d['quote'] in witnesses[d['output_id']]]
            row.update(state='complete', raw_full=len(full), witnessed_full=len(accepted), invalid_full_witnesses=len(full)-len(accepted), unclear=sum(d['status']=='unclear' for d in decisions))
          except Exception as e:
            row.update(state='unresolved', error_type=type(e).__name__)
          summaries.append(row)
          (OUT / 'controls-summary.json').write_text(json.dumps({'rows': summaries, 'reservation_envelope_used': spent, 'human_validated': False}, indent=2))
    (OUT / 'controls-summary.json').write_text(json.dumps({'rows': summaries, 'reservation_envelope_used': spent, 'human_validated': False}, indent=2))
    print(json.dumps({'frames': len(summaries), 'completed': sum(r['state']=='complete' for r in summaries)}))

if __name__ == '__main__': main()

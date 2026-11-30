"""Evidence-constrained explanations, separate from the primary matching labels."""
from study_prompts import prompt as _prompt
import json,sys,pathlib
OLD=pathlib.Path(__file__).resolve().parents[1]/'rq-development-closure-20261119'
if not OLD.exists():OLD=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118/rq-closure-code-v1')
sys.path.insert(0,str(OLD))
from core import parse
from validate import blocks

RUBRIC=_prompt('matching-resolution-20261120', 'diagnostic.9.7')
REASONS=set('complete missing_action missing_actor missing_condition missing_reason wrong_scope wrong_force wrong_binding opposite attribution topic_only ambiguous other'.split())


def interval(source,a,b):
    ss=blocks(source)
    if type(a) is not int or type(b) is not int or not 0<=a<=b<len(ss):raise ValueError('Invalid interval')
    q=''.join(ss[a:b+1])
    if not q.strip() or q not in source:raise ValueError('Empty or inexact evidence')
    return q


def project(text,reference,source):
    try:
        d=parse(text)
        if d['v'] not in ['full','partial','absent','unclear']:raise ValueError('Invalid status')
        if not isinstance(d['reasons'],list) or not d['reasons'] or not set(d['reasons'])<=REASONS:raise ValueError('Invalid reasons')
        if not isinstance(d['requirements'],list) or not 1<=len(d['requirements'])<=4:raise ValueError('Invalid requirements')
        for r in d['requirements']:
            if not isinstance(r['r'],str) or not r['r'].strip() or r['r'] not in reference:raise ValueError('Invented reference evidence')
            if r['v'] not in ['expressed','missing','contradicted','unclear']:raise ValueError('Invalid requirement status')
            if r['v']=='expressed':r['source_quote']=interval(source,r['s'],r['e'])
            elif r.get('s') is not None or r.get('e') is not None:raise ValueError('Evidence on non-expression')
        if d['v']=='full':
            d['source_quote']=interval(source,d['ws'],d['we'])
            if any(r['v']!='expressed' or not d['ws']<=r['s']<=r['e']<=d['we'] for r in d['requirements']):raise ValueError('Full inconsistent with requirements')
        elif d.get('ws') is not None or d.get('we') is not None:raise ValueError('Whole evidence on non-full')
        return {'valid_structure':True,'diagnosis':d}
    except (ValueError,TypeError,KeyError,AssertionError):return {'valid_structure':False,'diagnosis':None}

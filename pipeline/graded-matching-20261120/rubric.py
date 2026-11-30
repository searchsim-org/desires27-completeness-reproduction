"""Frozen reference-only requirements and ordinal source expression. No raw local data."""
from study_prompts import prompt as _prompt
import json,re

MAP=_prompt('graded-matching-20261120', 'rubric.4.4')
AUDIT=_prompt('graded-matching-20261120', 'rubric.5.6')
GRADE=_prompt('graded-matching-20261120', 'rubric.6.6')


def obj(text):
    start=text.find('{')
    if start<0:raise ValueError('No JSON')
    def unique(rows):
        d={}
        for k,v in rows:
            if k in d:raise ValueError('Duplicate field')
            d[k]=v
        return d
    d,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(text,start)
    if '{' in text[end:]:raise ValueError('Multiple JSON objects')
    return d


def words(text):return [m.group() for m in re.finditer(r'\S+',text)]


def map_result(text,reference):
    try:
        d=obj(text);ww=words(reference);covered=set()
        assert type(d['unclear']) is bool and isinstance(d['required'],list) and 1<=len(d['required'])<=4 and isinstance(d['optional'],list)
        for x in d['required']+d['optional']:
            a,b=x['s'],x['e'];assert type(a) is type(b) is int and 0<=a<=b<len(ww)
            covered.update(range(a,b+1));x['reference_quote']=' '.join(ww[a:b+1])
        assert covered==set(range(len(ww)))
        assert all(isinstance(x['t'],str) and x['t'].strip() for x in d['required'])
        return {'valid':True,'map':d,'unresolved':d['unclear']}
    except (ValueError,KeyError,TypeError,AssertionError):return {'valid':False,'map':None,'unresolved':True}


def grade_result(text,source,n):
    try:
        d=obj(text);assert d['v'] in ['F','P','A','U'] and isinstance(d['r'],list) and len(d['r'])==n
        assert all(isinstance(r,list) and len(r)==2 and type(r[0]) is int and r[1] in ['E','P','M','C','U'] for r in d['r'])
        assert sorted(r[0] for r in d['r'])==list(range(n));vv=[r[1] for r in d['r']]
        if d['v']=='F':assert all(v=='E' for v in vv)
        if d['v']=='P':assert any(v in ['E','P'] for v in vv)
        if d['v']=='A':assert all(v in ['M','C'] for v in vv)
        if d['v'] in ['F','P']:
            a,b=d['w'];ss=source.splitlines(keepends=True) or [''];assert type(a) is type(b) is int and 0<=a<=b<len(ss)
            quote=''.join(ss[a:b+1]);assert quote.strip() and quote in source;d['quote']=quote
        else:assert d['w'] is None
        return {'valid':True,'grade':d['v'],'record':d}
    except (ValueError,KeyError,TypeError,AssertionError):return {'valid':False,'grade':'U','record':None}


def value(grade,metric):
    if grade=='U':return 0,1
    yes=grade=='F' if metric=='full' else grade in ['F','P']
    return int(yes),int(yes)

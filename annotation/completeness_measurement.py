"""Scope definitions and conservative reference-relative completeness measurement."""
import hashlib,json,zipfile
from collections import Counter

LABELS={'fully_expressed','partially_expressed','absent','contradicted','unclear'}
FIT={'shared_reason','shared_position_only','incompatible','unclear'}
ENDORSE={'endorsed','mentioned_only','rejected','unclear'}


def digest_cards(cards):
    return hashlib.sha256(json.dumps(cards,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def scope_ids(run,condition,events,round_id):
    """Independent prefixes match total call allowance; probes stay out of public scope."""
    ids=run['conditions'][condition]['event_ids'];n=run['population']
    if condition in ('repeated_sampling','independent_personas'):
        prefix=ids[:n*(1+2*round_id)]
        return {'public_cumulative':prefix,'all_generated_cumulative':prefix,'endpoint':prefix[-n:]}
    initial=ids[:n]
    public=initial+[i for i in ids[n:] if events[i]['role']=='public' and events[i]['round']<=round_id]
    generated=initial+[i for i in ids[n:] if events[i]['round']<=round_id]
    endpoint=initial if round_id==0 else [i for i in ids[n:] if events[i]['role']=='endpoint' and events[i]['round']==round_id]
    if len(endpoint)!=n:raise ValueError('Incomplete endpoint population')
    return {'public_cumulative':public,'all_generated_cumulative':generated,'endpoint':endpoint}


def score_scope(event_ids,reference_ids,judgments,reference_decisions):
    """Score only explicit pair judgments against human-approved references.

    Missing pairs are errors. Unclear decisions yield bounds rather than a coerced
    negative label. The caller must establish matcher validity before supplying
    automated judgments; this function supplies no automatic validation approval.
    """
    if not event_ids or len(set(event_ids))!=len(event_ids):raise ValueError('Empty or duplicate event IDs')
    if not reference_ids or len(set(reference_ids))!=len(reference_ids):raise ValueError('Empty or duplicate reference IDs')
    if set(reference_ids)!=set(reference_decisions):raise ValueError('Reference decision set mismatch')
    if any(reference_decisions[r] not in ('approved','rejected') for r in reference_ids):
        raise ValueError('Human reference decisions incomplete')
    refs=[r for r in reference_ids if reference_decisions[r]=='approved']
    if not refs:raise ValueError('No approved references')
    covered=[];unresolved=[]
    for ref in refs:
        labels=[]
        for event in event_ids:
            if (event,ref) not in judgments:raise ValueError('Missing judgment; partial frames cannot be scored')
            label=judgments[event,ref]
            if label not in LABELS:raise ValueError('Invalid match label')
            labels.append(label)
        if 'fully_expressed' in labels:covered.append(ref)
        elif 'unclear' in labels:unresolved.append(ref)
    lower=len(covered)/len(refs);upper=(len(covered)+len(unresolved))/len(refs)
    return {'references':len(refs),'covered_reference_ids':covered,'unresolved_reference_ids':unresolved,
            'lower':lower,'upper':upper,'completeness':lower if lower==upper else None}


def load_human_export(path,cards,annotator):
    """Read the offline tool's ZIP in memory; reject mismatched or partial exports."""
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>20_000_000:raise ValueError('Export too large')
        if len(z.namelist())!=len(set(z.namelist())):raise ValueError('Duplicate ZIP member')
        manifest=json.loads(z.read('manifest.json'))
        if manifest['annotator']!=annotator or manifest['input_sha256']!=digest_cards(cards):raise ValueError('Wrong annotator or card pack')
        if manifest['status']!='complete' or manifest['reviewed_cases']!=len(cards) or manifest['total_cases']!=len(cards):raise ValueError('Incomplete human export')
        rows=[json.loads(x) for x in z.read(annotator+'_annotations.jsonl').decode().splitlines() if x.strip()]
    by_id={c['card_id']:c for c in cards};found={}
    for r in rows:
        key=r['card_id']
        if key not in by_id or key in found:raise ValueError('Unknown or duplicate card')
        task=by_id[key]['task']
        if r['task']!=task or r['annotator_id']!=annotator or not r['reviewed']:raise ValueError('Unreviewed or wrong-identity label')
        if r.get('rubric_version')!=manifest['rubric_version']:raise ValueError('Rubric mismatch')
        if r['label'] not in (FIT if task=='reference_fit' else LABELS):raise ValueError('Invalid human label')
        if task=='response_match' and r['endorsement'] not in ENDORSE:raise ValueError('Missing endorsement')
        if task=='reference_fit' and r['endorsement']!='':raise ValueError('Unexpected endorsement')
        found[key]=r
    if set(found)!=set(by_id):raise ValueError('Missing human labels')
    return found


def agreement(a,b):
    if not a or set(a)!=set(b):raise ValueError('Agreement requires identical nonempty case sets')
    pairs=[(a[k]['label'],b[k]['label']) for k in sorted(a)]
    ca=Counter(x for x,y in pairs);cb=Counter(y for x,y in pairs);n=len(pairs)
    observed=sum(x==y for x,y in pairs)/n;chance=sum(ca[k]*cb[k] for k in set(ca)|set(cb))/n**2
    return {'cases':n,'exact_agreement':observed,'cohen_kappa':(observed-chance)/(1-chance) if chance<1 else None,
            'disagreement_card_ids':[k for k in sorted(a) if a[k]['label']!=b[k]['label'] or a[k]['endorsement']!=b[k]['endorsement']],
            'interpretation':'Human inter-annotator agreement; not matcher accuracy or adjudication'}

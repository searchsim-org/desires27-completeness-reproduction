"""Fixed set operations for native judged additional-perspective coverage.

This module does not make semantic judgments. Callers supply complete recorded
judgments and an issue-specific, independently frozen canonical class mapping.
"""
from collections import defaultdict

STATUSES={'present','absent','unclear'}
RELEVANCE={'yes','no','unclear'}
FACTS={'not_required','verified','unresolved','contradicted'}

def frame_scores(source_ids,source_units,classes,judgments,reference_classes,judges=('judge_a','judge_b')):
    if not source_ids or not reference_classes:raise ValueError('Empty frame or reference')
    refs=set(reference_classes);units=[]
    for sid in set(source_ids):
        if sid not in source_units:raise ValueError('Missing extraction; no partial scoring')
        units.extend(source_units[sid])
    units=set(units);covered={j:set() for j in judges};new={j:set() for j in judges};unresolved={j:set() for j in judges};strict_ref=set();strict_new=set();pending_facts=set()
    for uid in units:
        if uid not in classes:raise ValueError('Canonicalization missing')
        cls=classes[uid];per=[]
        for judge in judges:
            if (uid,judge) not in judgments:raise ValueError('Missing semantic judgment')
            row=judgments[uid,judge]
            if row['panel_status'] not in STATUSES or row['relevant'] not in RELEVANCE or row['factual_status'] not in FACTS:raise ValueError('Invalid judgment state')
            hits=set(row['covers_reference'])
            if not hits<=refs:raise ValueError('Reference from different frame')
            covered[judge]|=hits
            # A source-level uncertainty flag can concern a truncated tail while
            # this particular explicit atom is supported by its complete source.
            supported = row.get('grounded') == 'yes' if 'grounded' in row else row.get('extraction_state') != 'uncertain'
            is_new=row['panel_status']=='absent' and row['relevant']=='yes' and row['factual_status'] in ('not_required','verified') and supported
            if is_new:new[judge].add(cls)
            elif row['panel_status']!='present' and row['relevant']!='no' and row['factual_status']!='contradicted':unresolved[judge].add(cls)
            if row['panel_status']=='absent' and row['factual_status']=='unresolved':pending_facts.add(cls)
            per.append((hits,is_new))
        strict_ref|=set.intersection(*(hits for hits,isnew in per))
        if all(isnew for hits,isnew in per):strict_new.add(cls)
    return {'reference_count':len(refs),'judges':{j:{'reference_coverage':len(covered[j])/len(refs),'covered_reference_classes':sorted(covered[j]),'additional_classes':sorted(new[j]),'additional_count':len(new[j]),'normalized_additional_gain':len(new[j])/len(refs),'unresolved_candidate_classes':sorted(unresolved[j]-new[j])} for j in judges},'same_witness_consensus':{'reference_coverage':len(strict_ref)/len(refs),'additional_count':len(strict_new),'additional_classes':sorted(strict_new),'normalized_additional_gain':len(strict_new)/len(refs)},'factual_verification_pending_classes':sorted(pending_facts),'interpretation':'Conditional automated assessments; consensus is not human ground truth or statistical confidence.'}

def public_endpoint_transition(initial,public,endpoint):
    i,p,e=map(set,(initial,public,endpoint))
    if not i<=p:raise ValueError('Public cumulative scope excludes initial set')
    return {'initial_retained':sorted(i&e),'initial_missing_at_endpoint':sorted(i-e),'new_in_public':sorted(p-i),'new_public_at_endpoint':sorted((p-i)&e),'new_public_missing_at_endpoint':sorted((p-i)-e),'endpoint_only':sorted(e-p)}

def paired_difference(private,discussion):
    if private['reference_count']!=discussion['reference_count']:raise ValueError('Different reference denominators')
    if set(private['judges'])!=set(discussion['judges']):raise ValueError('Different judges')
    return {j:{'reference_coverage_difference':discussion['judges'][j]['reference_coverage']-private['judges'][j]['reference_coverage'],'additional_count_difference':discussion['judges'][j]['additional_count']-private['judges'][j]['additional_count']} for j in private['judges']}

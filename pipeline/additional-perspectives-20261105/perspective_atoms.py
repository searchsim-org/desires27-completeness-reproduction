"""Lossless typed projection of extracted positions and supporting considerations.

No semantic labels are generated here. Native extraction already supplies the
stance/reason binding. Typed atoms make that binding explicit for separate counts.
"""
import hashlib,json

def project(record):
    u=record['unit'];common={k:v for k,v in record.items() if k not in ['unit_id','unit']};atoms=[]
    if u['stance']:
        atoms.append({'axis':'position','stance':u['stance'],'reason':''})
    if u['reason']:
        atoms.append({'axis':'consideration','stance':u['stance'],'reason':u['reason']})
    if not atoms:raise ValueError('Extraction unit has no expressed content')
    for atom in atoms:
        uid=hashlib.sha256(json.dumps([record['unit_id'],atom],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        yield {**common,'atom_id':uid,'parent_unit_id':record['unit_id'],**atom,'evidence':u['evidence'],'factual_premises':u['factual_premises'],'attribution':u['attribution']}

def same_role(a,b):
    # Sensitivity restriction only. Primary matching permits semantic coverage across roles.
    return a['axis']==b['axis']

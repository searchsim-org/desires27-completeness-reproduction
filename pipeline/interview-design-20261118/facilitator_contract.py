"""Mechanical provenance checks, explicitly not semantic approval of facilitation."""
def validate_message(message, contributions):
    if not isinstance(message,dict) or set(message)!={'requests'}:
        raise ValueError('Expected only requests')
    requests=message['requests']
    if not isinstance(requests,list) or len(requests)>3:
        raise ValueError('At most three clarification requests')
    seen=set()
    for row in requests:
        if not isinstance(row,dict) or set(row)!={'contribution_id','source_quote','clarification_question'}:
            raise ValueError('Unexpected clarification fields')
        cid=row['contribution_id'];quote=row['source_quote'];question=row['clarification_question']
        if cid not in contributions:raise ValueError('Unknown contributor')
        if not isinstance(quote,str) or not quote or quote not in contributions[cid]:
            raise ValueError('Evidence must be an exact nonempty quote from the cited source')
        if not isinstance(question,str) or not question.strip():raise ValueError('Missing clarification question')
        if (cid,quote) in seen:raise ValueError('Repeated evidence request')
        seen.add((cid,quote))
    return {'mechanical_provenance_passed':True,'semantic_audit_required':bool(requests),
            'new_substantive_premises_ruled_out':False if requests else True}

def treatment_inputs(initial,agent_id,condition,facilitator=None):
    if agent_id not in initial:raise ValueError('Missing initial answer')
    if condition not in {'private','ordinary','facilitated'}:raise ValueError('Unknown treatment')
    if condition=='private':
        if facilitator is not None:raise ValueError('Private control cannot receive facilitator content')
        return {'contributions':{agent_id:initial[agent_id]},'facilitator':None}
    if condition=='ordinary' and facilitator is not None:raise ValueError('Ordinary control cannot receive facilitator content')
    if condition=='facilitated':
        if facilitator is None:raise ValueError('Facilitated treatment needs an explicit message, even if empty')
        validate_message(facilitator,initial)
    return {'contributions':dict(initial),'facilitator':facilitator}

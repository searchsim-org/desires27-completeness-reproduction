from facilitator_contract import treatment_inputs
def identified_inputs(initial,agent_id,condition,facilitator=None):
    result=treatment_inputs(initial,agent_id,condition,facilitator)
    result['your_contribution_id']=agent_id
    assert agent_id in result['contributions']
    return result

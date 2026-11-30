"""Protocol primitives; synthetic unit tests can run without any paper data."""
from study_prompts import prompt as _prompt
import hashlib,json,random
CONDITIONS=('repeated_sampling','independent_personas','private_continuation','deliberation')
SYSTEM=_prompt('full-rq-execution-20261105-v1__standard-generation', 'society_protocol.4.7')

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def personas(n,seed):
    rng=random.Random(seed)
    ages=[24,36,48,60,72];places=['urban','suburban','rural']
    return [{'agent_id':i,'profile':{'age':rng.choice(ages),'living_environment':rng.choice(places)},
             'source':'synthetic_template_not_population_representative'} for i in range(n)]

def view_prompt(question,profile,own=None,peers=None,endpoint=False):
    payload={'question':question}
    if profile is not None:payload['synthetic_profile']=profile
    if own is not None:payload['own_prior_statements']=own
    if peers is not None:payload['available_peer_statements']=peers
    instruction=_prompt('full-rq-execution-20261105-v1__standard-generation', 'society_protocol.19.16') if endpoint else _prompt('full-rq-execution-20261105-v1__standard-generation', 'society_protocol.19.93')
    return SYSTEM+'\n'+instruction+'\nCONTEXT:\n'+json.dumps(payload,ensure_ascii=False)

def peers_for(snapshot,agent_id,group_size=5):
    first=(agent_id//group_size)*group_size
    return [{'agent_id':i,'statement':text} for i,text in enumerate(snapshot) if i!=agent_id and first<=i<first+group_size]

def expected_calls(n,rounds):return n*(1+2*rounds)

def validate_config(config):
    if config['coverage_scoring']!='disabled_until_human_validation':raise ValueError('Coverage scoring is gated')
    if config['topic_grouping_status']!='pending_audit' or config['confirmatory_ready']:raise ValueError('Topic grouping is not yet validated')
    if config['rounds']<1 or any(n<2 for n in config['population_sizes']):raise ValueError('Invalid protocol dimensions')
    if config.get('deliberation_group_size',5)<2 or min(config['population_sizes'])<config.get('deliberation_group_size',5):raise ValueError('Invalid discussion group size')
    if config['max_new_tokens']<8 or config['batch_size']<1:raise ValueError('Invalid generation allowance')
    return config

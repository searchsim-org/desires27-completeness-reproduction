"""Pure confirmation design utilities. No question files or remote services opened."""
import collections,hashlib,json,math,random,statistics

PINS={
 'qwen':('Qwen/Qwen2.5-7B-Instruct','a09a35458c702b33eeacc393d103063234e8bc28','models--Qwen--Qwen2.5-7B-Instruct'),
 'mistral':('mistralai/Mistral-7B-Instruct-v0.3','c170c708c41dac9275d15a8fff4eca08d52bab71','models--mistralai--Mistral-7B-Instruct-v0.3')}


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def identity(stage,issue,repetition,candidate=None,selector=None,condition=None):
    return dict(namespace='paired-replication-confirmation-v1',stage=stage,issue=issue,repetition=repetition,candidate=candidate,selector=selector,condition=condition)
def event_id(stage,issue,repetition,candidate=None,selector=None,condition=None):
    return digest(identity(stage,issue,repetition,candidate,selector,condition))
def seed_for(stage,issue,repetition,candidate=None,selector=None):
    # Conditions share seeds, but repetitions/stages are distinct.
    return int(digest(['paired-replication-confirmation-v1',stage,issue,repetition,candidate,selector])[:8],16)%(2**31)
def treatment_inputs(initial,candidate,condition):
    assert candidate in initial
    if condition=='private':return {'contributions':{candidate:initial[candidate]},'facilitator':None}
    if condition=='ordinary':return {'contributions':dict(initial),'facilitator':None}
    raise ValueError('Existing private/ordinary treatments only')
def expected_ids(plan,manifest):
    result=collections.defaultdict(set)
    for repetition in plan['repetitions']:
        for issue in plan['allowed_issues']:
            for c in manifest['candidates']:
                result['initial',c['family']].add(event_id('initial',issue,repetition,c['candidate_id']))
        for cell in plan['cells']:
            issue,selector=cell['issue'],cell['selector']
            for c in cell['candidate_ids']:
                family=c.split(':',1)[0]
                for condition in ['private','ordinary']:
                    result['update',family].add(event_id('update',issue,repetition,c,None if condition=='private' else selector,condition))
            for condition in ['private','ordinary','direct']:
                result['final','qwen'].add(event_id('final',issue,repetition,selector=selector,condition=condition))
    return result


def check_release(release,contract_sha,roster_sha,measurement_sha):
    """Fail closed before any reserved question/reference data is read."""
    required=['measurement_ready','direct_baseline_reviewed','analysis_frozen','funding_ready']
    if not all(release.get(k) is True for k in required):raise ValueError('Scientific release gates not satisfied')
    expected={'analysis_contract_sha256':contract_sha,'roster_sha256':roster_sha,'measurement_rule_sha256':measurement_sha}
    if any(release.get(k)!=v for k,v in expected.items()):raise ValueError('Release hash mismatch')
    if release.get('reserved_question_count')!=55:raise ValueError('Reserved set size changed')
    return True


def one_reference_anchor(denominators):
    assert denominators and all(n>0 for n in denominators)
    return statistics.mean(1/n for n in denominators)


def generation_source_dir(base):return base/'interaction-development-v1'


def confirmation_header():
    return {'version':'confirmation-v1','development_only':False,'repetitions':[0,1,2],
        'conditions':['private','ordinary','direct'],'rounds':1,'temperature':.7,'top_p':.9,
        'max_input_tokens':8192,'output_caps':{'initial':256,'update':256,'final':768},'finalizer_family':'qwen'}


def planning_precision(single_run_sd_pp,questions,seeds,between_fraction):
    """Sensitivity formula, NOT an estimated variance-component model."""
    assert questions>0 and seeds>0 and 0<=between_fraction<=1
    variance=single_run_sd_pp**2*(between_fraction+(1-between_fraction)/seeds)/questions
    return math.sqrt(variance)

from study_prompts import prompt as _prompt
import io,json,pathlib,sqlite3,tempfile,unittest
from unittest.mock import patch
from confirm_design import event_id,identity,seed_for,treatment_inputs,expected_ids,check_release,planning_precision,generation_source_dir,confirmation_header
from confirm_runner import prompt_identity,shard_plan
from confirm_analysis import analyze,question_estimates
from confirm_budgeted import DeepStage
from confirm_grade import allocate_cost_only


class DesignTests(unittest.TestCase):
    def setUp(self):
        self.manifest={'candidates':[{'candidate_id':f'{f}:role-{i:02d}','family':f} for f in ['qwen','mistral'] for i in range(16)]}
        self.roster=[f'{f}:role-{i:02d}' for f in ['qwen','mistral'] for i in range(5)]
        self.plan={'repetitions':[1,2],'allowed_issues':['a','b','c','d','e'],'cells':[{'issue':q,'selector':s,'candidate_ids':self.roster} for q in ['a','b','c','d','e'] for s in ['complementary','top_individual','random']]}
    def test_physical_private_caching_and_repeated_seed_identity(self):
        ids=expected_ids(self.plan,self.manifest)
        self.assertEqual(len(ids['initial','qwen']),160);self.assertEqual(len(ids['initial','mistral']),160)
        self.assertEqual(len(ids['update','qwen']),200);self.assertEqual(len(ids['update','mistral']),200)
        self.assertEqual(len(ids['final','qwen']),90)
        self.assertNotEqual(event_id('initial','a',1,'qwen:role-00'),event_id('initial','a',2,'qwen:role-00'))
    def test_development_resource_shards_are_disjoint_exact_union(self):
        self.plan['development_only']=True;whole=expected_ids(self.plan,self.manifest);merged={k:set() for k in whole}
        for shard in range(5):
            part,suffix=shard_plan(self.plan,shard);self.assertEqual(len(part['allowed_issues']),1);self.assertEqual(suffix,'-shard-'+str(shard).zfill(2))
            for key,ids in expected_ids(part,self.manifest).items():
                self.assertFalse(merged[key]&ids);merged[key]|=ids
        self.assertEqual(merged,whole)
    def test_merge_checks_all_918_source_attempts_and_restores_90_endpoints(self):
        import contextlib,hashlib,confirm_merge
        self.plan['development_only']=True
        for cell in self.plan['cells']:
            first=0 if cell['selector']=='top_individual' else 5
            if cell['selector']=='random' and cell['issue'] in ['a','b']:first=6
            cell['candidate_ids']=[f'{f}:role-{i:02d}' for f in ['qwen','mistral'] for i in range(first,first+5)]
        self.assertEqual(sum(map(len,expected_ids(self.plan,self.manifest).values())),918)
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);(root/'outputs').mkdir();(root/'plan.json').write_text(json.dumps(self.plan));(root/'persona-manifest.json').write_text(json.dumps(self.manifest));ph=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest()
            for shard in range(5):
                part,suffix=shard_plan(self.plan,shard)
                for (stage,family),ids in expected_ids(part,self.manifest).items():
                    db=sqlite3.connect(root/'outputs'/(stage+'-'+family+suffix+'.sqlite'));db.executescript('create table meta(key text primary key,value text);create table events(request_key text primary key,payload text);create table attempts(request_key text primary key,status text,started real,error_type text);');db.execute('insert into meta values(?,?)',('recipe',json.dumps({'shard':shard,'plan_sha256':ph})))
                    # Recover identities from a synthetic identity enumeration, independent of DB source keys.
                    candidates={}
                    q=part['allowed_issues'][0]
                    for rep in [1,2]:
                        for c in self.manifest['candidates']:
                            ident=identity('initial',q,rep,c['candidate_id']);candidates[confirm_merge.hashlib.sha256(json.dumps(ident,sort_keys=True).encode()).hexdigest()]=ident
                        for cell in part['cells']:
                            for c in cell['candidate_ids']:
                                for cond in ['private','ordinary']:
                                    ident=identity('update',q,rep,c,None if cond=='private' else cell['selector'],cond);candidates[confirm_merge.hashlib.sha256(json.dumps(ident,sort_keys=True).encode()).hexdigest()]=ident
                            for cond in ['private','ordinary','direct']:
                                ident=identity('final',q,rep,selector=cell['selector'],condition=cond);candidates[confirm_merge.hashlib.sha256(json.dumps(ident,sort_keys=True).encode()).hexdigest()]=ident
                    for key in ids:
                        payload={'identity':candidates[key],'references_used':False,'development_only':True,'input_tokens':1,'output_tokens':1,'seconds':.1,'empty':False,'at_cap':False};db.execute('insert into events values(?,?)',(key,json.dumps(payload)));db.execute('insert into attempts values(?,?,?,?)',(key,'completed',0.,None))
                    db.commit();db.close()
            with patch.object(confirm_merge,'ROOT',root),contextlib.redirect_stdout(io.StringIO()):confirm_merge.main()
            db=sqlite3.connect(root/'outputs/final-qwen.sqlite');self.assertEqual(db.execute('select count(*) from events').fetchone()[0],90);db.close();self.assertEqual(sum(v['events'] for v in json.loads((root/'merge-receipt.json').read_text())['stages'].values()),918)
    def test_conditions_have_same_seed_but_different_requests(self):
        # seed_for deliberately has no condition argument.
        a=seed_for('update','a',1,'qwen:role-00');b=seed_for('update','a',1,'qwen:role-00');self.assertEqual(a,b)
        self.assertNotEqual(event_id('update','a',1,'qwen:role-00',condition='private'),event_id('update','a',1,'qwen:role-00','top_individual','ordinary'))
        self.assertNotEqual(a,seed_for('update','a',2,'qwen:role-00'))
    def test_private_control_cannot_receive_peer_answers(self):
        initial={'a':'First view','b':'Distinct view'}
        self.assertEqual(treatment_inputs(initial,'a','private'),{'contributions':{'a':'First view'},'facilitator':None})
        self.assertEqual(treatment_inputs(initial,'a','ordinary'),{'contributions':initial,'facilitator':None})
    def test_release_fails_closed(self):
        with self.assertRaises(ValueError):check_release({},'analysis','roster','measurement')
        release={k:True for k in ['measurement_ready','direct_baseline_reviewed','analysis_frozen','funding_ready']}
        release.update(analysis_contract_sha256='analysis',roster_sha256='roster',measurement_rule_sha256='measurement',reserved_question_count=55)
        self.assertTrue(check_release(release,'analysis','roster','measurement'))
        with self.assertRaises(ValueError):check_release(release,'changed','roster','measurement')
    def test_seed_repeats_do_not_multiply_independent_questions(self):
        # Perfect between-question dependence means repeating seeds cannot reduce uncertainty.
        self.assertAlmostEqual(planning_precision(5,55,1,1),planning_precision(5,55,5,1))
        self.assertGreater(planning_precision(5,55,3,.5),planning_precision(5,165,1,.5))
    def test_generation_identity_does_not_include_interview_or_reference_text(self):
        p=prompt_identity({'initial_display_name':'Alex','role':'teacher','standpoint_brief':'Consider access.'},{'generation_notice':'Hypothetical analytical role.'})
        self.assertNotIn('reference',p);self.assertNotIn('interview',p);self.assertIn('teacher',p)
    def test_confirmation_activation_header_and_frozen_source_path(self):
        h=confirmation_header();self.assertIs(h['development_only'],False)
        self.assertEqual(h['repetitions'],[0,1,2]);self.assertEqual(h['conditions'],['private','ordinary','direct'])
        self.assertEqual(h['output_caps'],{'initial':256,'update':256,'final':768})
        self.assertEqual(generation_source_dir(pathlib.Path('/frozen/base')),pathlib.Path('/frozen/base/interaction-development-v1'))
    def test_joint_claim_requires_direct_baseline(self):
        records=[{'question_id':q,'seed':s,'contrast':c,'lower':v,'upper':v,'reference_count':50} for q in ['a','b','c'] for s in [0,1,2] for c,v in [('ordinary_private',.05),('ordinary_direct',-.01)]]
        result=analyze(records,['a','b','c'],[0,1,2],['ordinary_private','ordinary_direct'],bootstrap=100)
        self.assertFalse(result['joint_primary_positive']);self.assertTrue(result['contrasts'][0]['positive_beyond_zero'])
    def test_seed_duplicates_do_not_create_bootstrap_precision(self):
        def rows(seeds):return [{'question_id':q,'seed':s,'contrast':'x','lower':v,'upper':v,'reference_count':50} for q,v in [('a',-.01),('b',.05),('c',.03)] for s in seeds]
        a=analyze(rows([0]),['a','b','c'],[0],['x'],bootstrap=200);b=analyze(rows([0,1,2]),['a','b','c'],[0,1,2],['x'],bootstrap=200)
        self.assertEqual(a['contrasts'][0]['interval_lower'],b['contrasts'][0]['interval_lower']);self.assertEqual(a['contrasts'][0]['interval_upper'],b['contrasts'][0]['interval_upper'])
    def test_missing_seed_fails_instead_of_dropping_a_question(self):
        with self.assertRaises(AssertionError):question_estimates([{'question_id':'a','seed':0,'contrast':'x','lower':0,'upper':0,'reference_count':50}],['a'],[0,1],['x'])
    def test_pending_budget_reservations_do_not_create_artificial_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage=DeepStage.__new__(DeepStage);stage.root=pathlib.Path(tmp);(stage.root/'raw.remote').mkdir();stage.cap=.003;stage.spent=0.;stage.token='synthetic-test-token'
            stage.db=sqlite3.connect(stage.root/'requests.sqlite');stage.db.execute('create table requests(id text primary key,state text,amount real,payload text)')
            response={'usage':{'prompt_tokens':10,'completion_tokens':1},'choices':[{'message':{'content':'{}'},'finish_reason':'stop'}],'model':'synthetic-test'}
            with patch('urllib.request.urlopen',side_effect=lambda *a,**k:io.StringIO(json.dumps(response))):
                results=stage.batch([{'id':str(i),'prompt':'Synthetic test','max_tokens':1} for i in range(5)])
            self.assertEqual(len(results),5);self.assertTrue(all(v['state']=='completed' for v in results.values()));self.assertLess(stage.spent,.003);stage.db.close()
    def test_cost_allocation_does_not_read_labels(self):
        class Stage:
            cap=.03;spent=0.
            def batch(self,requests):
                self.spent+=.001*len(requests);return {r['id']:{'cost':.001} for r in requests}
        tasks={str(i):{'id':str(i)} for i in range(9)};conditions=['private','ordinary','direct'];links=[{'task_id':str(i),'condition':conditions[i%3]} for i in range(9)]
        raw,selected,a=allocate_cost_only(Stage(),tasks,links,['0','1','2'],conditions,['private','ordinary'])
        self.assertEqual(selected,conditions);self.assertEqual(len(raw),9);self.assertTrue(a['cost_only'])


if __name__=='__main__':unittest.main()

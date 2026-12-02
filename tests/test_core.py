import copy,json,os,threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from sqlalchemy import select,insert
from sqlalchemy.exc import IntegrityError
from mindmap.db import engine_for,observations,attempts
from mindmap.service import Service,Conflict,NotFound
from mindmap.contracts import Assessment,Rules,ReviewRequest
from mindmap.api import create_app
from mindmap.context import build_context,plan,units
from mindmap.ai import LiveProvider,OfflineProvider
from sample_data.generate import rules,sample
ROOT=Path(__file__).parents[1]/'sample_data'

def load(i): return Assessment.model_validate_json((ROOT/f'A{i}.json').read_text())
def pattern(p,label='ERR_ARITHMETIC'): return next((x for x in p['patterns'] if x['label']==label),None)
def seed(s,n=3,student='s'):
    return [s.ingest(student,load(i)) for i in range(1,n+1)]
def correction(): return ReviewRequest.model_validate({'decision':'approve','justification':'Reviewer confirmed calculation was correct; answer differs.','correction':{'label':'ERR_SUBMISSION','polarity':'support','claim':'Submission differs from written result','evidence':'Final line vs answer','alternative':None}})
@pytest.fixture
def svc(tmp_path):
    s=Service(engine_for('sqlite:///'+str(tmp_path/'test.db')),tmp_path/'images');s.init();return s

def test_cold_start(svc):
    p=svc.profile('s'); assert p['version']==0 and p['patterns']==[]
    assert not svc.strategy('s',Rules.model_validate(rules()),500)['strategy']['personalized']
def test_ingestion_and_fixture(svc):
    r=svc.ingest('s',load(1)); assert r['status']=='processed' and r['feedback'][0]['marks']==-1
    assert r['analysis_coverage'][0]['status']=='fixture' and pattern(r['profile'])['state']=='observed'
def test_duplicate(svc):
    a=svc.ingest('s',load(1)); b=svc.ingest('s',load(1)); assert b['status']=='duplicate' and b['profile']['version']==a['profile']['version']
def test_missing_image(svc):
    data=load(1).model_dump();data['attempts'][0]['image_b64']=None
    r=svc.ingest('s',Assessment.model_validate(data)); assert pattern(r['profile']) is None and r['feedback'][0]['limitation']
def test_invalid_input(svc):
    data=load(1).model_dump();data['attempts'][0]['residence_seconds']=-2
    with pytest.raises(ValidationError): Assessment.model_validate(data)
    assert svc.profile('s')['version']==0
def test_corrupted_image(svc):
    data=load(1).model_dump();data['attempts'][0]['image_b64']='%%%'
    with pytest.raises(ValueError): svc.ingest('s',Assessment.model_validate(data))
    assert svc.profile('s')['version']==0
def test_timing_conflict(svc):
    data=load(1).model_dump();data['attempts'][0]['residence_seconds']=100
    p=svc.ingest('s',Assessment.model_validate(data))['profile'];assert p['totals']['timing_conflicts']==1 and pattern(p,'TIME_EXTENDED_UNSUCCESSFUL') is None
def test_lifecycle(svc):
    states=[pattern(x['profile'])['state'] for x in seed(svc,9)]
    assert states==['observed','observed','established','established','improving','resolved','reassessment_required','reassessment_required','established']
def test_family_independence(svc):
    for i in range(1,4):
        d=load(i).model_dump();d['attempts'][0]['family']='same';p=svc.ingest('s',Assessment.model_validate(d))['profile']
    assert pattern(p)['support']==1 and not pattern(p)['eligible']
def test_late_assessment(svc):
    for i in [3,1,2,6,5,4]: p=svc.ingest('s',load(i))['profile']
    assert pattern(p)['state']=='resolved'
def test_dispute_and_approved_correction(svc):
    rs=seed(svc,9);oid=next(o['id'] for o in rs[7]['feedback'][0]['observations'] if o['label']=='ERR_ARITHMETIC'); d=svc.dispute('s',oid,'incorrect diagnosis')
    assert not pattern(d['profile'])['eligible']
    r=svc.review('s',d['id'],correction(),'reviewer');assert pattern(r['profile'])['support']==2 and not pattern(r['profile'])['eligible']
    assert pattern(r['profile'],'ERR_SUBMISSION')['support']==1
    with pytest.raises(Conflict): svc.review('s',d['id'],correction(),'reviewer')
def test_dispute_independent_evidence_survives(svc):
    seed(svc,3);d=load(7).model_dump();d['occurred_at']=load(3).occurred_at.replace(day=5); r=svc.ingest('s',Assessment.model_validate(d))
    oid=next(o['id'] for o in r['feedback'][0]['observations'] if o['label']=='ERR_ARITHMETIC'); pending=svc.dispute('s',oid,'challenge')
    assert pattern(pending['profile'])['eligible'] and pattern(pending['profile'])['support']==3
def test_dispute_rejection(svc):
    rs=seed(svc);oid=rs[2]['feedback'][0]['observations'][0]['id']; d=svc.dispute('s',oid,'challenge')
    assert not pattern(d['profile'])['eligible'];r=svc.review('s',d['id'],ReviewRequest(decision='reject',justification='original evidence is valid'),'r');assert pattern(r['profile'])['eligible']
def test_revision(svc):
    seed(svc);d=load(3).model_dump();d['attempts'][0]['image_b64']=None
    with pytest.raises(Conflict): svc.ingest('s',Assessment.model_validate(d))
    r=svc.ingest('s',Assessment.model_validate(d),replace=True);assert r['revision']==2 and r['profile']['totals']['assessments']==3 and pattern(r['profile'])['support']==2
def test_expiry(svc):
    seed(svc);r=svc.expire_images('s','2027-01-01T00:00:00+00:00');assert r['expired_images']==3 and pattern(r['profile']) is None
    timing=pattern(r['profile'],'TIME_EXTENDED_UNSUCCESSFUL')
    # A2 now includes four successful timed follow-ups. Image expiry preserves
    # both deterministic support and counterevidence, without forcing eligibility.
    assert timing['support']==3 and timing['counter']==4
def test_context_relevance_and_budget(svc):
    seed(svc);p=svc.profile('s');r=rules(); x=build_context(p,r,1200)
    assert x['status']=='ok' and x['history_bytes']<=1200 and any(f.get('label')=='ERR_ARITHMETIC' for f in x['history'])
    unrelated=build_context(p,rules(('Language',)),1200);assert unrelated['history']==[]
    assert build_context(p,r,20)['status']=='fallback'
def test_strategy_rules(svc):
    r=rules(('Mathematics','Reasoning'),duration=100,navigation='section_locked');r['sections'][0]['limit_seconds']=40;r['sections'][1]['limit_seconds']=50
    out=svc.strategy('s',Rules.model_validate(r),500)['strategy'];assert out['sequence']==['A','B'] and out['allocation_seconds']=={'A':40,'B':50} and out['review_seconds']==0 and out['unallocated_seconds']==10
    r=rules(('Mathematics','Reasoning'),duration=100);out=svc.strategy('s',Rules.model_validate(r),500)['strategy'];assert sum(out['allocation_seconds'].values())+out['review_seconds']+out['unallocated_seconds']==100

def test_cache_invalidation(svc):
    seed(svc);r=Rules.model_validate(rules());a=svc.strategy('s',r,1200);b=svc.strategy('s',r,1200);assert b['cached'] and a['profile_version']==b['profile_version']
    svc.ingest('s',load(4));c=svc.strategy('s',r,1200);assert c['profile_version']>b['profile_version'] and not c.get('cached')
def test_restart(svc):
    seed(svc);fresh=Service(svc.engine,svc.assets);assert pattern(fresh.profile('s'))['eligible']
def test_api_roles_and_isolation(svc):
    creds={'a':{'student':'s','role':'student','actor':'s'},'b':{'student':'t','role':'student','actor':'t'},'r':{'student':'s','role':'reviewer','actor':'r'}}
    with TestClient(create_app(svc,creds)) as c:
        def h(t): return {'Authorization':'Bearer '+t}
        assert c.get('/').status_code==200 and c.get('/api/profile').status_code==401
        d=c.post('/api/assessments',headers=h('a'),json=load(1).model_dump(mode='json'));assert d.status_code==200
        oid=d.json()['feedback'][0]['observations'][0]['id']; assert c.get('/api/profile',headers=h('b')).json()['totals']['assessments']==0
        assert c.post('/api/disputes',headers=h('b'),json={'observation_id':oid,'reason':'cross student'}).status_code==404
        dis=c.post('/api/disputes',headers=h('a'),json={'observation_id':oid,'reason':'review'}).json()['id']
        path='/api/disputes/'+dis+'/decision';assert c.post(path,headers=h('a'),json=correction().model_dump()).status_code==403
        assert c.post(path,headers=h('r'),json=correction().model_dump()).status_code==200
        attempt=c.get('/api/history',headers=h('r')).json()[0]['attempts'][0]['id'];assert c.get('/api/attempts/'+attempt+'/image',headers=h('r')).status_code==200 and c.get('/api/attempts/'+attempt+'/image',headers=h('b')).status_code==404

def test_concurrent_duplicate(svc):
    with ThreadPoolExecutor(2) as pool: results=list(pool.map(lambda _:svc.ingest('s',load(1)),range(2)))
    assert sorted(r['status'] for r in results)==['duplicate','processed'] and svc.profile('s')['totals']['assessments']==1

def test_live_adapter_request_and_candidate_review(svc,monkeypatch):
    import mindmap.ai as ai
    monkeypatch.setenv('OPENAI_API_KEY','fake-key');monkeypatch.setenv('OPENAI_MODEL','test-vision-model')
    captured={}; claims=[{'label':'ERR_ARITHMETIC','polarity':'support','claim':'Incorrect division','evidence':'6 / 2 = 4','alternative':None}]
    class Reply:
        def raise_for_status(self): pass
        def json(self): return {'status':'completed','id':'mock-response','usage':{'input_tokens':3,'output_tokens':2},'output':[{'content':[{'type':'output_text','text':json.dumps({'claims':claims})}]}]}
    def post(url,**kwargs): captured.update(kwargs['json']);return Reply()
    monkeypatch.setattr(ai.httpx,'post',post);svc.provider=LiveProvider();r=svc.ingest('s',load(1));o=r['feedback'][0]['observations'][0]
    assert o['verification']=='pending' and pattern(r['profile']) is None and captured['store'] is False and captured['input'][0]['content'][1]['type']=='input_image'
    req=ReviewRequest(decision='approve',justification='Checked evidence',correction=claims[0]);p=svc.verify_candidate('s',o['id'],req,'reviewer')['profile'];assert pattern(p)['support']==1 and not pattern(p)['eligible']

def test_mode_separation(svc):
    svc.profile('s')
    class LiveStub:
        mode='live'
    svc.provider=LiveStub()
    with pytest.raises(Conflict): svc.profile('s')

def test_provider_failure_partial(svc):
    class Broken:
        mode='offline'
        def analyze(self,*args): raise TimeoutError('simulated timeout')
    svc.provider=Broken();r=svc.ingest('s',load(1));assert r['analysis_coverage'][0]['status']=='analysis_failed' and r['feedback'][0]['marks']==-1 and pattern(r['profile']) is None

def test_unknown_answer_ungraded(svc):
    data=load(1).model_dump();data['attempts'][0]['correct_answer']=None;data['attempts'][0]['image_b64']=None
    r=svc.ingest('s',Assessment.model_validate(data));assert r['feedback'][0]['correctness']=='ungraded' and r['feedback'][0]['marks'] is None

def test_large_mixed_history_context(svc):
    from benchmarks.run import distractor
    from mindmap.memory import project
    from mindmap.context import make_prompt,offline_prompt_response
    seed(svc);h=svc.raw('s')+[distractor(i) for i in range(497)];p=project(h);r=rules(('Mathematics','Reasoning'));cx=build_context(p,r,1200)
    assert cx['history_bytes']<=1200 and offline_prompt_response(make_prompt(r,h,'raw'))==offline_prompt_response(make_prompt(r,cx['history']))

def test_expiry_cannot_reinstate(svc):
    a=svc.ingest('s',load(1));d=svc.dispute('s',a['feedback'][0]['observations'][0]['id'],'review')
    svc.expire_images('s','2027-01-01T00:00:00+00:00')
    with pytest.raises(Conflict): svc.review('s',d['id'],ReviewRequest(decision='reject',justification='cannot verify expired'),'r')

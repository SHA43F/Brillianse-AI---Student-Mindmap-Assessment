"""End-to-end feature additions, including scoped invites and local token comparison."""
import os, json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from mindmap.api import create_app,load_credentials
from mindmap.service import Service
from mindmap.db import engine_for
ROOT=Path(__file__).parents[1]
CREDS={'s':{'student':'a','role':'student','actor':'a'},'r':{'student':'a','role':'reviewer','actor':'reviewer'},'other':{'student':'b','role':'student','actor':'b'}}
def h(code):return {'Authorization':'Bearer '+code}
@pytest.fixture
def client(tmp_path):
    s=Service(engine_for('sqlite:///'+str(tmp_path/'feature.db')),tmp_path/'images');s.init()
    with TestClient(create_app(s,CREDS)) as c:yield c,s

def test_feature_session_static_and_health(client):
    c,_=client
    assert c.get('/health').json()['status']=='ok'
    assert c.get('/api/session').status_code==401
    assert c.get('/api/session',headers=h('r')).json()['role']=='reviewer'
    r=c.get('/');assert 'Student Mindmap' in r.text and '/static/app.js' in r.text
    assert 'Content-Security-Policy' in r.headers and c.get('/static/app.js').status_code==200

def test_sample_timeline_compare_and_correction(client):
    c,_=client
    assert c.post('/api/samples/1',headers=h('r')).status_code==403
    assert c.post('/api/samples/10',headers=h('s')).status_code==404
    for i in range(1,10):assert c.post('/api/samples/'+str(i),headers=h('s')).json()['status']=='processed'
    assert c.post('/api/samples/9',headers=h('s')).json()['status']=='duplicate'
    rev=c.get('/api/revisions',headers=h('s')).json();assert len(rev)==10
    states=[next((p['state'] for p in v['patterns'] if p['label']=='ERR_ARITHMETIC'),None) for v in rev]
    assert states==[None,'observed','observed','established','established','improving','resolved','reassessment_required','reassessment_required','established']
    request=json.loads((ROOT/'sample_data'/'strategy.json').read_text())
    comparison=c.post('/api/strategy/compare',headers=h('s'),json=request).json()
    assert comparison['baseline_bytes']>comparison['optimized_bytes'] and comparison['baseline_tokens']>comparison['optimized_tokens'] and comparison['offline_outputs_match']
    a8=next(x for x in c.get('/api/history',headers=h('s')).json() if x['external_id']=='A8')
    obs=next(o for o in a8['attempts'][0]['observations'] if o['label']=='ERR_ARITHMETIC')
    sample=json.loads((ROOT/'sample_data'/'A8.json').read_text())
    d=c.post('/api/disputes',headers=h('s'),json={'observation_id':obs['id'],'reason':'Calculation correct; submitted answer differs.','corrective_note':'Compare the final line and answer.','image_b64':sample['attempts'][0]['image_b64']}).json()
    assert d['status']=='pending';assert not next(p for p in d['profile']['patterns'] if p['label']=='ERR_ARITHMETIC')['eligible']
    listed=c.get('/api/disputes',headers=h('r')).json()[0];assert listed['has_evidence'] and listed['corrective_note'] and 'evidence_key' not in listed
    path='/api/disputes/'+d['id']+'/image';assert c.get(path,headers=h('r')).status_code==200 and c.get(path,headers=h('other')).status_code==404
    body={'decision':'approve','justification':'Reviewed original calculation and submitted result.','correction':{'label':'ERR_SUBMISSION','polarity':'support','claim':'Submitted answer differs from correct written result.','evidence':'Original rough work final line versus submitted answer.','alternative':None}}
    r=c.post('/api/disputes/'+d['id']+'/decision',headers=h('r'),json=body).json();assert r['status']=='approved'
    assert next(p for p in r['profile']['patterns'] if p['label']=='ERR_ARITHMETIC')['support']==2

def test_reset_is_scoped(client):
    c,s=client
    c.post('/api/samples/1',headers=h('s'));c.post('/api/samples/1',headers=h('other'))
    assert len(list(s.assets.glob('*.png')))==2
    assert c.delete('/api/workspace',headers=h('r')).status_code==403
    assert c.delete('/api/workspace',headers=h('s')).json()['status']=='cleared'
    assert c.get('/api/profile',headers=h('s')).json()['version']==0
    assert c.get('/api/profile',headers=h('other')).json()['totals']['assessments']==1
    assert len(list(s.assets.glob('*.png')))==1

def test_validation_redacts_input_and_body_limit(client):
    c,_=client
    r=c.post('/api/assessments',headers=h('s'),json={'private':'DO_NOT_ECHO'});assert r.status_code==422 and 'DO_NOT_ECHO' not in r.text
    r=c.post('/api/assessments',headers=h('s'),content=b'x'*(8*1024*1024+1));assert r.status_code==413

def test_hosted_credentials(monkeypatch):
    monkeypatch.setenv('HOSTED_DEMO','1');monkeypatch.setenv('DEMO_MODE','1')
    with pytest.raises(RuntimeError):load_credentials()
    monkeypatch.setenv('DEMO_MODE','0');monkeypatch.delenv('MINDMAP_ACCESS_JSON',raising=False);monkeypatch.setenv('STUDENT_ACCESS_CODE','a'*32);monkeypatch.setenv('REVIEWER_ACCESS_CODE','b'*32)
    cs=load_credentials();assert cs['a'*32]['role']=='student' and cs['b'*32]['role']=='reviewer'
    monkeypatch.setenv('REVIEWER_ACCESS_CODE','a'*32)
    with pytest.raises(RuntimeError):load_credentials()

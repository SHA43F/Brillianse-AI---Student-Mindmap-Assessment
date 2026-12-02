"""Public synthetic access stays isolated from invites and reviewer authority."""
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from mindmap.api import PUBLIC_STUDENT, create_app, load_credentials
from mindmap.db import engine_for
from mindmap.service import Service

ROOT=Path(__file__).parents[1]

@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv('PUBLIC_STUDENT_DEMO','1')
    service=Service(engine_for('sqlite:///'+str(tmp_path/'public.db')),tmp_path/'assets')
    service.init()
    credentials={'private':{'student':'private-student','role':'student','actor':'private'},
                 'review':{'student':PUBLIC_STUDENT,'role':'reviewer','actor':'reviewer'}}
    with TestClient(create_app(service,credentials)) as client:
        yield client

def test_root_and_dashboard_apis(demo):
    root=demo.get('/')
    assert root.status_code==200
    assert 'data-public-demo="true"' in root.text
    assert 'id="login" hidden' in root.text
    assert demo.get('/static/app.js').status_code==200
    assert demo.get('/health').json()['public_student_demo'] is True
    session=demo.get('/api/session').json()
    assert session['role']=='student' and session['student_id']==PUBLIC_STUDENT
    for path in ('profile','history','disputes','revisions'):
        assert demo.get('/api/'+path).status_code==200
    assert demo.post('/api/samples/1').json()['status']=='processed'
    assert demo.get('/api/profile').json()['totals']['assessments']==1
    assert demo.get('/api/history',headers={'Authorization':'Bearer private'}).json()==[]
    strategy=json.loads((ROOT/'sample_data/strategy.json').read_text())
    assert demo.post('/api/strategy',json=strategy).status_code==200
    assert demo.post('/api/strategy/compare',json=strategy).status_code==200
    assert demo.delete('/api/workspace').status_code==200

def test_reviewer_still_requires_credentials(demo):
    body={'decision':'reject','justification':'Checked original evidence.'}
    for path in ('disputes/missing/decision','observations/missing/verify'):
        assert demo.post('/api/'+path,json=body).status_code==403
        # Valid reviewer passes the role check and reaches the missing-record check.
        assert demo.post('/api/'+path,json=body,headers={'Authorization':'Bearer review'}).status_code==404
    assert demo.get('/api/session',headers={'Authorization':'Bearer wrong'}).status_code==401
    assert demo.get('/api/session',headers={'Authorization':'Basic wrong'}).status_code==401
    assert demo.get('/api/session',headers={'Authorization':'Bearer review'}).json()['role']=='reviewer'

def test_public_demo_rejects_live_provider(tmp_path, monkeypatch):
    monkeypatch.setenv('PUBLIC_STUDENT_DEMO','1')
    service=Service(engine_for('sqlite:///'+str(tmp_path/'live.db')),tmp_path/'assets')
    service.provider.mode='live'
    with pytest.raises(RuntimeError,match='requires AI_MODE=offline'):
        create_app(service,{})

def test_local_demo_opens_automatically_but_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv('DEMO_MODE','1')
    monkeypatch.delenv('PUBLIC_STUDENT_DEMO',raising=False)
    monkeypatch.delenv('HOSTED_DEMO',raising=False)
    monkeypatch.delenv('RENDER',raising=False)
    service=Service(engine_for('sqlite:///'+str(tmp_path/'local.db')),tmp_path/'assets')
    with TestClient(create_app(service,load_credentials())) as client:
        assert client.get('/api/session').json()['role']=='student'
        reviewer=client.get('/api/session',headers={'Authorization':'Bearer demo-reviewer'}).json()
        assert reviewer['role']=='reviewer' and reviewer['student_id']==PUBLIC_STUDENT
    monkeypatch.setenv('PUBLIC_STUDENT_DEMO','0')
    with TestClient(create_app(service,load_credentials())) as client:
        assert client.get('/api/session').status_code==401
        assert 'data-public-demo="true"' not in client.get('/').text

def test_public_demo_does_not_require_any_published_secret(tmp_path, monkeypatch):
    monkeypatch.setenv('PUBLIC_STUDENT_DEMO','1')
    service=Service(engine_for('sqlite:///'+str(tmp_path/'no-invites.db')),tmp_path/'assets')
    with TestClient(create_app(service,{})) as client:
        assert client.get('/api/session').json()['role']=='student'

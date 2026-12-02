import copy, json
from pathlib import Path
from fastapi.testclient import TestClient
from mindmap.api import create_app
from mindmap.contracts import Assessment
from mindmap.db import engine_for
from mindmap.progress import summarize_progress
from mindmap.service import Service

ROOT=Path(__file__).parents[1]

def test_second_sample_has_early_measured_improvement(tmp_path,monkeypatch):
    monkeypatch.setenv('PUBLIC_STUDENT_DEMO','1')
    svc=Service(engine_for('sqlite:///'+str(tmp_path/'progress.db')),tmp_path/'assets')
    with TestClient(create_app(svc,{})) as client:
        assert client.get('/api/progress').json()['status']=='insufficient'
        assert client.post('/api/samples/1').status_code==200
        assert client.get('/api/progress').json()['status']=='insufficient'
        assert client.post('/api/samples/2').status_code==200
        progress=client.get('/api/progress').json()
        assert progress['status']=='improving' and progress['evidence_level']=='early'
        assert progress['baseline']['accuracy']==0
        assert progress['latest']['accuracy']==.8 and progress['latest']['graded']==5
        assert progress['latest']['mean_residence_seconds']==168
        assert progress['residence_delta_seconds']==-192
        assert progress['interpretation']=='descriptive_only'
        arithmetic=next(p for p in client.get('/api/profile').json()['patterns'] if p['label']=='ERR_ARITHMETIC')
        assert arithmetic['state']=='observed' and not arithmetic['eligible']
        assert client.get('/api/progress',headers={'Authorization':'Bearer invalid'}).status_code==401
    svc.engine.dispose()

def test_progress_scope_conditions_and_decline(tmp_path):
    svc=Service(engine_for('sqlite:///'+str(tmp_path/'scope.db')),tmp_path/'assets');svc.init()
    for i in (1,2):
        svc.ingest('a',Assessment.model_validate_json((ROOT/f'sample_data/A{i}.json').read_text(encoding='utf-8')))
    records=svc.raw('a')
    assert summarize_progress(records)['status']=='improving'
    assert summarize_progress(svc.raw('other'))['status']=='insufficient'
    for mutate in ('subject','cohort','duration','concept'):
        changed=copy.deepcopy(records)
        if mutate=='duration':changed[-1]['rules']['duration_seconds']=7200
        else:
            for a in changed[-1]['attempts']:a[mutate]='different'
        assert summarize_progress(changed)['status']=='insufficient'
    changed=copy.deepcopy(records)
    changed[0]['occurred_at'],changed[1]['occurred_at']=changed[1]['occurred_at'],changed[0]['occurred_at']
    assert summarize_progress(changed)['status']=='declining'
    assert summarize_progress(list(reversed(records)))['status']=='improving'
    for a in records[-1]['attempts']:a['payload']['timing_quality']='conflicting'
    assert summarize_progress(records)['residence_delta_seconds'] is None
    svc.engine.dispose()

def test_upgrade_existing_a2_preserves_other_assessments(tmp_path,monkeypatch):
    monkeypatch.setenv('PUBLIC_STUDENT_DEMO','1')
    svc=Service(engine_for('sqlite:///'+str(tmp_path/'upgrade.db')),tmp_path/'assets')
    with TestClient(create_app(svc,{})) as client:
        client.post('/api/samples/1')
        legacy=json.loads((ROOT/'sample_data/A2.json').read_text(encoding='utf-8'))
        legacy['attempts']=legacy['attempts'][:1]
        assert client.post('/api/assessments',json=legacy).status_code==200
        assert client.get('/api/progress').json()['status']=='steady'
        assert client.post('/api/samples/2').status_code==409
        result=client.post('/api/samples/2?replace=true')
        assert result.status_code==200 and result.json()['revision']==2
        assert client.get('/api/profile').json()['totals']['assessments']==2
        assert client.get('/api/progress').json()['status']=='improving'
        assert client.post('/api/samples/2?replace=true').json()['status']=='duplicate'
        client.post('/api/samples/3')
        assert client.get('/api/progress?through=A2').json()['latest']['accuracy']==.8
        assert client.get('/api/progress?through=not-in-this-workspace').status_code==404
        assert client.post('/api/samples/2?replace=true',headers={'Authorization':'Bearer invalid'}).status_code==401
    svc.engine.dispose()

"""Bundled samples survive platform PNG encoding; changed evidence stays unknown."""
import json
from pathlib import Path
from mindmap.ai import OfflineProvider
from mindmap.db import engine_for
from mindmap.service import Service

def test_bundled_sample_binding_after_image_sanitization(tmp_path):
    attempt=json.loads((Path(__file__).parents[1]/'sample_data/A1.json').read_text())['attempts'][0]
    svc=Service(engine_for('sqlite:///'+str(tmp_path/'fixture.db')),tmp_path/'assets')
    image=svc._image(attempt['image_b64'])
    provider=OfflineProvider()
    assert provider.analyze(attempt,image)[1]['status']=='fixture'
    assert provider.analyze({**attempt,'question':'Different evidence'},image)[0]==[]
    assert provider.analyze({**attempt,'answer':'Different answer'},image)[0]==[]
    assert provider.analyze(attempt,image+b'changed')[0]==[]
    assert OfflineProvider(fixtures={}).analyze(attempt,image)[0]==[]

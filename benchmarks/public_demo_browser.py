"""Real HTTP/browser smoke for direct Overview and authenticated reviewer switching.

Uses disposable SQLite/assets, an unused loopback port, and installed Edge.
Run: python -m benchmarks.public_demo_browser
"""
import json, os, secrets, socket, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).parents[1]

def run():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp:
        reviewer=secrets.token_urlsafe(32)
        env=os.environ.copy()
        env.update(DEMO_MODE='0',HOSTED_DEMO='1',PUBLIC_STUDENT_DEMO='1',AI_MODE='offline',
                   DATABASE_URL='sqlite:///'+str(Path(tmp)/'test.db'),ASSET_DIR=str(Path(tmp)/'assets'),
                   STUDENT_ACCESS_CODE='',REVIEWER_ACCESS_CODE='',
                   MINDMAP_ACCESS_JSON=json.dumps({reviewer:{'student':'public-synthetic-demo','role':'reviewer','actor':'smoke-reviewer'}}))
        base=f'http://127.0.0.1:{port}'
        with open(Path(tmp)/'server.log','w+') as log:
            server=subprocess.Popen([sys.executable,'-m','mindmap.launch','--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=env,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                for _ in range(100):
                    try:
                        with urlopen(base+'/health',timeout=1) as r:
                            assert json.load(r)['public_student_demo']; break
                    except OSError:
                        if server.poll() is not None:
                            log.seek(0);raise AssertionError(log.read())
                        time.sleep(.1)
                else: raise AssertionError('Server did not become ready')
                with sync_playwright() as p:
                    browser=p.chromium.launch(channel='msedge',headless=True)
                    page=browser.new_page()
                    errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
                    assert page.goto(base+'/').status==200
                    expect(page.locator('#workspace')).to_be_visible()
                    expect(page.locator('#login')).not_to_be_visible()
                    expect(page.locator('#pageTitle')).to_have_text('Your current learning signal')
                    expect(page.locator('#roleBadge')).to_have_text('Public synthetic student')
                    for name in ('session','profile','history','disputes','revisions','progress'):
                        assert page.request.get(base+'/api/'+name).status==200
                    page.locator('#nextSample').click()
                    expect(page.locator('#versionBadge')).to_have_text('Profile v1')
                    page.locator('#logout').click()
                    expect(page.locator('#login')).to_be_visible()
                    page.locator('#access').fill('invalid-code')
                    page.locator('#loginForm button').click()
                    expect(page.locator('#loginError')).to_contain_text('valid access code')
                    page.locator('#access').fill(reviewer)
                    page.locator('#loginForm button').click()
                    expect(page.locator('#roleBadge')).to_have_text('Reviewer access')
                    expect(page.locator('[data-page="assess"]')).not_to_be_visible()
                    expect(page.locator('#versionBadge')).to_have_text('Profile v1')
                    page.locator('#logout').click()
                    page.locator('#publicStudent').click()
                    expect(page.locator('#roleBadge')).to_have_text('Public synthetic student')
                    page.reload()
                    expect(page.locator('#workspace')).to_be_visible()
                    expect(page.locator('#pageTitle')).to_have_text('Your current learning signal')
                    assert not errors,errors
                    browser.close()
            finally:
                server.terminate();server.wait(timeout=15)
    print('PASS: actual launcher/migrations, HTTP root, automatic Overview, dashboard APIs, sample ingestion, invalid login, authenticated reviewer switching, return to student and reload; no browser errors. Disposable test data only.')

if __name__=='__main__':run()

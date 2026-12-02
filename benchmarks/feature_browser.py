"""Offline Chromium UI smoke test against real FastAPI TestClient via an in-process transport.
No navigation to a localhost URL; useful in restricted environments. Not a deployed-network test.
Optional: pip install playwright; playwright install chromium (or use CHROMIUM_PATH).
"""
import base64, os, re, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
from mindmap.api import create_app
from mindmap.db import engine_for
from mindmap.service import Service
ROOT=Path(__file__).parents[1]
HTML=(ROOT/'mindmap/templates/dashboard.html').read_text(encoding='utf-8')
CSS=(ROOT/'mindmap/static/app.css').read_text(encoding='utf-8')
JS=(ROOT/'mindmap/static/app.js').read_text(encoding='utf-8')

def run():
    with tempfile.TemporaryDirectory() as tmp:
        svc=Service(engine_for('sqlite:///'+tmp+'/test.db'),Path(tmp)/'assets');svc.init()
        creds={'demo-student':{'student':'s','role':'student','actor':'s'},'demo-reviewer':{'student':'s','role':'reviewer','actor':'r'}}
        with TestClient(create_app(svc,creds)) as c, sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
            def page_for(code):
                page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                def bridge(path,opts):
                    r=c.request(opts.get('method','GET'),path,headers=opts.get('headers',{}),content=opts.get('body'))
                    return {'status':r.status_code,'type':r.headers.get('content-type','application/json'),'body':base64.b64encode(r.content).decode()}
                page.expose_function('testApi',bridge)
                page.set_content(re.sub(r'<link rel="stylesheet"[^>]+>|<script src="[^"]+" defer></script>','',HTML))
                page.add_style_tag(content=CSS)
                page.evaluate("""() => {window.fetch = async (path,opts={})=>{const r=await window.testApi(path,opts);return new Response(Uint8Array.from(atob(r.body),c=>c.charCodeAt(0)),{status:r.status,headers:{'Content-Type':r.type}})}}""")
                page.add_script_tag(content=JS);page.locator('#access').fill(code);page.locator('#loginForm button').click();expect(page.locator('#workspace')).to_be_visible();expect(page.locator('#versionBadge')).to_have_text(re.compile('Profile v[0-9]+'));return page,errors
            student,errors=page_for('demo-student');student.locator('#allSamples').click();expect(student.locator('#nextSample')).to_have_text('All samples loaded',timeout=15000);expect(student.locator('#versionBadge')).to_have_text('Profile v9');student.screenshot(path=str(ROOT/'evidence'/'dashboard_preview.png'),full_page=True)
            student.locator('[data-page="strategy"]').click();student.locator('#strategyForm button[type=submit]').click();expect(student.locator('#strategyResult')).to_contain_text('Personalized');student.locator('#compare').click();expect(student.locator('#compareResult')).to_contain_text('Offline output match: yes');student.screenshot(path=str(ROOT/'evidence'/'strategy_preview.png'),full_page=True)
            student.locator('[data-page="feedback"]').click()
            opts=student.locator('#assessmentSelect option').all();a8=next(o.get_attribute('value') for o in opts if o.inner_text().startswith('A8'))
            student.locator('#assessmentSelect').select_option(a8);student.get_by_role('button',name='View rough work',exact=True).click();expect(student.locator('#feedbackList img')).to_be_visible();student.locator('.obs').filter(has_text='Arithmetic errors').get_by_role('button',name='Dispute this observation').click();student.locator('#disputeReason').fill('The final arithmetic is correct; submitted answer differs.');student.locator('#correctiveNote').fill('Compare final line to answer.');student.locator('#correctiveImage').set_input_files(str(ROOT/'sample_data'/'images'/'A8.png'));student.locator('#disputeForm button').click();expect(student.locator('#message')).to_contain_text('Dispute submitted');expect(student.locator('#versionBadge')).to_have_text('Profile v10')
            reviewer,review_errors=page_for('demo-reviewer');expect(reviewer.locator('[data-page="assess"]')).not_to_be_visible();reviewer.locator('[data-page="review"]').click();reviewer.locator('#reviewList .select-case').first.click();reviewer.get_by_role('button',name='View original rough work').click();expect(reviewer.locator('#reviewDetail img')).to_be_visible();reviewer.get_by_role('button',name='View corrective image').click();expect(reviewer.locator('#reviewDetail img')).to_have_count(2);reviewer.locator('#correctionLabel').select_option('ERR_SUBMISSION');reviewer.locator('#claim').fill('Written result differs from submitted answer.');reviewer.locator('#evidence').fill('Compare final line of original solution with submitted answer.');reviewer.locator('#justification').fill('Confirmed written calculation and submission inconsistency.');reviewer.locator('#reviewConfirm').check();reviewer.locator('#reviewForm button').click();expect(reviewer.locator('#message')).to_contain_text('Reviewer decision recorded');expect(reviewer.locator('#versionBadge')).to_have_text('Profile v11');student.locator('#refresh').click();expect(student.locator('#versionBadge')).to_have_text('Profile v11');student.locator('[data-page="mindmap"]').click();expect(student.locator('#revisionList')).to_contain_text('reassessment required (2)');assert not errors and not review_errors,(errors,review_errors)
            student.screenshot(path=str(ROOT/'evidence'/'mindmap_preview.png'),full_page=True)
            browser.close()
        svc.engine.dispose()  # Release SQLite handles before Windows temporary-directory cleanup.
    print('PASS: Chromium DOM + real FastAPI bridge: student sign-in, 9 samples, strategy comparison, rough work, dispute with corrective image, reviewer correction, refresh and profile reassessment. No page errors. Direct HTTP browser navigation not tested.')
if __name__=='__main__':run()

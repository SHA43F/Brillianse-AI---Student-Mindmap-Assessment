"""Optional browser smoke on a freshly initialized demo server. Requires playwright + Chromium.
Not executed successfully in the submission environment: browser navigation was blocked by administrator policy.
"""
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import json,sys,os
root=Path(__file__).resolve().parents[1]; base=os.getenv('BASE_URL','http://127.0.0.1:8000')
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,**({'executable_path':os.environ['CHROMIUM_PATH']} if os.getenv('CHROMIUM_PATH') else {}));page=b.new_page(viewport={'width':1365,'height':1050}); errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base);page.locator('#token').fill('demo-student');page.locator('#refresh').click();expect(page.locator('#profileMeta')).to_contain_text('Profile v0')
 for i in range(1,10):
  page.locator('#file').set_input_files(str(root/'sample_data'/f'A{i}.json'))
  page.locator('#ingest').click();expect(page.locator('#profileMeta')).to_contain_text(f'Profile v{i} |',timeout=10000)
  if i==3:
   page.screenshot(path=str(root/'evidence'/'dashboard_established.png'));page.locator('#strategy').click();expect(page.locator('#strategySummary')).to_contain_text('historical context');print('A3: established profile, strategy rendered in browser')
  if i==6: print('A6: resolved profile rendered in browser')
 page.locator('#history').click();expect(page.locator('#output')).to_contain_text('A8');records=json.loads(page.locator('#output').inner_text());a8=next(x for x in records if x['external_id']=='A8')['attempts'][0];oid=next(x['id'] for x in a8['observations'] if x['label']=='ERR_ARITHMETIC');page.locator('#dispute').fill(oid);page.locator('#reason').fill('Written 7; submitted 8. Review arithmetic diagnosis.');page.locator('#submitDispute').click();expect(page.locator('#profileMeta')).to_contain_text('Profile v10 |');resp=json.loads(page.locator('#output').inner_text());did=resp['id'];page.locator('#token').fill('demo-reviewer');page.locator('#attempt').fill(a8['id']);page.locator('#image').click();expect(page.locator('#evidenceImage')).to_be_visible();page.locator('#dispute').fill(did);page.locator('#reason').fill(json.dumps({'decision':'approve','justification':'Image shows 42 / 6 = 7; submitted answer 8.','correction':{'label':'ERR_SUBMISSION','polarity':'support','claim':'Written answer differs from submission.','evidence':'42 / 6 = 7; submitted 8','alternative':None}}));page.locator('#review').click();expect(page.locator('#profileMeta')).to_contain_text('Profile v11 |');expect(page.locator('#profile')).to_contain_text('SUBMISSION');page.locator('#profileMeta').scroll_into_view_if_needed();page.screenshot(path=str(root/'evidence'/'dashboard_corrected.png'));assert not errors,errors;print('A8: student dispute, reviewer image access, approval, profile v11 and submission inconsistency rendered.');print('Browser smoke: PASS (Chromium; actual local UI, no live model).');b.close()

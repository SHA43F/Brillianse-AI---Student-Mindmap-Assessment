"""Invite-scoped synthetic demonstration API, with optional live multimodal candidates."""
import os,secrets,json,threading
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from .db import engine_for, attempts, disputes as dispute_table
from .service import Service,Conflict,NotFound
from .ai import OfflineProvider,LiveProvider
from .contracts import Assessment,DisputeRequest,ReviewRequest,StrategyRequest
from .progress import summarize_progress
from .context import build_context,make_prompt,offline_prompt_response,units
ROOT=Path(__file__).parent.parent
PUBLIC_STUDENT='public-synthetic-demo'

class LimitBody:
    """Buffer at most 8 MiB, including for chunked requests. Redact input on validation errors."""
    def __init__(self,app,limit=8*1024*1024): self.app,self.limit=app,limit
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or scope['method'] not in ('POST','PUT','PATCH','DELETE'):
            return await self.app(scope,receive,send)
        body=bytearray()
        while True:
            msg=await receive()
            if msg['type']=='http.disconnect': return
            body.extend(msg.get('body',b''))
            if len(body)>self.limit:
                return await JSONResponse({'detail':'Request exceeds 8 MiB. Split the assessment or use smaller images.'},413)(scope,receive,send)
            if not msg.get('more_body'): break
        sent=False
        async def replay():
            nonlocal sent
            if not sent:
                sent=True; return {'type':'http.request','body':bytes(body),'more_body':False}
            return await receive()
        await self.app(scope,replay,send)

def load_credentials():
    if os.getenv('DEMO_MODE')=='1':
        if os.getenv('RENDER')=='true' or os.getenv('HOSTED_DEMO')=='1': raise RuntimeError('Fixed local demo codes are forbidden for hosted deployments')
        return {'demo-student':{'student':PUBLIC_STUDENT,'role':'student','actor':'demo-student'},'demo-reviewer':{'student':PUBLIC_STUDENT,'role':'reviewer','actor':'demo-reviewer'},'demo-other':{'student':'student-002','role':'student','actor':'demo-other'}}
    credentials=json.loads(os.getenv('MINDMAP_ACCESS_JSON') or '{}')
    for env,role in [('STUDENT_ACCESS_CODE','student'),('REVIEWER_ACCESS_CODE','reviewer')]:
        code=os.getenv(env)
        if code:
            if code in credentials: raise RuntimeError('Each access code must be distinct')
            credentials[code]={'student':'student-001','role':role,'actor':role+'-invite'}
    if any(len(k)<24 or v.get('role') not in ('student','reviewer') or not v.get('student') or not v.get('actor') for k,v in credentials.items()): raise RuntimeError('Configure unique high-entropy access codes (24+ characters) and valid roles')
    return credentials

def create_app(service=None,credentials=None):
    local_demo=os.getenv('DEMO_MODE')=='1'
    if credentials is None: credentials=load_credentials()
    if service is None:
        mode=os.getenv('AI_MODE','offline'); provider=LiveProvider() if mode=='live' else OfflineProvider()
        if mode not in ('live','offline'): raise ValueError('invalid AI_MODE')
        service=Service(engine_for(),os.getenv('ASSET_DIR','assets'),provider)
    public_demo=os.getenv('PUBLIC_STUDENT_DEMO', '1' if local_demo else '0')=='1'
    if public_demo and service.provider.mode!='offline':
        raise RuntimeError('Public student demo requires AI_MODE=offline; disable PUBLIC_STUDENT_DEMO for live access')
    public_actor={'student':PUBLIC_STUDENT,'role':'student','actor':'public-synthetic-student'}
    # Serialize mutations per scoped workspace in the single-process MVP; no external calls inside DB lock.
    locks={s:threading.RLock() for s in ({v['student'] for v in credentials.values()} | ({PUBLIC_STUDENT} if public_demo else set()))}
    @asynccontextmanager
    async def lifespan(app):
        if not credentials and not public_demo: raise RuntimeError('Configure access codes or set DEMO_MODE=1 for local synthetic use')
        if service.engine.dialect.name=='sqlite': service.init()
        yield
    app=FastAPI(title='Student Mindmap',version='2.0',lifespan=lifespan,docs_url='/docs' if local_demo else None,redoc_url=None,openapi_url='/openapi.json' if local_demo else None)
    app.add_middleware(LimitBody)
    app.mount('/static',StaticFiles(directory=Path(__file__).parent/'static'),name='static')
    @app.middleware('http')
    async def security_headers(request,call_next):
        response=await call_next(request)
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response
    def actor(authorization:str|None=Header(None)):
        if authorization is None and public_demo: return public_actor
        if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Enter a valid access code.')
        token=authorization[7:]
        for k,v in credentials.items():
            if secrets.compare_digest(token,k): return v
        raise HTTPException(401,'Enter a valid access code.')
    def require(a,role):
        if a['role']!=role: raise HTTPException(403,'Role not authorized')
    @app.exception_handler(Conflict)
    async def conflict(_,exc): return JSONResponse(status_code=409,content={'detail':str(exc)})
    @app.exception_handler(NotFound)
    async def missing(_,exc): return JSONResponse(status_code=404,content={'detail':str(exc)})
    @app.exception_handler(ValueError)
    async def invalid(_,exc): return JSONResponse(status_code=422,content={'detail':str(exc)})
    @app.exception_handler(RequestValidationError)
    async def validation(_,exc): return JSONResponse(status_code=422,content={'detail':[{'loc':e['loc'],'msg':e['msg']} for e in exc.errors()]})
    @app.get('/',response_class=HTMLResponse)
    def home():
        html=(Path(__file__).parent/'templates'/'dashboard.html').read_text(encoding='utf-8')
        if public_demo:
            html=html.replace('<body>', '<body data-public-demo="true">').replace('id="login" class=', 'id="login" hidden class=')
        return html
    @app.get('/health')
    def health():
        try:
            with service.engine.connect() as c: c.execute(text('SELECT 1'))
        except Exception: return JSONResponse({'status':'unavailable'},503)
        return {'status':'ok','ai_mode':service.provider.mode,'local_demo':local_demo,'public_student_demo':public_demo}
    @app.get('/api/session')
    def session(a=Depends(actor)): return {'role':a['role'],'student_id':a['student'],'ai_mode':service.provider.mode,'synthetic_only':True,'public_student_demo':public_demo}
    @app.get('/api/progress')
    def progress(through:str|None=None,a=Depends(actor)):
        records=service.raw(a['student'])
        if through is not None:
            selected=next((r for r in records if r['external_id']==through),None)
            if selected is None: raise HTTPException(404,'Assessment not found')
            boundary=(selected['occurred_at'],selected['external_id'])
            records=[r for r in records if (r['occurred_at'],r['external_id'])<=boundary]
        return summarize_progress(records)
    @app.get('/api/profile')
    def profile(a=Depends(actor)): return service.profile(a['student'])
    @app.get('/api/history')
    def history(a=Depends(actor)): return service.raw(a['student'])
    @app.get('/api/revisions')
    def revisions(a=Depends(actor)): return service.revisions(a['student'])
    @app.post('/api/assessments')
    def ingest(body:Assessment,replace:bool=False,a=Depends(actor)):
        require(a,'student')
        with locks[a['student']]: return service.ingest(a['student'],body,replace)
    @app.post('/api/samples/{index}')
    def sample(index:int,replace:bool=False,a=Depends(actor)):
        require(a,'student')
        if service.provider.mode!='offline': raise HTTPException(409,'Samples are available in offline mode only.')
        if not 1<=index<=9: raise HTTPException(404,'Sample not found')
        with locks[a['student']]: return service.ingest(a['student'],Assessment.model_validate_json((ROOT/'sample_data'/f'A{index}.json').read_text(encoding='utf-8')),replace)
    @app.post('/api/strategy')
    def strategy(body:StrategyRequest,a=Depends(actor)):
        require(a,'student')
        with locks[a['student']]: return service.strategy(a['student'],body.rules,body.historical_budget)
    @app.post('/api/strategy/compare')
    def compare(body:StrategyRequest,a=Depends(actor)):
        require(a,'student'); rules=body.rules.model_dump()
        with locks[a['student']]:
            profile=service.profile(a['student']); raw=service.raw(a['student']); ctx=build_context(profile,rules,body.historical_budget)
            base=make_prompt(rules,raw,'raw'); opt=make_prompt(rules,ctx['history']) if ctx['status']=='ok' else None
            # Local benchmark only. No raw history is sent to a model.
            result={'baseline_bytes':units(base),'optimized_bytes':units(opt) if opt else None,'historical_bytes':ctx['history_bytes'],'budget_bytes':body.historical_budget,'context_status':ctx['status'],'baseline_tokens':None,'optimized_tokens':None,'tokenizer':'unavailable','offline_outputs_match':offline_prompt_response(base)==offline_prompt_response(opt) if opt else None}
            try:
                import sentencepiece as sp
                model=sp.SentencePieceProcessor(model_file=str(ROOT/'evidence'/'local_bpe.model'))
                result.update(baseline_tokens=len(model.encode(base)),optimized_tokens=len(model.encode(opt)) if opt else None,tokenizer='local BPE proxy (not provider tokens)')
            except (ImportError,OSError,RuntimeError): pass
            return result
    @app.get('/api/disputes')
    def disputes(a=Depends(actor)): return service.list_disputes(a['student'])
    @app.post('/api/disputes')
    def dispute(body:DisputeRequest,a=Depends(actor)):
        require(a,'student')
        with locks[a['student']]: return service.dispute(a['student'],body.observation_id,body.reason,body.corrective_note,body.image_b64)
    @app.post('/api/disputes/{dispute_id}/decision')
    def review(dispute_id:str,body:ReviewRequest,a=Depends(actor)):
        require(a,'reviewer')
        with locks[a['student']]: return service.review(a['student'],dispute_id,body,a['actor'])
    @app.post('/api/observations/{observation_id}/verify')
    def verify_candidate(observation_id:str,body:ReviewRequest,a=Depends(actor)):
        require(a,'reviewer')
        with locks[a['student']]: return service.verify_candidate(a['student'],observation_id,body,a['actor'])
    def asset_response(key):
        if not key or not (service.assets/key).is_file(): raise HTTPException(404,'Image unavailable')
        return FileResponse(service.assets/key,media_type='image/png',headers={'Cache-Control':'no-store'})
    @app.get('/api/attempts/{attempt_id}/image')
    def image(attempt_id:str,a=Depends(actor)):
        with service.engine.connect() as c:
            r=c.execute(select(attempts.c.image_key).where(attempts.c.student_id==a['student'],attempts.c.id==attempt_id)).first()
        return asset_response(r[0] if r else None)
    @app.get('/api/disputes/{dispute_id}/image')
    def dispute_image(dispute_id:str,a=Depends(actor)):
        with service.engine.connect() as c:
            r=c.execute(select(dispute_table.c.evidence_key).where(dispute_table.c.student_id==a['student'],dispute_table.c.id==dispute_id)).first()
        return asset_response(r[0] if r else None)
    @app.delete('/api/workspace')
    def reset(a=Depends(actor)):
        require(a,'student')
        if service.provider.mode!='offline': raise HTTPException(403,'Reset is restricted to synthetic offline workspaces.')
        with locks[a['student']]: return service.remove_student(a['student'])
    return app

app=create_app()

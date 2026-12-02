import base64, hashlib, io, json, os, uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict
from PIL import Image, ImageOps
from sqlalchemy import select, insert, update, delete, and_
from . import db
from .contracts import Assessment, Claim, ReviewRequest
from .ai import OfflineProvider, LiveProvider
from .memory import project
from .context import compact, build_context, make_prompt, plan

class Conflict(Exception): pass
class NotFound(Exception): pass

def now(): return datetime.now(timezone.utc).isoformat()
def uid(): return str(uuid.uuid4())
def sha(data): return hashlib.sha256(data).hexdigest()
def row(x): return dict(x._mapping)

def normalize(a,rules):
    d=a.model_dump(exclude={'image_b64'}); t=a.residence_seconds; events=a.events
    quality='verified' if t is not None else 'unavailable'
    if events:
        opened=None; computed=0; valid=True
        for e in events:
            if e.kind=='enter':
                if opened is not None: valid=False
                opened=e.elapsed_seconds
            elif e.kind=='leave':
                if opened is None: valid=False
                else: computed+=e.elapsed_seconds-opened; opened=None
            elif e.kind in ('pause','resume'): valid=False # cannot infer active time
        if opened is not None: valid=False
        if valid and any(e.kind=='enter' for e in events):
            if t is None: t=computed; quality='verified'
            elif t!=computed: quality='conflicting'
        elif any(e.kind in ('enter','leave','pause','resume') for e in events): quality='conflicting'
    correct='ungraded'; marks=None
    if a.status=='answered' and a.correct_answer is not None:
        correct='correct' if a.answer.strip()==a.correct_answer.strip() else 'incorrect'
        marks=rules.correct_marks if correct=='correct' else rules.wrong_marks
    elif a.status in ('visited_unanswered','not_visited'): correct='not_applicable'; marks=0
    d.update(residence_seconds=t,timing_quality=quality,correctness=correct,marks=marks,visit_count=sum(e.kind=='enter' for e in events) if events else None)
    return d

class Service:
    def __init__(self, engine, asset_dir='assets', provider=None):
        self.engine=engine; self.assets=Path(asset_dir); self.assets.mkdir(parents=True,exist_ok=True)
        self.provider=provider or OfflineProvider()
    def init(self): db.metadata.create_all(self.engine)
    def _lock(self,c,student):
        r=c.execute(select(db.students).where(db.students.c.id==student).with_for_update()).first()
        if not r:
            p=project([]); p['execution_mode']=self.provider.mode
            if c.dialect.name=='postgresql':
                from sqlalchemy.dialects.postgresql import insert as pg_insert
                created=c.execute(pg_insert(db.students).values(id=student,version=0,profile=p).on_conflict_do_nothing(index_elements=['id'])).rowcount
                if not created: return row(c.execute(select(db.students).where(db.students.c.id==student).with_for_update()).one())
            else: c.execute(insert(db.students).values(id=student,version=0,profile=p))
            c.execute(insert(db.profiles).values(student_id=student,version=0,created_at=now(),reason='initialize',snapshot=p)); return {'id':student,'version':0,'profile':p}
        result=row(r)
        if result['profile'].get('execution_mode')!=self.provider.mode: raise Conflict('Use a separate student database for live and offline execution')
        return result
    def _read_records(self,c,student):
        ars=[row(x) for x in c.execute(select(db.assessments).where(db.assessments.c.student_id==student,db.assessments.c.active.is_(True)).order_by(db.assessments.c.occurred_at,db.assessments.c.external_id))]
        byid={x['id']:x for x in ars};
        for x in ars: x['attempts']=[]
        atts={}
        for x in c.execute(select(db.attempts).where(db.attempts.c.student_id==student).order_by(db.attempts.c.slot)):
            a=row(x)
            if a['assessment_id'] in byid: a['observations']=[]; atts[a['id']]=a; byid[a['assessment_id']]['attempts'].append(a)
        for x in c.execute(select(db.observations).where(db.observations.c.student_id==student,db.observations.c.current.is_(True))):
            o=row(x)
            if o['attempt_id'] in atts: atts[o['attempt_id']]['observations'].append(o)
        # Exclude internal storage locators and image contents from raw-history prompt.
        for a in atts.values(): a.pop('image_key',None)
        return ars
    def raw(self,student):
        with self.engine.connect() as c: return self._read_records(c,student)
    def _save(self,c,student,old,reason):
        records=self._read_records(c,student); p=project(records); p['execution_mode']=self.provider.mode
        # Track comparable follow-up outcomes for stored strategies (association only).
        for r in c.execute(select(db.recommendations).where(db.recommendations.c.student_id==student)):
            rec=row(r); payload=rec['payload']; baseline=payload.get('baseline')
            if not baseline: continue
            follow=[a for a in records if a['occurred_at']>rec['created_at'] and a['rules']==payload['rules']]
            values=[]
            for a in follow:
                ts=[x['payload'] for x in a['attempts'] if x['payload']['timing_quality']=='verified']
                if len(ts)==len(a['attempts']) and ts:
                    values.append(sum(x['residence_seconds'] or 0 for x in ts if x['correctness']=='incorrect' or x['status']=='visited_unanswered'))
            p['feedback_effectiveness'].append({'recommendation_id':rec['id'],'baseline_mean_unsuccessful_residence_s':baseline['mean'],'baseline_n':baseline['n'],'followup_n':len(values),'followup_mean':sum(values)/len(values) if values else None,'causal_effect':'not_established','adoption':'unknown'})
        v=old['version']+1
        c.execute(insert(db.profiles).values(student_id=student,version=v,created_at=now(),reason=reason,snapshot=p))
        c.execute(update(db.students).where(db.students.c.id==student).values(version=v,profile=p))
        return {'student_id':student,'version':v,**p}
    def profile(self,student):
        with self.engine.begin() as c:
            s=self._lock(c,student); return {'student_id':student,'version':s['version'],**s['profile']}
    def _image(self,value):
        if not value: return None
        try:
            raw=base64.b64decode(value,validate=True)
            if len(raw)>3_000_000: raise ValueError('image too large')
            with Image.open(io.BytesIO(raw)) as im:
                if im.width*im.height>12_000_000 or im.format not in ('PNG','JPEG'): raise ValueError('unsupported image dimensions/type')
                im.load(); im=ImageOps.exif_transpose(im).convert('RGB'); f=io.BytesIO(); im.save(f,format='PNG'); return f.getvalue()
        except Exception as e: raise ValueError('invalid image: '+str(e)) from e
    def ingest(self,student,data:Assessment,replace=False):
        # Normalize and validate images before writing or invoking AI.
        normalized=[]
        for a in data.attempts:
            p=normalize(a,data.rules); image=self._image(a.image_b64)
            normalized.append((a,p,image,sha(image) if image else None))
        if data.rules.duration_seconds and sum(p['residence_seconds'] or 0 for _,p,_,_ in normalized if p['timing_quality']=='verified')>data.rules.duration_seconds: raise ValueError('derived residence exceeds duration')
        rules=data.rules.model_dump(); occurred=data.occurred_at.isoformat(timespec="microseconds")
        fingerprint=sha(compact([data.external_id,occurred,data.kind,rules,sorted([[p,h] for _,p,_,h in normalized],key=lambda x:x[0]['slot'])]).encode())
        # Avoid repeated model calls on exact duplicate before inference; transaction checks again.
        with self.engine.connect() as c:
            prior=c.execute(select(db.assessments).where(db.assessments.c.student_id==student,db.assessments.c.external_id==data.external_id,db.assessments.c.fingerprint==fingerprint)).first()
            active=c.execute(select(db.assessments).where(db.assessments.c.student_id==student,db.assessments.c.external_id==data.external_id,db.assessments.c.active.is_(True))).first()
        if prior: return {'status':'duplicate','assessment_id':prior._mapping['id'],'profile':self.profile(student)}
        if active and not replace: raise Conflict('changed payload requires explicit replace=true')
        expected_active=active._mapping['id'] if active else None
        # Selection: failures, slow answers and deterministic 20% sample of other usable images.
        prepared=[]; coverage=[]; live_calls=0
        live_limit=max(1,min(50,int(os.getenv('MAX_LIVE_ANALYSES_PER_ASSESSMENT','8'))))
        for a,p,image,h in normalized:
            subject=next(s.subject for s in data.rules.sections if s.key==a.section)
            cohort=('timed' if data.rules.duration_seconds else 'untimed')+'|'+data.rules.navigation+'|'+a.difficulty
            # Subject-anchored path is canonicalized at ingestion. Unknown concept is not inferred.
            concept=(a.concept if a.concept.startswith(subject+'/') else subject+'/'+a.concept) if a.concept else None
            selected=bool(image and (p['correctness']!='correct' or (p['residence_seconds'] or 0)>=240 or int(sha((data.external_id+a.slot).encode())[:8],16)%5==0 or self.provider.mode=='offline'))
            # Offline synthetic fixtures include controlled positive counterexamples; all supplied fixture images are selected.
            claims=[]; result={'status':'not_selected' if image else 'missing_image','mode':self.provider.mode}
            if selected and self.provider.mode=='live' and live_calls>=live_limit:
                result={'status':'budget_deferred','mode':self.provider.mode}
            elif selected:
                if self.provider.mode=='live': live_calls+=1
                try: claims,result=self.provider.analyze(p,image)
                except Exception as e: result={'status':'analysis_failed','mode':self.provider.mode,'error_type':type(e).__name__}
            claim_rows=[]
            for claim in claims:
                claim=Claim.model_validate(claim).model_dump()
                # Live diagnoses are candidates; only a reviewer may verify them. Fixtures are synthetic ground truth only.
                claim_rows.append((claim,'verified' if self.provider.mode=='offline' else 'pending',self.provider.mode))
            t=p['residence_seconds']
            if data.rules.duration_seconds and p['timing_quality']=='verified' and t is not None and a.difficulty!='unknown':
                polarity='support' if t>=300 and (p['correctness']=='incorrect' or p['status']=='visited_unanswered') else 'counter' if t<=180 and p['correctness']=='correct' else None
                if polarity:
                    claim_rows.append(({'label':'TIME_EXTENDED_UNSUCCESSFUL','polarity':polarity,'claim':'Residence time and answer outcome meet configured heuristic.','evidence':f'{t}s; {p["correctness"]}','alternative':None},'verified','deterministic'))
            p['analysis']=result; coverage.append({'slot':a.slot,'selected':selected,**result})
            prepared.append((a,p,image,h,subject,concept,cohort,claim_rows))
        with self.engine.begin() as c:
            old=self._lock(c,student)
            existing=c.execute(select(db.assessments).where(db.assessments.c.student_id==student,db.assessments.c.external_id==data.external_id,db.assessments.c.fingerprint==fingerprint)).first()
            if existing: return {'status':'duplicate','assessment_id':existing._mapping['id'],'profile':{'student_id':student,'version':old['version'],**old['profile']}}
            current=c.execute(select(db.assessments).where(db.assessments.c.student_id==student,db.assessments.c.external_id==data.external_id,db.assessments.c.active.is_(True))).first()
            if (current._mapping['id'] if current else None)!=expected_active: raise Conflict('source changed during analysis; retry')
            rev=1 if not current else current._mapping['revision']+1
            if current:
                c.execute(update(db.assessments).where(db.assessments.c.student_id==student,db.assessments.c.id==expected_active).values(active=False))
                old_attempts=select(db.attempts.c.id).where(db.attempts.c.student_id==student,db.attempts.c.assessment_id==expected_active)
                old_obs=select(db.observations.c.id).where(db.observations.c.student_id==student,db.observations.c.attempt_id.in_(old_attempts))
                c.execute(update(db.disputes).where(db.disputes.c.student_id==student,db.disputes.c.observation_id.in_(old_obs),db.disputes.c.status.in_(['pending','more_evidence'])).values(status='superseded'))
            aid=uid(); c.execute(insert(db.assessments).values(student_id=student,id=aid,external_id=data.external_id,revision=rev,occurred_at=occurred,kind=data.kind,fingerprint=fingerprint,active=True,rules=rules))
            feedback=[]
            for a,p,image,h,subject,concept,cohort,claims in prepared:
                atid=uid(); key=None
                if image:
                    key=uid()+'.png'; (self.assets/key).write_bytes(image)
                c.execute(insert(db.attempts).values(student_id=student,id=atid,assessment_id=aid,slot=a.slot,family=a.family,subject=subject,concept=concept,cohort=cohort,payload=p,image_key=key,image_hash=h))
                obs=[]
                for claim,verification,origin in claims:
                    oid=uid(); c.execute(insert(db.observations).values(student_id=student,id=oid,revision=1,attempt_id=atid,label=claim['label'],polarity=claim['polarity'],claim=claim,verification=verification,origin=origin,current=True,restricted=False,created_at=now())); obs.append({'id':oid,'verification':verification,**claim})
                feedback.append({'slot':a.slot,'correctness':p['correctness'],'marks':p['marks'],'residence_seconds':p['residence_seconds'],'timing_quality':p['timing_quality'],'observations':obs,'limitation':None if any(o['verification']=='verified' and not o['label'].startswith('TIME_') for o in obs) else 'No verified solving-method diagnosis.'})
            state=self._save(c,student,old,'assessment:'+data.external_id)
            return {'status':'processed','assessment_id':aid,'revision':rev,'analysis_coverage':coverage,'feedback':feedback,'profile':state}
    def _current_obs(self,c,student,oid):
        r=c.execute(select(db.observations).join(db.attempts,and_(db.observations.c.student_id==db.attempts.c.student_id,db.observations.c.attempt_id==db.attempts.c.id)).join(db.assessments,and_(db.attempts.c.student_id==db.assessments.c.student_id,db.attempts.c.assessment_id==db.assessments.c.id)).where(db.observations.c.student_id==student,db.observations.c.id==oid,db.observations.c.current.is_(True),db.assessments.c.active.is_(True))).first()
        if not r: raise NotFound('active observation not found')
        return row(r)
    def dispute(self,student,oid,reason,corrective_note=None,image_b64=None):
        image=self._image(image_b64)
        with self.engine.begin() as c:
            old=self._lock(c,student); o=self._current_obs(c,student,oid)
            existing=c.execute(select(db.disputes).where(db.disputes.c.student_id==student,db.disputes.c.observation_id==oid,db.disputes.c.observation_revision==o['revision'],db.disputes.c.status.in_(['pending','more_evidence']))).first()
            if existing: return {'status':'duplicate','id':existing._mapping['id'],'version':old['version']}
            did=uid(); evidence_key=None
            if image:
                evidence_key=uid()+'.png'; (self.assets/evidence_key).write_bytes(image)
            c.execute(insert(db.disputes).values(student_id=student,id=did,observation_id=oid,observation_revision=o['revision'],reason=reason,corrective_note=corrective_note,evidence_key=evidence_key,evidence_hash=sha(image) if image else None,status='pending',decisions=[],created_at=now()))
            c.execute(update(db.observations).where(db.observations.c.student_id==student,db.observations.c.id==oid,db.observations.c.revision==o['revision']).values(restricted=True))
            return {'id':did,'status':'pending','profile':self._save(c,student,old,'dispute:'+did)}
    def review(self,student,did,request:ReviewRequest,reviewer):
        with self.engine.begin() as c:
            old=self._lock(c,student); result=c.execute(select(db.disputes).where(db.disputes.c.student_id==student,db.disputes.c.id==did)).first()
            if not result: raise NotFound('dispute not found')
            d=row(result)
            if d['status'] not in ('pending','more_evidence'): raise Conflict('review already closed')
            o=self._current_obs(c,student,d['observation_id'])
            if o['revision']!=d['observation_revision']: raise Conflict('observation revision changed')
            if request.decision in ('approve','reject') and o['origin']!='deterministic':
                asset=c.execute(select(db.attempts.c.image_key).where(db.attempts.c.student_id==student,db.attempts.c.id==o['attempt_id'])).scalar_one()
                if not asset or not (self.assets/asset).exists(): raise Conflict('source image unavailable; cannot verify or reinstate')
            decision=request.decision; status={'approve':'approved','reject':'rejected','request_evidence':'more_evidence'}[decision]
            decisions=d['decisions']+[{'reviewer':reviewer,'decision':decision,'justification':request.justification,'at':now()}]
            if decision=='approve':
                claim=request.correction.model_dump(); c.execute(update(db.observations).where(db.observations.c.student_id==student,db.observations.c.id==o['id'],db.observations.c.revision==o['revision']).values(current=False,restricted=True))
                c.execute(insert(db.observations).values(student_id=student,id=o['id'],revision=o['revision']+1,attempt_id=o['attempt_id'],label=claim['label'],polarity=claim['polarity'],claim=claim,verification='verified',origin='reviewer',current=True,restricted=False,created_at=now()))
            elif decision=='reject':
                c.execute(update(db.observations).where(db.observations.c.student_id==student,db.observations.c.id==o['id'],db.observations.c.revision==o['revision']).values(restricted=False))
            c.execute(update(db.disputes).where(db.disputes.c.student_id==student,db.disputes.c.id==did).values(status=status,decisions=decisions))
            return {'id':did,'status':status,'profile':self._save(c,student,old,'review:'+did)}
    def verify_candidate(self,student,oid,request:ReviewRequest,reviewer):
        # A flagged live-model candidate can be reviewed without a student dispute.
        if request.decision not in ('approve','reject'): raise ValueError('candidate review must approve or reject')
        with self.engine.begin() as c:
            old=self._lock(c,student); o=self._current_obs(c,student,oid)
            if o['verification']!='pending' or o['restricted']: raise Conflict('not an unrestricted pending candidate')
            asset=c.execute(select(db.attempts.c.image_key).where(db.attempts.c.student_id==student,db.attempts.c.id==o['attempt_id'])).scalar_one()
            if not asset or not (self.assets/asset).exists(): raise Conflict('source image unavailable')
            claim=request.correction.model_dump() if request.decision=='approve' else o['claim']
            claim={**claim,'reviewer':reviewer,'review_justification':request.justification}
            c.execute(update(db.observations).where(db.observations.c.student_id==student,db.observations.c.id==oid,db.observations.c.revision==o['revision']).values(current=False,restricted=True))
            c.execute(insert(db.observations).values(student_id=student,id=oid,revision=o['revision']+1,attempt_id=o['attempt_id'],label=claim['label'],polarity=claim['polarity'],claim=claim,verification='verified' if request.decision=='approve' else 'rejected',origin='reviewer',current=True,restricted=False,created_at=now()))
            return {'id':oid,'status':request.decision,'profile':self._save(c,student,old,'candidate_review:'+oid)}
    def list_disputes(self,student):
        with self.engine.connect() as c:
            result=[row(x) for x in c.execute(select(db.disputes).where(db.disputes.c.student_id==student).order_by(db.disputes.c.created_at.desc()))]
            for d in result: d['has_evidence']=bool(d.pop('evidence_key',None))
            return result
    def strategy(self,student,rules,budget):
        r=rules.model_dump(); fp=sha(compact([r,budget]).encode())
        with self.engine.begin() as c:
            old=self._lock(c,student)
            cached=c.execute(select(db.recommendations).where(db.recommendations.c.student_id==student,db.recommendations.c.profile_version==old['version'],db.recommendations.c.fingerprint==fp)).first()
            if cached: return {**cached._mapping['payload'],'cached':True}
            context=build_context(old['profile'],r,budget)
            out=plan(r,context['history']); prompt=make_prompt(r,context['history']) if context['status']=='ok' else None
            # L2 plan is deterministic by design. No external text generation is necessary.
            baseline=[]
            for a in self._read_records(c,student):
                if a['rules']!=r: continue
                ps=[x['payload'] for x in a['attempts']]
                if ps and all(x['timing_quality']=='verified' for x in ps): baseline.append(sum(x['residence_seconds'] or 0 for x in ps if x['correctness']=='incorrect' or x['status']=='visited_unanswered'))
            result={'profile_version':old['version'],'mode':'deterministic','rules':r,'context':context,'prompt':prompt,'strategy':out,'baseline':{'mean':sum(baseline)/len(baseline),'n':len(baseline)} if baseline else None}
            c.execute(insert(db.recommendations).values(student_id=student,id=uid(),profile_version=old['version'],fingerprint=fp,payload=result,created_at=now())); return result
    def expire_images(self,student,before):
        """Conservative expiry: revoke all image-derived observations and remove stored files.
        Demo does not implement backup/provider deletion or legal holds."""
        keys=[]
        with self.engine.begin() as c:
            old=self._lock(c,student)
            rows=c.execute(select(db.attempts).join(db.assessments,and_(db.attempts.c.student_id==db.assessments.c.student_id,db.attempts.c.assessment_id==db.assessments.c.id)).where(db.attempts.c.student_id==student,db.assessments.c.occurred_at<before,db.attempts.c.image_key.is_not(None))).all()
            for rr in rows:
                a=row(rr); keys.append(a['image_key']); c.execute(update(db.attempts).where(db.attempts.c.student_id==student,db.attempts.c.id==a['id']).values(image_key=None,image_hash=None))
                c.execute(update(db.observations).where(db.observations.c.student_id==student,db.observations.c.attempt_id==a['id'],db.observations.c.origin!='deterministic').values(restricted=True))
            result=self._save(c,student,old,'image_expiry') if keys else {'student_id':student,'version':old['version'],**old['profile']}
        for key in keys: (self.assets/key).unlink(missing_ok=True)
        return {'expired_images':len(keys),'profile':result}

    def revisions(self,student):
        with self.engine.connect() as c:
            rows=c.execute(select(db.profiles).where(db.profiles.c.student_id==student).order_by(db.profiles.c.version)).all()
            return [{'version':r._mapping['version'],'created_at':r._mapping['created_at'],'reason':r._mapping['reason'],'patterns':[{k:p[k] for k in ('id','label','scope','state','support','eligible','episode')} for p in r._mapping['snapshot'].get('patterns',[])], 'totals':r._mapping['snapshot'].get('totals',{})} for r in rows]
    def remove_student(self,student):
        # Application data only; external provider/backup deletion is not implemented.
        keys=[]
        with self.engine.begin() as c:
            self._lock(c,student)
            keys.extend(x[0] for x in c.execute(select(db.attempts.c.image_key).where(db.attempts.c.student_id==student,db.attempts.c.image_key.is_not(None))))
            keys.extend(x[0] for x in c.execute(select(db.disputes.c.evidence_key).where(db.disputes.c.student_id==student,db.disputes.c.evidence_key.is_not(None))))
            for t in (db.disputes,db.recommendations,db.observations,db.attempts,db.assessments,db.profiles):
                c.execute(delete(t).where(t.c.student_id==student))
            c.execute(delete(db.students).where(db.students.c.id==student))
        failed=0
        for key in keys:
            try: (self.assets/key).unlink(missing_ok=True)
            except OSError: failed+=1
        return {'status':'cleared' if not failed else 'partial','file_deletion_failures':failed,'images_targeted':len(keys)}

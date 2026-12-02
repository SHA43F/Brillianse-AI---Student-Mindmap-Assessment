from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

class Section(Strict):
    key: str = Field(min_length=1,max_length=60)
    subject: str = Field(min_length=1,max_length=80)
    limit_seconds: int | None = Field(None,gt=0)

class Rules(Strict):
    duration_seconds: int | None = Field(None,gt=0,le=86400)
    navigation: Literal['free','sequential','section_locked']='free'
    correct_marks: float = Field(4,gt=0,le=100)
    wrong_marks: float = Field(-1,le=0,ge=-100)
    sections: list[Section] = Field(min_length=1,max_length=20)
    @model_validator(mode='after')
    def coherent(self):
        if len({s.key for s in self.sections})!=len(self.sections): raise ValueError('duplicate section')
        limits=[s.limit_seconds for s in self.sections]
        if self.duration_seconds and sum(x or 0 for x in limits)>self.duration_seconds: raise ValueError('section limits exceed duration')
        if self.navigation=='section_locked' and (not self.duration_seconds or any(x is None for x in limits)): raise ValueError('section_locked requires duration and every section limit')
        return self

class Event(Strict):
    kind: Literal['enter','leave','answer_change','submit','pause','resume']
    elapsed_seconds: int = Field(ge=0,le=86400)

class Attempt(Strict):
    slot: str = Field(min_length=1,max_length=80)
    family: str = Field(min_length=1,max_length=100)
    section: str
    concept: str | None = Field(None,max_length=120)
    difficulty: Literal['easy','medium','hard','unknown']='unknown'
    question: str = Field(min_length=1,max_length=6000)
    correct_answer: str | None = Field(None,max_length=500)
    answer: str | None = Field(None,max_length=500)
    status: Literal['answered','visited_unanswered','not_visited','unknown']
    residence_seconds: int | None = Field(None,ge=0,le=86400)
    events: list[Event] = Field(default_factory=list,max_length=200)
    reference_solution: str | None = Field(None,max_length=6000)
    image_b64: str | None = Field(None,max_length=4_000_000)
    @model_validator(mode='after')
    def coherent(self):
        if (self.status=='answered')!=(self.answer is not None) and self.status!='unknown': raise ValueError('answer/status mismatch')
        if self.status=='not_visited' and (self.events or self.residence_seconds not in (None,0)): raise ValueError('not visited has telemetry')
        if any(a.elapsed_seconds>b.elapsed_seconds for a,b in zip(self.events,self.events[1:])): raise ValueError('events out of order')
        return self

class Assessment(Strict):
    external_id: str = Field(min_length=1,max_length=100)
    occurred_at: datetime
    kind: Literal['mock','exam','homework']
    rules: Rules
    attempts: list[Attempt] = Field(min_length=1,max_length=200)
    @model_validator(mode='after')
    def coherent(self):
        if self.occurred_at.tzinfo is None: raise ValueError('timestamp must include timezone')
        self.occurred_at=self.occurred_at.astimezone(timezone.utc)
        if len({a.slot for a in self.attempts})!=len(self.attempts): raise ValueError('duplicate question slot')
        sections={s.key for s in self.rules.sections}
        if any(a.section not in sections for a in self.attempts): raise ValueError('unknown section')
        if self.rules.duration_seconds:
            if any(e.elapsed_seconds>self.rules.duration_seconds for a in self.attempts for e in a.events): raise ValueError('event exceeds exam duration')
            if sum(a.residence_seconds or 0 for a in self.attempts)>self.rules.duration_seconds: raise ValueError('total residence exceeds exam duration')
        return self

Label=Literal['ERR_ARITHMETIC','ERR_CONCEPT','ERR_SUBMISSION','METHOD_EXPANSION','METHOD_SUBSTITUTION','METHOD_FORMULA','METHOD_ISOLATION','METHOD_CROSS_MULTIPLY','TIME_EXTENDED_UNSUCCESSFUL']
class Claim(Strict):
    label: Label
    polarity: Literal['support','counter']
    claim: str = Field(min_length=1,max_length=1000)
    evidence: str = Field(min_length=1,max_length=1000)
    alternative: str | None = Field(None,max_length=1000)

class DisputeRequest(Strict):
    observation_id: str
    reason: str = Field(min_length=1,max_length=2000)
    corrective_note: str | None = Field(None,max_length=2000)
    image_b64: str | None = Field(None,max_length=4_000_000)

class ReviewRequest(Strict):
    decision: Literal['approve','reject','request_evidence']
    justification: str = Field(min_length=1,max_length=2000)
    correction: Claim | None = None
    @model_validator(mode='after')
    def coherent(self):
        if self.decision=='approve' and self.correction is None: raise ValueError('approval requires corrected claim')
        if self.decision!='approve' and self.correction is not None: raise ValueError('correction only on approval')
        return self

class StrategyRequest(Strict):
    rules: Rules
    historical_budget: int = Field(500,ge=0,le=4000)

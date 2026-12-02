"""Task-specific projection; hard UTF-8 byte ceiling is conservative for byte-level BPE text.
Provider framing and image tokens are outside this text-history bound. Actual tokenizer used by benchmark separately.
"""
import json
from .memory import LABELS, project

def compact(x): return json.dumps(x,separators=(',',':'),ensure_ascii=False,sort_keys=True)
def units(x): return len((x if isinstance(x,str) else compact(x)).encode('utf-8'))

def facts(profile,rules):
    subjects={s['subject'] for s in rules['sections']}
    # Cohorts are explicit timed/untimed + navigation + difficulty; match timed and navigation.
    prefix=('timed' if rules.get('duration_seconds') else 'untimed')+'|'+rules['navigation']+'|'
    candidates=[]
    for s in profile['conceptual_mastery']:
        if s['scope'] in subjects and s['cohort'].startswith(prefix) and s['graded']>=3 and s['family_count']>=3:
            candidates.append({'kind':'stat','scope':s['scope'],'cohort':s['cohort'],'accuracy':s['accuracy'],'n':s['graded'],'coverage':round(s['attempted']/s['opportunities'],3),'median_s':s['median_residence_seconds']})
    # Only use subject-level patterns for the generalized strategy; concept paths may start with subject/.
    for p in profile['patterns']:
        if p['eligible'] and p['cohort'].startswith(prefix) and (p['scope'] in subjects or p['scope'].split('/')[0] in subjects):
            candidates.append({'kind':'pattern','scope':p['scope'],'label':p['label'],'state':p['state'],'n':p['support'],'assessments':p['assessments'],'ref':p['id']})
    return sorted(candidates,key=lambda x:(x['kind'],x['scope'],x.get('cohort',''),x.get('label','')))

def build_context(profile,rules,budget=500):
    candidates=facts(profile,rules)
    # Pick one comparable cohort per subject by evidence volume; mandatory relevant stats and high-impact time patterns.
    stats={}
    for f in candidates:
        if f['kind']=='stat' and (f['scope'] not in stats or f['n']>stats[f['scope']]['n']): stats[f['scope']]=f
    mandatory=list(stats.values())+[f for f in candidates if f['kind']=='pattern' and f['label']=='TIME_EXTENDED_UNSUCCESSFUL']
    optional=[f for f in candidates if f['kind']=='pattern' and f not in mandatory]
    # Mandatory evidence cannot silently disappear. Fallback does not issue an AI request.
    if units(mandatory)>budget: return {'status':'fallback','reason':'mandatory historical context exceeds budget','history':[],'history_bytes':0,'candidate_count':len(candidates),'selected_count':0}
    selected=list(mandatory)
    for f in sorted(optional,key=lambda x:(-x['n']/max(1,units(x)),x['ref'])):
        if units(selected+[f])<=budget: selected.append(f)
    return {'status':'ok','history':selected,'history_bytes':units(selected),'candidate_count':len(candidates),'selected_count':len(selected)}

INSTRUCTION='Construct a feasible L2 exam plan. Use only supplied evidence and rules. No unsupported numerical gains. Respect navigation, time and marking. Distinguish uncertainty.'
def make_prompt(rules,history,mode='optimized'):
    return compact({'instruction':INSTRUCTION,'rules':rules,'history_type':mode,'history':history})

def plan(rules,history):
    sections=rules['sections']; duration=rules.get('duration_seconds'); navigation=rules['navigation']; stats={}
    for x in history:
        if x['kind']=='stat' and (x['scope'] not in stats or x['n']>stats[x['scope']]['n']): stats[x['scope']]=x
    ordered=list(sections)
    if navigation=='free': ordered.sort(key=lambda s: (-(stats.get(s['subject'],{}).get('accuracy') or 0),s['key']))
    allocation={s['key']:None for s in ordered}; review=0
    if duration:
        if navigation=='section_locked': allocation={s['key']:s['limit_seconds'] for s in ordered}
        else:
            # Allocate equally subject to caps, reserve review only when free; leave unallocatable time unassigned.
            review=duration//10 if navigation=='free' else 0; remaining=duration-review
            allocation={s['key']:0 for s in ordered}
            eligible=list(ordered)
            while remaining and eligible:
                share=max(1,remaining//len(eligible)); progressed=0
                for s in eligible:
                    cap=s.get('limit_seconds') or duration; add=min(share,cap-allocation[s['key']],remaining)
                    allocation[s['key']]+=add; remaining-=add; progressed+=add
                    if remaining==0: break
                eligible=[s for s in eligible if allocation[s['key']]<(s.get('limit_seconds') or duration)]
                if not progressed: break
    actions=[]
    if navigation=='free': actions.append('Defer stalled questions and revisit only if time remains.')
    else: actions.append('Follow prescribed order; do not rely on revisits.')
    if rules['wrong_marks']<0: actions.append('Account for wrong-answer penalties; no assumed guessing accuracy.')
    else: actions.append('Consider answering remaining questions if time and rules allow.')
    for p in history:
        if p['kind']!='pattern': continue
        if p['label']=='TIME_EXTENDED_UNSUCCESSFUL': actions.append(f"{p['scope']}: use a time-box for stalled attempts; observed residence is not active solving time.")
        elif p['label']=='ERR_ARITHMETIC': actions.append(f"{p['scope']}: check final arithmetic ({p['state']} pattern).")
        elif p['label']=='ERR_CONCEPT': actions.append(f"{p['scope']}: review the evidenced concept before the exam.")
        elif p['label']=='ERR_SUBMISSION': actions.append(f"{p['scope']}: compare submitted answer to final working.")
    return {'sequence':[s['key'] for s in ordered],'allocation_seconds':allocation,'review_seconds':review,'unallocated_seconds':None if duration is None else duration-review-sum(allocation.values()),'actions':actions,'personalized':bool(stats or any(x['kind']=='pattern' for x in history)),'limitations':'Heuristic allocation, no guaranteed score improvement. Missing evidence limits personalization.'}

def offline_prompt_response(prompt):
    """Deterministic comparator, not a simulated claim of LLM quality. Reads only supplied prompt."""
    p=json.loads(prompt)
    h=facts(project(p['history']),p['rules']) if p['history_type']=='raw' else p['history']
    return plan(p['rules'],h)

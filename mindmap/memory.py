"""Pure deterministic projections from eligible source records. No LLM writes memory."""
from collections import defaultdict
from statistics import median
import hashlib, json
LABELS={
 'ERR_ARITHMETIC':('error_patterns','Arithmetic errors'),
 'ERR_CONCEPT':('conceptual_mastery','Conceptual misconception'),
 'ERR_SUBMISSION':('error_patterns','Submission inconsistency'),
 'METHOD_EXPANSION':('problem_solving','Algebraic expansion'),
 'METHOD_SUBSTITUTION':('problem_solving','Substitution'),
 'METHOD_FORMULA':('problem_solving','Formula method'),
 'METHOD_ISOLATION':('problem_solving','Algebraic isolation'),
 'METHOD_CROSS_MULTIPLY':('problem_solving','Cross multiplication'),
 'TIME_EXTENDED_UNSUCCESSFUL':('time_management','Extended unsuccessful residence time'),
}

def stable_id(*parts): return hashlib.sha256(json.dumps(parts,separators=(',',':')).encode()).hexdigest()[:16]

def episode_state(events):
    """Evidence per distinct question family within the current episode.
    Chronological replay is intentionally used in the MVP to handle corrections/out-of-order input.
    """
    state='observed'; episode=1; seen={}; streak=[]; established_once=False
    def promotes():
        latest=sorted(seen.values(),key=lambda x:(x['occurred_at'],x['assessment_id'],x['attempt_id']))[-6:]
        bad=[x for x in latest if x['polarity']=='support']
        return len(bad)>=3 and len({x['assessment_id'] for x in bad})>=2 and len({x['family'] for x in bad})>=3
    for e in events:
        if state=='resolved':
            if e['polarity']=='counter': continue
            episode+=1; seen={}; streak=[]; state='reassessment_required'; established_once=False
        # latest eligible evidence per family; repeated items never create independent support
        seen[e['family']]=e
        if e['polarity']=='support':
            streak=[]
            if promotes(): state='established'; established_once=True
            elif established_once: state='reassessment_required'; established_once=False
        else:
            streak=[x for x in streak if x['family']!=e['family']]+[e]
            if established_once and len(streak)>=3 and len({x['assessment_id'] for x in streak})>=2:
                state='resolved'
            elif established_once and len(streak)>=2: state='improving'
            elif established_once and not promotes(): state='reassessment_required'; established_once=False
            elif not established_once and promotes(): state='established'; established_once=True
    support=[x for x in seen.values() if x['polarity']=='support']
    counter=[x for x in seen.values() if x['polarity']=='counter']
    return {'state':state,'episode':episode,'eligible':state in ('established','improving'),'support':len(support),'counter':len(counter),'assessments':len({x['assessment_id'] for x in support}),'families':len(support),'consecutive_counter':len(streak),'evidence_refs':[x['ref'] for x in seen.values()]}

def project(records):
    """records are active assessments with normalized attempts and current observations.
    Historical rates use valid graded opportunities; method-specific counters require direct evidence.
    """
    opportunities=defaultdict(list); groups=defaultdict(list); methods=defaultdict(set); totals={'assessments':len(records),'questions':0,'graded':0,'correct':0,'marks':0.0,'residence_known':0,'residence_seconds':0,'unsuccessful_residence_seconds':0,'missing_images':0,'timing_conflicts':0}
    for assessment in records:
        for a in assessment['attempts']:
            p=a['payload']; totals['questions']+=1
            if p['correctness'] in ('correct','incorrect'): totals['graded']+=1; totals['correct']+=p['correctness']=='correct'
            totals['marks']+=p['marks'] or 0
            if not a.get('image_hash'): totals['missing_images']+=1
            if p['timing_quality']=='conflicting': totals['timing_conflicts']+=1
            t=p['residence_seconds'] if p['timing_quality']=='verified' else None
            if t is not None:
                totals['residence_known']+=1; totals['residence_seconds']+=t
                if p['correctness']=='incorrect' or p['status']=='visited_unanswered': totals['unsuccessful_residence_seconds']+=t
            for scope in {a['subject'],a['concept']} - {None}:
                opportunities[(scope,a['cohort'])].append((a,p,t))
            # Current and verified only. Collapsing contradictory claims for one opportunity avoids inflated support.
            bykey=defaultdict(list)
            for o in a['observations']:
                if o['verification']!='verified' or o['restricted'] or o['label'] not in LABELS: continue
                dim,_=LABELS[o['label']]; scope=a['subject'] if dim=='time_management' else a['concept']
                if not scope: continue
                if o['label'].startswith('METHOD_'):
                    methods[(scope,a['cohort'],o['label'])].add(a['id']); continue
                bykey[(dim,o['label'],scope,a['cohort'])].append(o)
            for key,obs in bykey.items():
                if len({o['polarity'] for o in obs})!=1: continue
                o=sorted(obs,key=lambda x:x['id'])[0]
                groups[key].append({'assessment_id':assessment['external_id'],'occurred_at':assessment['occurred_at'],'attempt_id':a['id'],'family':a['family'],'polarity':o['polarity'],'ref':f"{o['id']}:{o['revision']}"})
    patterns=[]
    for key,events in sorted(groups.items()):
        dim,label,scope,cohort=key
        events.sort(key=lambda e:(e['occurred_at'],e['assessment_id'],e['attempt_id']))
        state=episode_state(events)
        patterns.append({'id':stable_id(*key),'dimension':dim,'label':label,'scope':scope,'cohort':cohort,**state,'last_observed_at':events[-1]['occurred_at']})
    stats=[]
    for (scope,cohort),items in sorted(opportunities.items()):
        graded=[p for _,p,_ in items if p['correctness'] in ('correct','incorrect')]; correct=sum(p['correctness']=='correct' for p in graded)
        times=[t for _,p,t in items if t is not None and p['status']=='answered']
        stats.append({'scope':scope,'cohort':cohort,'opportunities':len(items),'attempted':sum(p['status']=='answered' for _,p,_ in items),'graded':len(graded),'correct':correct,'accuracy':round(correct/len(graded),4) if graded else None,'median_residence_seconds':median(times) if times else None,'family_count':len({a['family'] for a,_,_ in items})})
    return {'totals':totals,'patterns':patterns,'conceptual_mastery':stats,'problem_solving_approaches':[{'scope':s,'cohort':c,'label':l,'observed_attempts':len(ids),'representativeness':'selected sample only'} for (s,c,l),ids in sorted(methods.items())], 'error_patterns':[p for p in patterns if p['dimension']=='error_patterns'], 'time_management_patterns':[p for p in patterns if p['dimension']=='time_management'],'improvement_trends':[{'pattern_id':p['id'],'scope':p['scope'],'label':p['label'],'state':p['state'],'episode':p['episode']} for p in patterns if p['state'] in ('improving','resolved','reassessment_required')],'feedback_effectiveness':[]}

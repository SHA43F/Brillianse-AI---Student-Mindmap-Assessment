"""Descriptive assessment comparisons; never changes evidence eligibility or mastery."""
import json
from collections import defaultdict


def summarize_progress(records):
    groups=defaultdict(list)
    for assessment in records:
        buckets=defaultdict(list)
        for attempt in assessment['attempts']:
            payload=attempt['payload']
            if payload['correctness'] not in ('correct','incorrect'):
                continue
            key=(attempt['subject'],attempt.get('concept'),attempt['cohort'],
                 assessment['kind'],json.dumps(assessment['rules'],sort_keys=True))
            buckets[key].append(payload)
        for key,items in buckets.items():
            known=[p['residence_seconds'] for p in items if p['timing_quality']=='verified' and p['residence_seconds'] is not None]
            correct=sum(p['correctness']=='correct' for p in items)
            groups[key].append({'assessment_id':assessment['external_id'],
                'occurred_at':assessment['occurred_at'],'correct':correct,'graded':len(items),
                'accuracy':correct/len(items),
                'mean_residence_seconds':sum(known)/len(known) if len(known)==len(items) else None})
    for series in groups.values():
        series.sort(key=lambda item:(item['occurred_at'],item['assessment_id']))
    comparable=[(key,series) for key,series in groups.items() if len(series)>=2]
    if not comparable:
        return {'status':'insufficient','series':[],'evidence_level':'insufficient',
                'interpretation':'descriptive_only','message':'Add two comparable assessments to see a progress signal.'}
    key,series=max(comparable,key=lambda item:(item[1][-1]['occurred_at'],item[1][-1]['assessment_id'],len(item[1])))
    baseline,latest=series[-2:]
    delta=latest['accuracy']-baseline['accuracy']
    previous_time=baseline['mean_residence_seconds']; latest_time=latest['mean_residence_seconds']
    time_delta=latest_time-previous_time if previous_time is not None and latest_time is not None else None
    status='improving' if delta>0 or (delta==0 and time_delta is not None and time_delta<0) else 'declining' if delta<0 else 'steady'
    return {'status':status,'scope':key[1] or key[0],'subject':key[0],'cohort':key[2],
            'baseline':baseline,'latest':latest,'accuracy_delta':delta,
            'residence_delta_seconds':time_delta,'series':series[-5:],
            'evidence_level':'early' if len(series)==2 else 'descriptive',
            'interpretation':'descriptive_only','message':'Comparable assessment results; no causality or mastery claim.'}

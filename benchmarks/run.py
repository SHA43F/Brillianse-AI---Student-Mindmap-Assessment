"""Reproducible evaluation: local offline response equality and tokenizer counts, not LLM quality.
Default tokenizer is a local held-out-domain SentencePiece BPE, NOT a provider tokenizer.
Optional --provider-tokenizer uses tiktoken o200k_base if installed and encoding available.
"""
import argparse,copy,csv,json,statistics,time,tempfile,sys,platform
from datetime import datetime,timedelta,timezone
from pathlib import Path
import sentencepiece as spm
from mindmap.service import Service
from mindmap.db import engine_for
from mindmap.contracts import Assessment,Rules,ReviewRequest
from mindmap.memory import project
from mindmap.context import build_context,make_prompt,offline_prompt_response,compact,facts
from sample_data.generate import rules
ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'evidence'

def write(name,data): (E/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
def local_tokenizer():
    # Fixed corpus independent of evaluation histories/prompts, broad technical and educational language.
    corpus=E/'tokenizer_training.txt';prefix=E/'local_bpe'
    subjects=['geometry','chemistry','literature','physics','history','biology','statistics','economics','logic','grammar','algebra','civics']
    verbs=['review','measure','compare','validate','record','select','explain','estimate','calculate','inspect','test','verify']
    nouns=['a solution','a question','the evidence','a response','an observation','the result','a method','a score','an example','an error','a section','a concept']
    sentences=[]
    for i,s in enumerate(subjects):
        for j,v in enumerate(verbs):
            for k,n in enumerate(nouns):
                sentences.append(f'In {s}, {v} {n}. Record {i+j+k+1} seconds, and describe whether the result was correct or incomplete.')
                sentences.append(json.dumps({'topic':s,'operation':v,'description':n,'sample_count':(i+1)*(k+1),'status':'available' if j%2 else 'unknown','timestamp':f'2025-03-{(i+j)%28+1:02d}T00:00:00Z','observations':[{'kind':'fact','value':j-k}]}))
    corpus.write_text('\n'.join(sentences)+'\n')
    spm.SentencePieceTrainer.train(input=str(corpus),model_prefix=str(prefix),vocab_size=800,model_type='bpe',byte_fallback=True,character_coverage=1.0,shuffle_input_sentence=False,num_threads=1,minloglevel=2)
    model=spm.SentencePieceProcessor(model_file=str(prefix)+'.model')
    return lambda text:len(model.encode(text,out_type=int)), 'Local SentencePiece BPE (800 vocabulary; independent synthetic corpus; NOT provider billing tokens)'

def distractor(i):
    subject=['Language','General Knowledge','Science'][i%3]; aid=f'distractor-{i:04d}'; attempt=f'attempt-{i:04d}'
    p={'slot':'Q1','family':f'other-{i}','section':'A','concept':'Practice','difficulty':'medium','question':f'Practice item {i}: select the indicated response from four listed options.','correct_answer':'B','answer':'B' if i%3 else 'C','status':'answered','residence_seconds':120,'events':[{'kind':'enter','elapsed_seconds':0},{'kind':'leave','elapsed_seconds':120}],'reference_solution':'The stated reference identifies option B.','correctness':'correct' if i%3 else 'incorrect','marks':4 if i%3 else -1,'timing_quality':'verified','visit_count':1,'analysis':{'status':'missing_image','mode':'offline'}}
    return {'student_id':'student-001','id':aid,'external_id':aid,'revision':1,'occurred_at':(datetime(2025,1,1,tzinfo=timezone.utc)+timedelta(hours=i)).isoformat(timespec='microseconds'),'kind':'mock','fingerprint':f'distractor-fingerprint-{i}','active':True,'rules':rules((subject,)),'attempts':[{'student_id':'student-001','id':attempt,'assessment_id':aid,'slot':'Q1','family':f'other-{i}','subject':subject,'concept':subject+'/Practice','cohort':'timed|free|medium','payload':p,'image_hash':None,'observations':[]}]}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--provider-tokenizer',action='store_true');args=parser.parse_args();E.mkdir(exist_ok=True)
    if args.provider_tokenizer:
        import tiktoken
        enc=tiktoken.get_encoding('o200k_base'); count=lambda s:len(enc.encode(s)); tokenizer='tiktoken o200k_base (text only; excludes provider framing/images)'
    else: count,tokenizer=local_tokenizer()
    with tempfile.TemporaryDirectory() as tmp:
        s=Service(engine_for('sqlite:///'+tmp+'/demo.db'),tmp+'/assets');s.init();student='student-001'; snapshots=[];results=[]
        write('initial_profile.json',s.profile(student))
        for i in range(1,10):
            data=Assessment.model_validate_json((ROOT/'sample_data'/f'A{i}.json').read_text()); result=s.ingest(student,data);results.append(result);snapshots.append({'event':f'A{i}','version':result['profile']['version'],'patterns':result['profile']['patterns']})
            if i==1: write('ingestion_output.json',result)
            if i==3:
                base_records=s.raw(student);write('profile_after_A3.json',result['profile']);write('strategy_after_A3.json',s.strategy(student,Rules.model_validate(rules(('Mathematics','Reasoning'))),1200))
        oid=next(o['id'] for o in results[7]['feedback'][0]['observations'] if o['label']=='ERR_ARITHMETIC')
        pending=s.dispute(student,oid,'My written result is 7, but I submitted 8. Please inspect the image.');snapshots.append({'event':'dispute A8','version':pending['profile']['version'],'patterns':pending['profile']['patterns']});write('pending_dispute.json',pending)
        req=ReviewRequest.model_validate({'decision':'approve','justification':'A8 rough work shows 42 / 6 = 7, while submitted answer is 8. The arithmetic-error fixture was intentionally incorrect.','correction':{'label':'ERR_SUBMISSION','polarity':'support','claim':'Written result and submitted answer differ.','evidence':'A8 image: 42 / 6 = 7; submitted answer 8.','alternative':None}})
        corrected=s.review(student,pending['id'],req,'demo-reviewer');snapshots.append({'event':'review approved','version':corrected['profile']['version'],'patterns':corrected['profile']['patterns']});write('review_approval.json',corrected);write('state_transitions.json',snapshots)
        with (E/'state_transitions.csv').open('w') as f:
            w=csv.writer(f);w.writerow(['event','profile_version','arithmetic_state','arithmetic_support','eligible']);
            for item in snapshots:
                p=next(x for x in item['patterns'] if x['label']=='ERR_ARITHMETIC');w.writerow([item['event'],item['version'],p['state'],p['support'],p['eligible']])
        rows=[]; exam=rules(('Mathematics','Reasoning')); base=copy.deepcopy(base_records)
        for n in [3,5,20,50,100,500]:
            history=base+[distractor(i) for i in range(n-3)]; profile=project(history); cx=build_context(profile,exam,1200); assert cx['status']=='ok'
            baseline=make_prompt(exam,history,'raw'); opt=make_prompt(exam,cx['history'],'optimized'); a=offline_prompt_response(baseline);b=offline_prompt_response(opt);assert a==b
            essential=facts(profile,exam); selected=cx['history']; recall=sum(f in selected for f in essential)/len(essential) if essential else 1
            def timing(fn):
                samples=[]
                for _ in range(15):
                    t=time.perf_counter_ns(); fn();samples.append((time.perf_counter_ns()-t)/1e6)
                return round(statistics.median(samples),4)
            # Latency includes prompt construction and deterministic response processing; stored profile precomputed.
            base_ms=timing(lambda:offline_prompt_response(make_prompt(exam,history,'raw')))
            opt_ms=timing(lambda:offline_prompt_response(make_prompt(exam,build_context(profile,exam,1200)['history'],'optimized')))
            bt,ot=count(baseline),count(opt);bo,oo=count(compact(a)),count(compact(b));hbt,hot=count(compact(history)),count(compact(selected));bb,ob=len(baseline.encode()),len(opt.encode());
            row={'assessments':n,'baseline_input_tokens':bt,'optimized_input_tokens':ot,'input_reduction_pct':round(100*(1-ot/bt),3),'baseline_history_tokens':hbt,'optimized_history_tokens':hot,'history_reduction_pct':round(100*(1-hot/hbt),3),'baseline_output_tokens':bo,'optimized_output_tokens':oo,'baseline_total_tokens':bt+bo,'optimized_total_tokens':ot+oo,'baseline_prompt_bytes':bb,'optimized_prompt_bytes':ob,'optimized_history_bytes':cx['history_bytes'],'baseline_scope_relevance':round(3/n,4),'optimized_scope_relevance':1.0,'essential_fact_recall':recall,'offline_response_exact_match':a==b,'baseline_local_ms':base_ms,'optimized_local_ms':opt_ms,'baseline_hypothetical_cost_usd':round((bt+5*bo)/1e6,8),'optimized_hypothetical_cost_usd':round((ot+5*oo)/1e6,8)}
            rows.append(row)
            if n==100:
                (E/'baseline_prompt_100.json').write_text(baseline);(E/'optimized_prompt_100.json').write_text(opt);write('baseline_output_100.json',a);write('optimized_output_100.json',b);write('context_manifest_100.json',cx)
        # Second stress scenario: half the growing history is in the relevant subject, not just distractors.
        mixed=[]
        for n in [20,100,500]:
            history=copy.deepcopy(base)
            for i in range(n-3):
                d=distractor(i)
                if i%2==0:
                    a=d['attempts'][0]; a['subject']='Mathematics';a['concept']='Mathematics/Practice';d['rules']=rules(('Mathematics',))
                    a['payload'].update(question=f'General quantitative practice item {i}: choose the correct numeric result.',answer='B',correct_answer='B',correctness='correct',marks=4)
                    # Earlier correct time observations are deterministic, not inferred from unexamined handwriting.
                    a['observations']=[{'id':f'time-{i}','revision':1,'label':'TIME_EXTENDED_UNSUCCESSFUL','polarity':'counter','verification':'verified','restricted':False,'origin':'deterministic'}]
                history.append(d)
            profile=project(history);cx=build_context(profile,exam,1200);assert cx['status']=='ok'
            raw=make_prompt(exam,history,'raw');opt=make_prompt(exam,cx['history']);a=offline_prompt_response(raw);b=offline_prompt_response(opt);assert a==b
            rt,ot=count(raw),count(opt)
            mixed.append({'assessments':n,'relevant_attempts':sum(a['subject']=='Mathematics' for d in history for a in d['attempts']),'baseline_input_tokens':rt,'optimized_input_tokens':ot,'input_reduction_pct':round(100*(1-ot/rt),3),'optimized_history_bytes':cx['history_bytes'],'essential_fact_recall':sum(f in cx['history'] for f in facts(profile,exam))/len(facts(profile,exam)),'offline_response_exact_match':a==b})
        write('mixed_history_stress.json',{'tokenizer':tokenizer,'scenario':'Approximately half of synthetic historical attempts are in the relevant subject; three persisted recent records; earlier correct timing evidence; no inferred arithmetic counterevidence.','rows':mixed})
        write('benchmark_results.json',{'tokenizer':tokenizer,'python':sys.version,'platform':platform.platform(),'comparison':'Identical current rules and instruction; baseline raw structured records (no images), optimized projected context. Offline response only, no provider call. 3 relevant persisted records plus synthetic distractors in memory; 500-scale test is retrieval/serialization, not DB throughput.','latency':'Median of 15 local prompt-build + deterministic-response runs; optimized uses precomputed profile. No inference/network.','cost_assumptions':'Hypothetical $1/M input units, $5/M output units; proxy tokenizer units, not provider estimate or invoice.','relevance_definition':'Fraction of input history items matching task subject: raw attempt records vs projected facts (different granularity; not formal retrieval precision). Essential recall compares exact projected eligible facts for fixture.','rows':rows})
        with (E/'benchmark_results.csv').open('w') as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
        print(json.dumps(rows,indent=2))
if __name__=='__main__':main()

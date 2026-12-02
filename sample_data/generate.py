"""Generate synthetic, typeset handwriting-like rough work; not real student handwriting."""
import base64,io,json,random
from pathlib import Path
from datetime import datetime,timedelta,timezone
from PIL import Image,ImageDraw,ImageFont
from mindmap.ai import fixture_key
from mindmap.contracts import Assessment
from mindmap.service import normalize
ROOT=Path(__file__).parent

def rules(subjects=('Mathematics',),duration=1200,navigation='free'):
    return {'duration_seconds':duration,'navigation':navigation,'correct_marks':4,'wrong_marks':-1,'sections':[{'key':chr(65+i),'subject':s,'limit_seconds':None} for i,s in enumerate(subjects)]}

def picture(lines,seed):
    # Synthetic pen-like presentation; exact rendered pixels are bound to fixture observations.
    im=Image.new('RGB',(760,340),'#fcfaf1'); d=ImageDraw.Draw(im); rng=random.Random(seed)
    for y in range(50,340,40): d.line((12,y,745,y),fill='#d8e2ed',width=1)
    d.line((44,8,44,332),fill='#e4b8b8',width=2)
    try: font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf',28)
    except OSError: font=ImageFont.load_default(size=26)
    for i,line in enumerate(lines): d.text((63+rng.randint(-3,3),17+i*40+rng.randint(-2,2)),line,font=font,fill='#183b72')
    f=io.BytesIO(); im.save(f,format='PNG'); return f.getvalue()

def sample(i,correct=False,subject='Mathematics',include_image=True,external=None,family=None):
    # Distinct algebraic task structures, each ending in an independently checkable division.
    # A8 deliberately contains a fixture misdiagnosis: the written division is correct, submitted answer is not.
    examples={
      1:('quadratic-root','Solve x^2 - 6x + 8 = 0; submit the larger root.',['D = 36 - 32 = 4','x = (6 +/- 2) / 2'],8,2,4,'Factor as (x - 2)(x - 4); larger root is 4.','METHOD_FORMULA'),
      2:('linear-isolation','Solve 3x + 7 = 22.',['3x = 22 - 7','3x = 15'],15,3,5,'Subtract 7, then divide by 3.','METHOD_ISOLATION'),
      3:('linear-coefficient','If 4a - 2a = 18, find a.',['(4 - 2)a = 18','2a = 18'],18,2,9,'Combine like terms and divide by 2.','METHOD_ISOLATION'),
      4:('linear-system','Given x + y = 17 and y = 2x + 2, find x.',['x + (2x + 2) = 17','3x = 15'],15,3,5,'Substitute for y and isolate x.','METHOD_SUBSTITUTION'),
      5:('proportion','Find x if x/6 = 7/3.',['3x = 42'],42,3,14,'Cross-multiply and divide by 3.','METHOD_CROSS_MULTIPLY'),
      6:('inverse-function','If f(x) = 5x - 4, find x when f(x) = 31.',['5x - 4 = 31','5x = 35'],35,5,7,'Add 4, then divide by 5.','METHOD_ISOLATION'),
      7:('vertex-coordinate','Find the x-coordinate of the vertex of y = 2x^2 - 20x + 9.',['x = -b / (2a)','x = 20 / 4'],20,4,5,'Use -b/(2a).','METHOD_FORMULA'),
      8:('root-product','The product of two roots is 42 and one root is 6. Find the other root.',['6r = 42'],42,6,7,'Divide the product by the known root.','METHOD_ISOLATION'),
      9:('rational-equation','Solve (2x + 1)/3 = 7.',['2x + 1 = 21','2x = 20'],20,2,10,'Multiply by 3, subtract 1, divide by 2.','METHOD_ISOLATION')}
    family_key,question,steps,numerator,denominator,expected,solution,method=examples.get(i,examples[1])
    answer=str(expected if correct else expected+1)
    written=expected if correct or i==8 else expected+1
    final=f'{numerator} / {denominator} = {written}'
    im=picture([f'Q{i}: '+family_key.replace('-', ' '),*steps,final,'Written answer: '+str(written)],i) if include_image else None
    attempt={'slot':'Q1','family':family or family_key,'section':'A','concept':'Algebra','difficulty':'medium','question':question,'correct_answer':str(expected),'answer':answer,'status':'answered','residence_seconds':120 if correct else 360,'events':[{'kind':'enter','elapsed_seconds':0},{'kind':'leave','elapsed_seconds':120 if correct else 360}], 'reference_solution':solution, 'image_b64':base64.b64encode(im).decode() if im else None}
    data={'external_id':external or f'A{i}','occurred_at':(datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat(),'kind':'mock','rules':rules((subject,)),'attempts':[attempt]}
    claims=[{'label':'ERR_ARITHMETIC','polarity':'counter' if correct else 'support','claim':'Correct final division.' if correct else 'Incorrect final division; approach is correct.','evidence':f'{numerator} / {denominator} = {answer}' if i==8 else final,'alternative':None},{'label':method,'polarity':'support','claim':'A solving method is demonstrated.','evidence':steps[0],'alternative':solution}]
    if i==2:
        data['attempts'].extend(early_improvement_attempts())
    return data,im,claims

def early_improvement_attempts():
    """Four scored follow-ups; no rough-work claims are invented."""
    return [{'slot': 'Q2', 'family': 'addition-equation', 'section': 'A', 'concept': 'Algebra', 'difficulty': 'medium', 'question': 'Solve x + 8 = 19.', 'correct_answer': '11', 'answer': '11', 'status': 'answered', 'residence_seconds': 120, 'events': [{'kind': 'enter', 'elapsed_seconds': 360}, {'kind': 'leave', 'elapsed_seconds': 480}], 'reference_solution': 'Subtract 8 from each side.', 'image_b64': None}, {'slot': 'Q3', 'family': 'subtraction-equation', 'section': 'A', 'concept': 'Algebra', 'difficulty': 'medium', 'question': 'Solve x - 6 = 9.', 'correct_answer': '15', 'answer': '15', 'status': 'answered', 'residence_seconds': 120, 'events': [{'kind': 'enter', 'elapsed_seconds': 480}, {'kind': 'leave', 'elapsed_seconds': 600}], 'reference_solution': 'Add 6 to each side.', 'image_b64': None}, {'slot': 'Q4', 'family': 'multiplication-equation', 'section': 'A', 'concept': 'Algebra', 'difficulty': 'medium', 'question': 'Solve 4x = 28.', 'correct_answer': '7', 'answer': '7', 'status': 'answered', 'residence_seconds': 120, 'events': [{'kind': 'enter', 'elapsed_seconds': 600}, {'kind': 'leave', 'elapsed_seconds': 720}], 'reference_solution': 'Divide both sides by 4.', 'image_b64': None}, {'slot': 'Q5', 'family': 'division-equation', 'section': 'A', 'concept': 'Algebra', 'difficulty': 'medium', 'question': 'Solve x/3 = 6.', 'correct_answer': '18', 'answer': '18', 'status': 'answered', 'residence_seconds': 120, 'events': [{'kind': 'enter', 'elapsed_seconds': 720}, {'kind': 'leave', 'elapsed_seconds': 840}], 'reference_solution': 'Multiply both sides by 3.', 'image_b64': None}]

def main():
    fixtures={}; (ROOT/'images').mkdir(exist_ok=True)
    for i in range(1,10):
        data,img,claims=sample(i,correct=4<=i<=6)
        (ROOT/f'A{i}.json').write_text(json.dumps(data,indent=2)); (ROOT/'images'/f'A{i}.png').write_bytes(img)
        model=Assessment.model_validate(data); p=normalize(model.attempts[0],model.rules)
        fixtures[fixture_key(p,img)]=claims
    (ROOT/'fixtures.json').write_text(json.dumps(fixtures,indent=2))
    (ROOT/'strategy.json').write_text(json.dumps({'rules':rules(('Mathematics','Reasoning')),'historical_budget':1200},indent=2))
if __name__=='__main__': main()

"""One synchronous classification. No customer data in application logs."""
import json, os, time, re
import boto3
from botocore.config import Config

labels = ['TRACK','CHANGE','DAMAGE','CUSTOMS','BILLING','RETURN','REVIEW']
policy = """Classify this parcel ticket. TRACK: location or arrival. CHANGE: change address or day.
DAMAGE: damaged item. CUSTOMS: import duties or customs. BILLING: charge error.
RETURN: send an item back. REVIEW: ambiguous request or multiple distinct issues requiring different teams.
Choose the current request, ignore resolved issues. Reply only with a JSON object
{"label":"one label","quote":"short exact supporting substring from the ticket"}."""


def assess(text, prediction):
    # Heuristic points, not the model's probability. Never reads the reference label.
    label, quote = prediction.get('label'), prediction.get('quote')
    if label not in labels or not isinstance(quote, str) or not quote.strip():
        return 0, ['invalid shape']
    reasons = []
    if quote not in text:
        reasons.append('unverified quote')
    if re.search(r'\b(and|also|but|instead|however)\b', text, re.I):
        reasons.append('compound wording')
    if len(text.split()) > 12:
        reasons.append('long ticket')
    if label == 'REVIEW':
        reasons.append('review requested')
    return max(0, 100 - 15*len(reasons)), reasons


def predict(runtime, model, text):
    start = time.monotonic()
    r = runtime.converse(modelId='amazon.nova-'+model+'-v1:0',
        system=[{'text':policy}], messages=[{'role':'user','content':[{'text':text}]}],
        inferenceConfig={'temperature':0,'maxTokens':90})
    raw = r['output']['message']['content'][0]['text']
    try:
        obj = json.loads(raw[raw.index('{'):raw.rindex('}')+1])
        if not isinstance(obj,dict):
            obj = {}
    except ValueError:
        obj = {}
    score, reasons = assess(text,obj)
    return dict(model=model, label=obj.get('label') if score else 'INVALID',
                quote=str(obj.get('quote',''))[:180], score=score, reasons=reasons,
                ms=round(1000*(time.monotonic()-start)),
                input=r['usage']['inputTokens'],output=r['usage']['outputTokens'])


def handler(event, context):
    t = time.monotonic()
    try:
        body = json.loads(event.get('body') or '{}')
        text, mode = body['text'],body['mode']
        if not isinstance(text,str) or not 1 <= len(text.strip()) <= 300 or mode not in ['micro','pro','cascade']:
            raise ValueError()
    except (TypeError,KeyError,ValueError):
        return dict(statusCode=400,body='Invalid ticket or strategy')
    ac = boto3.client('appconfigdata')
    token = ac.start_configuration_session(ApplicationIdentifier=os.environ['APP'],
        EnvironmentIdentifier=os.environ['ENV'],ConfigurationProfileIdentifier=os.environ['PROFILE'])
    cfg = ac.get_latest_configuration(ConfigurationToken=token['InitialConfigurationToken'])
    threshold = json.load(cfg['Configuration'])['threshold']
    if threshold not in [60,80,95]:
        raise ValueError('Invalid threshold')
    runtime = boto3.client('bedrock-runtime',config=Config(retries={'total_max_attempts':1},read_timeout=11,connect_timeout=1))
    steps = [predict(runtime,'pro' if mode=='pro' else 'micro',text)]
    if mode == 'cascade' and steps[0]['score'] < threshold:
        steps.append(predict(runtime,'pro',text))
    record = dict(id=context.aws_request_id,mode=mode,threshold=threshold,
                  score=steps[0]['score'],calls=len(steps),final=steps[-1]['label'],
                  ms=round(1000*(time.monotonic()-t)),steps=[{k:v for k,v in s.items() if k!='quote'} for s in steps])
    boto3.resource('dynamodb').Table(os.environ['TABLE']).put_item(Item=record)
    print(json.dumps({k:v for k,v in record.items() if k!='steps'}))
    return dict(statusCode=200,body=json.dumps(dict(record,steps=steps)))

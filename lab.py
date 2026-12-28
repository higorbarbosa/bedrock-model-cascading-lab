import sys, json, time, uuid, math, pathlib, urllib.request, urllib.error, statistics
sys.path.insert(0,'code')
from stack import template
import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

s=boto3.Session(region_name='us-east-1')
cf=s.client('cloudformation')
ac=s.client('appconfig')
state=pathlib.Path('run.json')
d=json.loads(state.read_text()) if state.exists() else {}
cmd=sys.argv[1]

def save():
    state.write_text(json.dumps(d))

def configure(n):
    assert n in [60,80,95]
    ids=dict(ApplicationId=d['app'],ConfigurationProfileId=d['profile'])
    v=ac.create_hosted_configuration_version(**ids,ContentType='application/json',Content=json.dumps(dict(threshold=n)).encode())['VersionNumber']
    dep=ac.start_deployment(**ids,EnvironmentId=d['env'],DeploymentStrategyId=d['strategy'],ConfigurationVersion=str(v))
    for _ in range(90):
        status=ac.get_deployment(ApplicationId=d['app'],EnvironmentId=d['env'],DeploymentNumber=dep['DeploymentNumber'])['State']
        if status=='COMPLETE':
            d['threshold']=n
            save()
            print('AWS AppConfig  |  version',v,' |  threshold',n,' | ',status)
            return
        time.sleep(2)
    raise RuntimeError(status)

if cmd=='deploy':
    if d: sys.exit('Existing run.json. Inspect the stack first.')
    name='parcelmind-'+uuid.uuid4().hex[:8]
    body=template(name)
    cf.validate_template(TemplateBody=body)
    d=dict(name=name,rows=[])
    d['id']=cf.create_stack(StackName=name,TemplateBody=body,Capabilities=['CAPABILITY_IAM'],Tags=[dict(Key='Lab',Value='ParcelMind')])['StackId']
    save()
    print(name,' |  creating stack in us-east-1',flush=True)
    cf.get_waiter('stack_create_complete').wait(StackName=d['id'],WaiterConfig=dict(Delay=5,MaxAttempts=100))
    stack=cf.describe_stacks(StackName=d['id'])['Stacks'][0]
    d.update({o['OutputKey']:o['OutputValue'] for o in stack['Outputs']})
    save()
    print(stack['StackStatus'],' |  API',d['api'],' |  dashboard',name)
    configure(80)
elif cmd=='cleanup':
    stack=cf.describe_stacks(StackName=d['id'])['Stacks'][0]
    assert stack['StackName']==d['name'] and d['name'].startswith('parcelmind-') and dict(Key='Lab',Value='ParcelMind') in stack['Tags']
    cf.delete_stack(StackName=d['id'])
    cf.get_waiter('stack_delete_complete').wait(StackName=d['id'],WaiterConfig=dict(Delay=5,MaxAttempts=120))
    print(d['name'],cf.describe_stacks(StackName=d['id'])['Stacks'][0]['StackStatus'])
    state.unlink()
elif cmd=='resources':
    for r in cf.list_stack_resources(StackName=d['id'])['StackResourceSummaries']:
        print('%-15s %-42s %s'%(r['LogicalResourceId'],r['ResourceType'],r['ResourceStatus']))
elif cmd=='set':
    configure(int(sys.argv[2]))

def request(mode,text,signed=True):
    url='https://'+d['api']+'.execute-api.us-east-1.amazonaws.com/classify'
    body=json.dumps(dict(mode=mode,text=text)).encode()
    req=AWSRequest(method='POST',url=url,data=body,headers={'Content-Type':'application/json'})
    if signed:
        SigV4Auth(s.get_credentials().get_frozen_credentials(),'execute-api','us-east-1').add_auth(req)
    t=time.monotonic()
    with urllib.request.urlopen(urllib.request.Request(url,body,dict(req.headers)),timeout=35) as response:
        row=json.load(response)
    row['elapsed']=round(1000*(time.monotonic()-t))
    row['usd']=sum((a['input']*p+a['output']*q)/1e6 for a in row['steps']
                   for p,q in [(.035,.14) if a['model']=='micro' else (.8,3.2)])
    return row

tickets=[line.split('\t') for line in pathlib.Path('tickets.tsv').read_text().splitlines()]
if cmd=='check':
    for signed,text,status in [(False,'Track my parcel',403),(True,' ',400)]:
        try:
            request('micro',text,signed)
            raise AssertionError('unexpected success')
        except urllib.error.HTTPError as e:
            print('Signed' if signed else 'Unsigned',e.code)
            assert e.code==status
    print('Authentication and input checks passed.')
elif cmd=='run':
    for n in [80,60,95]:
        modes=['micro','pro','cascade'] if n==80 else ['cascade']
        pending=[(i,m) for i in range(len(tickets)) for m in modes[i%len(modes):]+modes[:i%len(modes)]
                 if not any((r['case'],r['mode'],r['threshold'])==(i+1,m,n) for r in d['rows'])]
        if not pending: continue
        if d['threshold']!=n: configure(n)
        for i,m in pending:
            gold,text=tickets[i]
            row=request(m,text)
            assert row['threshold']==n
            row.update(case=i+1,gold=gold,text=text,ok=row['final']==gold)
            d['rows'].append(row)
            save()
            print('%02d  %-8s %2d  %3d pts  %d call(s)  %-9s  %5d ms  $%.8f  %s'%(
                i+1,m,n,row['score'],row['calls'],row['final'],row['elapsed'],row['usd'],'OK' if row['ok'] else 'MISS'),flush=True)
            time.sleep(.55)

if cmd in ['run','report']:
    print('Policy        N   Correct   Pro escalations    Mean ms    p95 ms    USD/1k')
    for m,n in [('micro',80),('pro',80),('cascade',60),('cascade',80),('cascade',95)]:
        rows=[r for r in d['rows'] if r['mode']==m and r['threshold']==n]
        if not rows: continue
        a=sorted(r['elapsed'] for r in rows)
        print('%-12s %2d   %2d        %2d                 %4d       %4d      %.5f'%(
            m+(str(n) if m=='cascade' else ''),len(a),sum(r['ok'] for r in rows),sum(r['calls']==2 for r in rows),
            round(statistics.mean(a)),a[math.ceil(.95*len(a))-1],1000*statistics.mean(r['usd'] for r in rows)))
    pathlib.Path('results.json').write_text(json.dumps(d['rows']))
    if pathlib.Path('viewer.html').exists():
        pathlib.Path('parcelmind.html').write_text(pathlib.Path('viewer.html').read_text().replace('DATA_HERE',json.dumps(d['rows']).replace('<',r'\u003c')))
elif cmd=='records':
    rows=s.resource('dynamodb').Table(d['name']).scan(ConsistentRead=True)['Items']
    print(len(rows),'records |',sum(r['calls'] for r in rows),'model calls')
    for r in sorted(rows,key=lambda r:r['id'])[:10]:
        print(r['id'],r['mode'],r['threshold'],r['score'],r['final'],r['calls'])
elif cmd=='serve':
    from http.server import BaseHTTPRequestHandler, HTTPServer
    if len(d.get('rows',[])) != 60:
        sys.exit('Run the full benchmark first in this directory.')
    host='127.0.0.1:8741'
    class Local(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!='/' or self.headers.get('Host')!=host:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('X-Frame-Options','DENY')
            self.end_headers()
            self.wfile.write(pathlib.Path('parcelmind.html').read_bytes())

        def do_POST(self):
            if (self.path!='/ask' or self.headers.get('Host')!=host or
                self.headers.get('Origin')!='http://'+host or self.headers.get('Content-Type')!='application/json'):
                return self.send_error(403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 1<=n<=4096: raise ValueError()
                fields=json.loads(self.rfile.read(n))
                if fields['mode'] not in ['micro','pro','cascade']:raise ValueError()
                result=request(fields['mode'],fields['text'])
            except Exception as error:
                print(type(error).__name__)
                return self.send_error(502)
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())
    print('Local only: http://'+host+'/   Stop with Ctrl+C')
    HTTPServer(('127.0.0.1',8741),Local).serve_forever()

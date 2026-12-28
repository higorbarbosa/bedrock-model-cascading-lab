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

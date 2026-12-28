import json, pathlib
R = {}
def add(name,kind,**props):
    R[name] = dict(Type='AWS::'+kind,Properties=props)
    return {'Ref':name}
def arn(key):
    return {'Fn::GetAtt':[key,'Arn']}
def sub(text):
    return {'Fn::Sub':text}
def allow(actions, resources):
    return dict(Effect='Allow',Action=actions.split(),Resource=resources)
def role(name,svc,statements):
    add(name,'IAM::Role',AssumeRolePolicyDocument=dict(Version='2012-10-17',Statement=[
        dict(Effect='Allow',Action='sts:AssumeRole',Principal=dict(Service=svc+'.amazonaws.com'))]),
        Policies=[dict(PolicyName='Lab',PolicyDocument=dict(Version='2012-10-17',Statement=statements))])
    return arn(name)

def template(name):
    R.clear()
    table=add('History','DynamoDB::Table',TableName=name,BillingMode='PAY_PER_REQUEST',
              AttributeDefinitions=[dict(AttributeName='id',AttributeType='S')],
              KeySchema=[dict(AttributeName='id',KeyType='HASH')])
    app=add('App','AppConfig::Application',Name=name)
    env=add('Env','AppConfig::Environment',Name='lab',ApplicationId=app)
    profile=add('Profile','AppConfig::ConfigurationProfile',ApplicationId=app,Name='gate',LocationUri='hosted',Type='AWS.Freeform')
    strategy=add('Instant','AppConfig::DeploymentStrategy',Name=name,GrowthFactor=100,
                 DeploymentDurationInMinutes=0,FinalBakeTimeInMinutes=0,ReplicateTo='NONE')
    group='/aws/lambda/'+name
    add('Logs','Logs::LogGroup',LogGroupName=group,RetentionInDays=1)
    runner=role('Runner','lambda',[
        allow('logs:CreateLogStream logs:PutLogEvents',arn('Logs')),
        allow('dynamodb:PutItem',arn('History')),
        allow('appconfig:StartConfigurationSession appconfig:GetLatestConfiguration',
              sub('arn:aws:appconfig:us-east-1:${AWS::AccountId}:application/${App}/environment/${Env}/configuration/${Profile}')),
        allow('bedrock:InvokeModel',[f'arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-{k}-v1:0' for k in ['micro','pro']])])
    add('Worker','Lambda::Function',FunctionName=name,Runtime='python3.13',Handler='index.handler',
        MemorySize=512,Timeout=28,Role=runner,Environment=dict(Variables=dict(TABLE=table,APP=app,ENV=env,
        PROFILE=profile)),Code=dict(ZipFile=pathlib.Path('code/worker.py').read_text()))
    add('Board','CloudWatch::Dashboard',DashboardName=name,DashboardBody=json.dumps(dict(widgets=[
        dict(type='log',x=0,y=i*7,width=24,height=7,properties=dict(region='us-east-1',view='table',title=title,
        query="SOURCE '"+group+"' | filter ispresent(mode) | "+query)) for i,(title,query) in enumerate([
        ('Latency and model calls','stats count(*) as requests, avg(ms) as meanMs, pct(ms,95) as p95Ms, sum(calls) as invocations by mode, threshold'),
        ('Recent decisions','fields @timestamp, mode, threshold, score, final, calls, ms, id | sort @timestamp desc | limit 40')])])))
    api=add('Api','ApiGatewayV2::Api',Name=name,ProtocolType='HTTP')
    integ=add('Integration','ApiGatewayV2::Integration',ApiId=api,IntegrationType='AWS_PROXY',
              IntegrationUri=arn('Worker'),PayloadFormatVersion='2.0')
    add('Route','ApiGatewayV2::Route',ApiId=api,AuthorizationType='AWS_IAM',RouteKey='POST /classify',
        Target=sub('integrations/${Integration}'))
    add('Stage','ApiGatewayV2::Stage',ApiId=api,StageName='$default',AutoDeploy=True,DefaultRouteSettings=dict(ThrottlingRateLimit=2,ThrottlingBurstLimit=3))
    add('Permission','Lambda::Permission',FunctionName=arn('Worker'),Action='lambda:InvokeFunction',
        Principal='apigateway.amazonaws.com',SourceArn=sub('arn:aws:execute-api:us-east-1:${AWS::AccountId}:${Api}/*/POST/classify'))
    return json.dumps(dict(Resources=R,Outputs={k:dict(Value=v) for k,v in
        dict(app=app,env=env,profile=profile,strategy=strategy,api=api).items()}))

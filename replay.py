"""Build a self-contained report without dependencies or AWS credentials."""
from pathlib import Path
import json
rows=json.loads(Path('sample.json').read_text())
assert len(rows)==60
for r in rows:
    assert r['ok']==(r['final']==r['gold'])
    assert r['calls']==len(r['steps'])==1+int(r['mode']=='cascade' and r['score']<r['threshold'])
    assert r['steps'][-1]['label']==r['final']
    assert r['steps'][0]['model']==('pro' if r['mode']=='pro' else 'micro')
    if r['calls']==2: assert r['steps'][1]['model']=='pro'
    assert r['usd']==sum((a['input']*p+a['output']*q)/1e6 for a in r['steps']
                         for p,q in [(.035,.14) if a['model']=='micro' else (.8,3.2)])
assert len(set((r['mode'],r['threshold'],r['case']) for r in rows))==60
Path('replay.html').write_text(Path('viewer.html').read_text().replace('DATA_HERE',json.dumps(rows).replace('<',r'\u003c')))
print(len(rows),'requests,',sum(r['calls'] for r in rows),'model calls. Open replay.html')

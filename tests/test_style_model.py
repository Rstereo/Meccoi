import tempfile,json,core,adapters,threading
from pathlib import Path
with tempfile.TemporaryDirectory() as td:
 core.ROOT=Path(td).resolve()
 for kind in ['MV','MZ']:
  g=core.ROOT/kind
  if kind=='MV':g=g/'www'
  (g/'js').mkdir(parents=True);(g/'data').mkdir()
  (g/'js'/('rpg_core.js' if kind=='MV' else 'rmmz_core.js')).touch()
  (g/'data/System.json').write_bytes(b'{}')
  f=g/'data/Map001.json'
  line=r'Welcome back, \N[1]!' if kind=='MV' else r'\C[2]The door is locked.\C[0]'
  choices=['Leave','Use the key','Enter the inn'] if kind=='MV' else ['Use the key','Turn back']
  rows=[dict(code=i,indent=0,parameters=x) for i,x in [(401,[line]),(102,[choices,-1,0,2,0]),(402,[0,choices[0]]),(402,[1,choices[1]])]]
  if len(choices)>2:rows.append(dict(code=402,indent=0,parameters=[2,choices[2]]))
  src=json.dumps(dict(events=[None,dict(pages=[dict(list=rows)])])).encode()
  f.write_bytes(src)
  p=adapters.open_game(g)
  p.translate('使用自然、简洁的角色扮演游戏用语。','',threading.Event(),lambda *args:None)
  print(kind,p.d,flush=True)
  assert p.d['Use the key']=='使用钥匙'
  if kind=='MV':assert p.d['Enter the inn']=='进入客栈' and p.d['Leave']=='离开'
  p.install()
  out=json.loads(f.read_bytes())['events'][1]['pages'][0]['list']
  print('complete',len(p.d)==1+len(choices),'tags',core.TAG.findall(out[0]['parameters'][0])==core.TAG.findall(line),'choice',all(out[i+2]['parameters'][1]==out[1]['parameters'][0][i] for i in range(len(choices))))
  p.uninstall()
  print('restored',f.read_bytes()==src,flush=True)

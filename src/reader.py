import pickle,struct,zlib,io,re,ast,pathlib,pickletools
from pathlib import Path
class Node:
 def __new__(cls,*args,**kw):
  obj=object.__new__(cls);obj.args=args;nodes.append(obj);return obj
 def __init__(self,*a,**kw):pass
 def __setstate__(self,s):
  for i in (s if type(s)==tuple else [s]):
   if isinstance(i,dict):vars(self).update(i)
 def __setitem__(self,k,v):pass
 def append(self,x):pass
 def extend(self,x):pass
classes={}
class Reader(pickle.Unpickler):
 def find_class(self,m,n):
  if n in ('list','RevertableList'):return list
  if n in ('dict','RevertableDict'):return dict
  if n=='set':return set
  if (m,n)==('_codecs','encode'):return latin
  if n not in classes:classes[n]=type(n,(Node,),{})
  return classes[n]
def latin(s,codec):
 if codec!='latin1':raise ValueError('Unexpected encoding')
 return s.encode('latin1')
def unpack(b):
 global nodes
 nodes=[]
 z=zlib.decompressobj()
 data=z.decompress(b,128<<20)
 if not z.eof:raise ValueError('数据超长或损坏')
 for op,arg,pos in pickletools.genops(data):
  if op.name in ('EXT1','EXT2','EXT4','PERSID','BINPERSID'):raise ValueError('不支持的脚本格式')
 return Reader(io.BytesIO(data),encoding='utf8',errors='replace').load()
def archive(path):
 with path.open('rb') as f:
  h=f.readline(80).split()
  if not h or h[0] not in (b'RPA-3.0',b'RPA-2.0'):raise ValueError('仅支持标准 RPA 2/3')
  key=int(h[2],16) if len(h)>2 else 0
  f.seek(int(h[1],16));idx=unpack(f.read(32<<20))
  for name,entries in idx.items():
   if not name.lower().endswith(('.rpyc','.rpy')):continue
   buf=bytearray()
   for entry in entries:
    off,n=entry[0]^key,entry[1]^key
    if n>48<<20 or n<0:raise ValueError('异常脚本大小')
    prefix=entry[2] if len(entry)>2 else b''
    if isinstance(prefix,str):prefix=prefix.encode('latin1')
    f.seek(off);buf.extend(prefix);buf.extend(f.read(n))
   yield name,bytes(buf)
def literal(s):
 try:
  x=ast.literal_eval(s)
  if type(x)==str:return x
 except (SyntaxError,ValueError,TypeError):pass
def labeled(s,roles,kind):
 if roles is not None and type(s)==str and (kind=='dialogue' or s not in roles):roles[s]=kind
 return s

def compiled(raw,tl,roles=None):
 if raw.startswith(b'RENPY RPC2'):
  _,i,n=struct.unpack_from('<III',raw,10);raw=raw[i:i+n]
 unpack(raw)
 for obj in sorted(nodes,key=lambda x:getattr(x,'linenumber',0) or 0):
  kind=type(obj).__name__
  if kind=='TranslateString':yield getattr(obj,'old',None)
  if tl:continue
  if kind=='Say':yield labeled(getattr(obj,'what',None),roles,'dialogue')
  if kind=='Menu':
   for item in getattr(obj,'items',[]):yield labeled(item[0],roles,'choice' if len(item)>2 and item[2] is not None else 'dialogue')
  if kind=='Show':
   spec=getattr(obj,'imspec',None)
   if spec and len(spec[0])>1 and spec[0][0]=='text':yield literal(spec[0][1])
  if kind=='PyExpr' and obj.args and isinstance(obj.args[0],str):
   expr=obj.args[0].strip()
   if expr.startswith(('_(','__(')):yield literal(expr[expr.index('(')+1:-1])
   elif expr.startswith(('"',"'")) and ' ' in expr:yield literal(expr)
def source(raw,tl,roles=None):
 for s in raw.decode('utf-8-sig').splitlines():
  s=s.strip()
  if tl and not s.startswith('old '):continue
  if re.match(r'^(?:scene|image|play|queue|show |define|default|voice|style|add |sound|music|label|jump|call|use|#|\$|new )',s):continue
  m=re.match(r'''^(?:[\w.]+\s+){0,5}(?:_\()?(["'](?:\\.|[^"\\])*["'])''',s)
  if m:
   prefix=s[:m.start(1)].strip()
   if prefix.startswith(('textbutton','button','label ')):kind='menu'
   elif not prefix and re.match(r'\s*(?:if\b.*?)?:',s[m.end():]):kind='choice'
   elif prefix.startswith(('old','text','_(')):kind=''
   else:kind='dialogue'
   value=literal(m[1])
   yield labeled(value,roles,kind) if kind else value
def scan(path,notify=lambda x:None,roles=None):
 p=Path(path);p=p.parent if p.is_file() else p
 game=p/'game' if (p/'game').is_dir() else p
 if game.name.lower()!='game' or not game.is_dir():raise ValueError('请选择 Ren’Py 游戏目录、game 文件夹或游戏 exe。')
 found={};errors=[];seen=set()
 def handle(name,raw):
  name=name.replace('\\','/');key=name.lower().removesuffix('c')
  if key in seen or key.startswith(('cache/','saves/','zz_gamelens','tl/none/')):return
  tl=key.startswith('tl/')
  try:
   lines=compiled(raw,tl,roles) if name.lower().endswith('c') else source(raw,tl,roles)
   for s in lines:
    if type(s)!=str or len(s)>1300 or not re.search('[a-zA-Z]{2}',re.sub(r'\{.*?\}|\[.*?\]','',s)):continue
    if re.search(r'https?://|\.(?:webm|png|jpg|ttf|otf|ogg|mp3|webp|rpyc?)\b|^[_a-z0-9]+_[a-z0-9_]+$',s,re.I):continue
    found.setdefault(s,name)
   seen.add(key)
  except Exception as e:errors.append(name+' '+str(e)[:140])
 def rank(s):return ('tl/' in s.lower(),Path(s).stem.lower()!='script',not s.endswith('c'),s)
 files=[x for x in game.rglob('*') if x.suffix.lower() in ('.rpy','.rpyc','.rpa') and x.is_file()]
 for x in sorted(files,key=lambda x:rank(x.relative_to(game).as_posix())):
  if x.suffix.lower()=='.rpa':continue
  name=x.relative_to(game).as_posix()
  if name.startswith(('saves/','cache/')):continue
  notify(name);handle(name,x.read_bytes())
 for x in files:
  if x.suffix.lower()!='.rpa':continue
  notify(x.name)
  try:
   for name,raw in archive(x):handle(name,raw)
  except Exception as e:errors.append(x.name+' '+str(e)[:140])
 return game,dict(sorted(found.items(),key=lambda kv:rank(kv[1]))),errors
if __name__=='__main__':
 import sys
 for name in sys.argv[1:]:
  p=next((Path.home()/'games'/name).glob('*/game'))
  g,q,err=scan(p)
  print(g,len(q),len(err),err[:2],list(q.items())[:2],flush=True)

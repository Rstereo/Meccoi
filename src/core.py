import ctypes,threading
from contextlib import contextmanager
import os,sys,re,shutil,json,time,hashlib,subprocess,tempfile
from pathlib import Path
ROOT=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]
BIN=ROOT/'runtime'
TAG=re.compile(r'\\(?:[a-zA-Z]+(?:\[[^\]\n]*\])?|[.!|><^{}$\\])|%[0-9]+(?![a-zA-Z])|</?[A-Za-z#][^>\n]{0,120}>|\{\{[^{}]*\}\}|\{[^{}]*\}|\[[^\[\]]+\]|%(?:\.\d+)?[sdfr]|\n')
def read(p):return json.loads(p.read_text(encoding='utf8'))
def atom(p,v):
 tmp=p.with_suffix(p.suffix+'.tmp')
 tmp.write_text(json.dumps(v,ensure_ascii=False),encoding='utf8')
 os.replace(tmp,p)
def protect(s):
 tags=[]
 def sub(m):
  tags.append(m[0]);return '@'+str(len(tags))+'@'
 prefix=re.match(r'^(?:\{[^{}]*\})*',s)[0]
 s=s[len(prefix):]
 suffix=re.search(r'(?:\{[^{}]*\})*$',s)[0]
 return TAG.sub(sub,s[:-len(suffix)] if suffix else s),(prefix,tags,suffix)
def restore(s,v,info):
 a,t,b=info
 v=v.strip().replace('＠','@').replace('...','……')
 ids=re.findall(r'@\s*(\d+)\s*@',v)
 if ids!=list(map(str,range(1,len(t)+1))):return
 if re.search(r'\\[a-zA-Z]+|</?\w+[^>]*>',v) or not re.search('[一-龥]',v) or re.search(r'[{}\[\]\n%]|<｜|[\ue000-\uf8ff\ufffd]|(.)\1{14}',v) or len(v)>max(26,len(s)*1.6):return
 v=a+re.sub(r'@\s*(\d+)\s*@',lambda m:t[int(m[1])-1],v)+b
 if TAG.findall(s)==TAG.findall(v):return v
DEFAULT_MODEL=BIN/'model.gguf'
CONFIG=ROOT/'model-settings.json'
def validate_model(path):
 p=Path(path)
 if p.suffix.lower()!='.gguf' or not p.is_file():raise ValueError('找不到 GGUF 模型，请重新选择。')
 with p.open('rb') as f:
  if f.read(4)!=b'GGUF' or p.stat().st_size<1024:raise ValueError('该文件不是有效的 GGUF 模型。')
 return p.resolve()
def selected_model():
 try:return validate_model(read(CONFIG)['model'])
 except (OSError,KeyError,ValueError,TypeError):return DEFAULT_MODEL
def save_model(model):
 model=validate_model(model)
 atom(CONFIG,{'model':str(model) if model!=DEFAULT_MODEL else ''})
 return model
_worker=threading.local()

@contextmanager
def translating(stop,update):
 # Keep the system awake on this worker thread, without keeping the display on.
 _worker.stop=stop
 power=None
 try:
  if os.name=='nt':
   power=ctypes.windll.kernel32.SetThreadExecutionState
   if not power(0x80000001):update('系统未允许阻止自动睡眠',None)
  yield
 finally:
  _worker.stop=None
  if power:power(0x80000000)

def awake_time():
 if os.name=='nt':
  ticks=ctypes.c_ulonglong()
  if ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(ticks)):
   return ticks.value/10000000
 return time.monotonic()

class Paused(Exception):pass

def execute_model(cmd,timeout):
 stop=getattr(_worker,'stop',None)
 deadline=awake_time()+timeout
 with subprocess.Popen(cmd,cwd=BIN,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                       creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS) as proc:
  try:
   while True:
    if stop and stop.is_set():raise Paused()
    try:
     stdout,stderr=proc.communicate(timeout=2)
     return subprocess.CompletedProcess(cmd,proc.returncode,stdout,stderr)
    except subprocess.TimeoutExpired:
     if awake_time()>=deadline:raise
  except BaseException:
   proc.kill()
   proc.communicate()
   raise

def infer(batch,style,prev='',terms='',model=DEFAULT_MODEL):
 model=validate_model(model)
 external=model!=DEFAULT_MODEL
 lines=[];infos=[]
 for i,s in enumerate(batch,1):
  source,info=protect(s)
  lines.append(f'{i}. {source}');infos.append(info)
 text='\n'.join(lines)
 prompt=style+' 每句单独一行，原样保留编号以及 @1@ 等占位符。'
 if terms:prompt+='\n术语：'+terms[:400]
 if prev:prompt+='\n上句：'+prev[-100:]
 prompt+='\n参考上面的信息，把下面的文本逐行翻译成简体中文，不需要翻译上文，也不要额外解释：\n\n'+text
 template='<｜hy_begin▁of▁sentence｜><｜hy_User｜>'+prompt+'<｜hy_Assistant｜>'
 with tempfile.TemporaryDirectory(dir=ROOT) as td:
  if external:template=prompt
  fn=Path(td)/'prompt.txt';fn.write_text(template,encoding='utf8')
  cmd=[str(BIN/'llama-completion.exe'),'-m',str(model),'-c','3072','-t','2','-tb','3','--no-warmup','--no-display-prompt',*(['-cnv','-st','--jinja'] if external else ['-no-cnv']),'--simple-io','--color','off','--seed','42','--temp','0.15','--repeat-penalty','1.06','-n',str(min(1250,max(80,len(text)+45))),'-f',os.path.relpath(fn,BIN)]
  r=execute_model(cmd,max(400,min(1200,len(text)*1.5)))
  if r.returncode:
   (ROOT/'inference.log').write_bytes(r.stderr)
   raise RuntimeError('模型加载或推理失败，请查看 inference.log')
 raw=r.stdout.decode('utf8','replace').replace('[end of text]','').strip()
 raw=re.sub(r'<think>.*?</think>','',raw,flags=re.S).strip()
 if '<think>' in raw or '</think>' in raw:raise ValueError('模型输出了未闭合的思考内容，请换用非推理类指令模型。')
 out={}
 rows=[l.strip() for l in raw.splitlines() if l.strip()]
 matches=[re.match(r'^\s*(\d+)[.、：:。)）]\s*(.+)$',l) for l in rows]
 if not any(matches) and len(rows)==len(batch):
  pairs=enumerate(rows)
 elif all(matches) and len({m[1] for m in matches})==len(matches):
  numbers=[int(m[1]) for m in matches]
  # Some models continue numbering after the context instead of restarting at 1.
  if len(numbers)==len(batch) and numbers[0]>len(batch) and numbers==list(range(numbers[0],numbers[0]+len(batch))):
   pairs=list(enumerate(m[2] for m in matches))
  elif all(1<=n<=len(batch) for n in numbers):
   pairs=[(int(m[1])-1,m[2]) for m in matches]
  else:return {}
 else:return {}
 for j,l in pairs:
  k=batch[j];v=restore(k,l,infos[j])
  if v:out[k]=v
 return out
SCRIPT="""# Meccoi - generated localization
init 990 python hide:
    import renpy
    import os
    import time
    import json
    root = os.path.join(renpy.config.gamedir, "gl_ai_zh")
    table = renpy.game.script.translator.strings[None].translations
    state = [0, 0]
    def refresh():
        if time.monotonic() < state[1]:
            return
        state[1] = time.monotonic() + 2
        try:
            with open(os.path.join(root,"zh.jsonl"),"rb") as f:
                f.seek(state[0])
                for line in f:
                    if not line.endswith(b"\\n"):
                        break
                    s, v = json.loads(line)
                    table[s] = v
                    state[0] += len(line)
        except (OSError, ValueError):
            pass
    refresh()
    renpy.config.interact_callbacks.append(refresh)
    for fn in list(renpy.exports.list_files()) + ["DejaVuSans.ttf","DejaVuSans-Bold.ttf","DejaVuSans-Oblique.ttf"]:
        if isinstance(fn,str) and fn.lower().endswith((".ttf",".otf",".ttc")) and not any(x in fn.lower() for x in ("emoji","symbol","icon","awesome")):
            for b in (False,True):
                for i in (False,True):
                    renpy.config.font_replacement_map[fn,b,i] = ("gl_ai_zh/cn.ttc",b,i)
    style.default.language = "unicode"
    style.say_dialogue.language = "unicode"
"""
UI_STYLES={
 'choice':'游戏选项，译成简短的中文动作短语，省略语气词和句号。',
 'menu':'游戏菜单，使用简洁的中文界面用语，省略语气词和句号。'
}
PHASES=('菜单与界面','开场与教程','其他文本')
def phase(path,role=''):
 stem=Path(path).stem.lower()
 if stem in ('changelog','credits','gallery','bonus_scenes','profiles'):return 2
 if role=='menu' or re.fullmatch(r'(?:screens?|gui|ui|inventory|navigation|main_?menu|menus?|options|settings|preferences|interface|hud|system)',stem):return 0
 if re.search(r'(?:^|[_ -])(?:intro(?:duction)?|prologue|opening|tutorial|start|beginning|chapter[_ -]?0+|day[_ -]?0*1)(?:$|[_ -])',stem) or stem in ('script','map001'):return 1
 return 2

def role_for(s,hint=''):
 if hint in ('dialogue','choice','menu'):return hint
 plain=TAG.sub('',s).strip()
 if re.fullmatch(r'new game|start(?: game)?|continue|resume|load(?: game)?|save(?: game)?|options|settings|quit(?: game)?|exit|back|main menu|graphics|audio|language|credits|cancel|confirm|inventory|return to main menu|volume|fullscreen|mods|cheats|other',plain,re.I):return 'menu'
 if re.fullmatch(r'leave|turn back|(?:enter|use|take|open|close|equip|inspect|unlock|visit|buy|sell|pick up) (?:the |a |an )?[\w -]{1,35}',plain,re.I):return 'choice'
 return 'dialogue'

def compact(s,v):
 # Only trim short action labels. Preserve questions, statements and formatting.
 plain=TAG.sub('',s).strip()
 if len(plain)>48 or len(plain.split())>7 or re.search(r'[.!?。！？…\n]|^(?:I|we|you|he|she|they|it|let|please|don.t)\b',plain,re.I):return v
 end=len(v.rstrip())
 for tag in reversed(list(TAG.finditer(v))):
  if tag.end()==end:end=len(v[:tag.start()].rstrip())
 body=v[:end]
 clean=body.rstrip('。.')
 if clean.endswith('吧') and not clean.endswith(('酒吧','网吧','贴吧','氧吧','水吧','清吧','咖啡吧','迪吧','书吧','餐吧')):
  clean=clean[:-1].rstrip()
 result=clean+v[end:]
 return result if clean and TAG.findall(result)==TAG.findall(s) else v

class Project:
 def __init__(self,game,q,errors,roles=None):
  self.roles=roles or {};self.context={}
  self.game=game.resolve()
  self.path=ROOT/'projects'/(game.parent.name+'-'+hashlib.sha256(str(self.game).lower().encode()).hexdigest()[:10])
  self.path.mkdir(parents=True,exist_ok=True)
  self.target=self.game/'gl_ai_zh'
  self.id=self.path.name
  self.q=q;self.d={};self.log=self.path/'zh.jsonl'
  atom(self.path/'source.json',q);atom(self.path/'scan.json',errors)
  with self.log.open('ab+') as f:
   f.seek(0)
   while True:
    pos=f.tell();line=f.readline()
    if not line:break
    if not line.endswith(b'\n'):f.truncate(pos);break
    s,v=json.loads(line)
    if s in q and TAG.findall(s)==TAG.findall(v):self.d[s]=v
 def installed(self):
  marker=self.target/'owner.txt'
  return marker.is_file() and marker.read_text(encoding='utf8')==self.id and self.target.resolve().parent==self.game
 def install(self):
  if self.target.exists() and not self.installed():raise ValueError('同名目录已经存在，已保留原文件。')
  font=Path(os.environ['WINDIR'])/'Fonts/msyh.ttc'
  if not font.exists():raise ValueError('本机缺少微软雅黑，请安装简体中文字体。')
  self.target.mkdir(exist_ok=True)
  (self.target/'owner.txt').write_text(self.id,encoding='utf8')
  shutil.copyfile(font,self.target/'cn.ttc')
  with (self.target/'zh.jsonl').open('wb') as f:
   for item in self.d.items():f.write(self.line(item))
  (self.target/'zz_gamelens.rpy').write_text(SCRIPT,encoding='utf8')
 def uninstall(self):
  if not self.installed():raise ValueError('没有找到本工具安装的补丁。')
  for name in ['zz_gamelens.rpy','zz_gamelens.rpyc','zh.jsonl','cn.ttc','owner.txt']:
   (self.target/name).unlink(missing_ok=True)
  if not any(self.target.iterdir()):self.target.rmdir()
 def line(self,item):return (json.dumps(item,ensure_ascii=False)+'\n').encode()
 def save(self,out):
  payload=b''.join(self.line(i) for i in out.items())
  with self.log.open('ab') as f:f.write(payload)
  self.d.update(out)
  if self.installed():
   with (self.target/'zh.jsonl').open('ab') as f:f.write(payload)
 def translate(self,style,terms,stop,update,model=DEFAULT_MODEL):
  with translating(stop,update):
   try:return self._translate(style,terms,stop,update,model)
   except Paused:return '已暂停，已完成的译文已保存'
 def _translate(self,style,terms,stop,update,model):
  roles={s:role_for(s,self.roles.get(s,'')) for s in self.q}
  fixes={s:compact(s,v) for s,v in self.d.items() if roles.get(s) in UI_STYLES}
  fixes={s:v for s,v in fixes.items() if v!=self.d[s]}
  if fixes and not stop.is_set():
   self.save(fixes);update('已精简菜单和选项',fixes)
  groups=[[] for _ in PHASES]
  for k,path in self.q.items():groups[phase(path,roles[k])].append(k)
  failures=0
  for stage,keys in zip(PHASES,groups):
   idx={s:i for i,s in enumerate(keys)}
   for limit in (10,1):
    todo=[k for k in keys if k not in self.d];i=0
    while i<len(todo):
     if stop.is_set():return '已暂停，译文已保存'
     part=[todo[i]];role=roles[todo[i]];i+=1
     while i<len(todo) and len(part)<limit and roles[todo[i]]==role and self.context.get(todo[i])==self.context.get(part[0]) and self.q[part[0]]==self.q[todo[i]] and sum(map(len,part))+len(todo[i])<=620:
      part.append(todo[i]);i+=1
     z=idx[part[0]];prev=keys[z-1] if role=="dialogue" and z and roles[keys[z-1]]==role and self.q[keys[z-1]]==self.q[part[0]] else ''
     if role=='choice':prev=TAG.sub('',self.context.get(part[0],''))[-100:]
     update(stage+(' · 翻译中' if limit>1 else ' · 复译中'),None)
     prompt=UI_STYLES.get(role,style)
     if getattr(self,'language','自动')!='自动':prompt+=' 原文语言为'+self.language+'。'
     try:
      got=infer(part,prompt,prev,terms,model)
      failures=0
     except subprocess.TimeoutExpired:
      failures+=1
      if failures>=4:return '连续推理超时，已自动暂停并保留进度，请检查设备负载后继续'
      if len(part)>1:
       i-=len(part);limit=max(1,len(part)//2)
       update('推理超时，缩小批次后重试',None)
      elif limit==1 and failures==1:
       i-=1;update('单条超时，正在重试',None)
      else:update('单条超时，暂时跳过并保留原文',None)
      continue
     if role in UI_STYLES:got={s:compact(s,v) for s,v in got.items()}
     if got:self.save(got)
     update('已保存',got)
  missing=[s for s in self.q if s not in self.d]
  atom(self.path/'review.json',missing)
  return ('有 %d 条需复核，保留原文'%len(missing)) if missing else '翻译已完成'


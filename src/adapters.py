import gc,os,hashlib,json,tempfile,shutil
from collections import Counter
from pathlib import Path
import reader,core,formats
from core import Project,TAG,atom,read

def sha(b):return hashlib.sha256(b).hexdigest()
def safe(base,rel):
    dest=(base/rel).resolve()
    if dest==base or base not in dest.parents:raise ValueError('资源路径已改变，停止写入')
    return dest
def replace(path,b):
    if path.is_symlink():raise ValueError('不能写入链接')
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(b);tmp.flush();os.fsync(tmp.fileno())
    try:os.replace(tmp.name,path)
    finally:Path(tmp.name).unlink(missing_ok=True)

class DataProject(Project):
    # Static patches are installed only after the user explicitly requests them.
    def __init__(self,kind,base,notify,lang='auto'):
        self.lang=lang
        self.engine=kind;self.unity=kind.startswith('Unity')
        self.game=base.resolve()
        folder=base.parent.name if base.name=='www' or self.unity else base.name
        self.path=core.ROOT/'projects'/(folder+'-'+hashlib.sha256(str(self.game).lower().encode()).hexdigest()[:10])
        self.path.mkdir(parents=True,exist_ok=True)
        self.state=self.path/'installed.json';self.target=self.game
        self.context={};self.roles={};self.back=self.path/'originals';self.q={};self.d={};self.files={}
        self.log=self.path/'zh.jsonl';self.errors=[]
        self.notify=notify
        self.reload()
        self.notify=notify
    def reload(self):
        if self.unity:
            import unitydata
            paths=unitydata.candidates(self.game)
        else:paths=(p for p in (self.game/'data').glob('*.json') if formats.RPG_FILES.match(p.name))
        installed=self.manifest()
        for i,p in enumerate(paths):
            rel=p.relative_to(self.game).as_posix()
            self.notify(p.name)
            try:
                src=self.original(rel,installed)
                if src.stat().st_size>192*1024**2:raise ValueError('超过 192 MB，跳过以避免内存不足')
                raw=src.read_bytes()
                found={}
                def put(s):
                    if formats.visible(s,getattr(put,'hint',self.lang)) and core.TAG.sub('',s).strip():found[s]=None
                    return s
                def mark(s,role):
                    if role and (role=='dialogue' or s not in self.roles):self.roles[s]=role
                put.mark=mark;put.context=self.context
                self.process(rel,raw,put,False)
                if found:
                    self.files[rel]=(sha(raw),list(found))
                    for s in found:self.q.setdefault(s,rel)
                del raw
            except Exception as e:self.errors.append(rel+'  '+str(e)[:140])
            if self.unity and i%8==0:gc.collect()
        atom(self.path/'source.json',self.q);atom(self.path/'scan.json',self.errors)
        with self.log.open('ab+') as fp:
            fp.seek(0)
            while True:
                pos=fp.tell();line=fp.readline()
                if not line:break
                if not line.endswith(b'\n'):fp.truncate(pos);break
                k,v=json.loads(line)
                if k in self.q and TAG.findall(k)==TAG.findall(v):self.d[k]=v
    def process(self,rel,b,put,emit):
        if self.unity:
            import unitydata
            return unitydata.handle(Path(rel),b,put,emit,self.lang)
        return formats.rpg_bytes(b,Path(rel).stem,put)
    def manifest(self):
        return read(self.state) if self.state.exists() else {}
    def installed(self):return self.state.exists()
    def original(self,rel,installed):
        if rel in installed:return safe(self.back,installed[rel]['backup'])
        return safe(self.game,rel)
    def save(self,out):
        with self.log.open('ab') as f:f.write(b''.join(self.line(x) for x in out.items()))
        self.d.update(out)
    def validate(self,entries):
        for rel,meta in entries.items():
            if sha(safe(self.back,meta['backup']).read_bytes())!=meta['before']:
                raise ValueError('备份校验失败，已停止：'+rel)
            if sha(safe(self.game,rel).read_bytes()) not in (meta['before'],meta['after']):
                raise ValueError('游戏资源已被其他程序修改，未覆盖：'+rel)
    def install(self):
        if self.installed():raise ValueError('更新译文前请先卸载已安装的补丁，再重新安装。翻译进度会保留。')
        if not self.d:raise ValueError('请先翻译至少一条，再退出游戏安装补丁。')
        self.back.mkdir(exist_ok=True)
        entries={};catalog_changes={}
        with tempfile.TemporaryDirectory(dir=self.path) as td:
            def stage(rel,raw,cooked):
                before=sha(raw)
                name=hashlib.sha256(rel.encode()).hexdigest()+'-'+before
                bak=self.back/name
                if not bak.exists():replace(bak,raw)
                if sha(bak.read_bytes())!=before:raise ValueError('原文件备份校验失败')
                (Path(td)/name).write_bytes(cooked)
                entries[rel]=dict(backup=name,before=before,after=sha(cooked))
            for rel,(before,strings) in self.files.items():
                if not any(k in self.d and k!=self.d[k] for k in strings):continue
                self.notify('生成补丁 '+rel)
                src=safe(self.game,rel)
                raw=src.read_bytes()
                if sha(raw)!=before:raise ValueError('扫描后游戏文件发生变化，请重新选择游戏：'+rel)
                expected=Counter()
                def put(s):
                    v=self.d.get(s,s)
                    if TAG.findall(s)!=TAG.findall(v):raise ValueError('控制符校验失败：'+rel)
                    if s!=v:expected[v]+=1
                    return v
                cooked=self.process(rel,raw,put,True)
                if cooked==raw:continue
                actual=Counter()
                def check(s):
                    if s in expected:actual[s]+=1
                    return s
                self.process(rel,cooked,check,False)
                if not expected or expected-actual:raise ValueError('译文回读失败，未安装：'+rel)
                stage(rel,raw,cooked)
                if self.unity and rel.startswith('StreamingAssets/aa/') and rel.endswith('.bundle'):
                    import addressables
                    catalog_changes[rel[len('StreamingAssets/aa/'):]]=(addressables.signature(raw),addressables.signature(cooked))
                if self.unity:gc.collect()
            if catalog_changes:
                catalogs=[x for x in ('StreamingAssets/aa/catalog.json','StreamingAssets/aa/catalog.bin') if safe(self.game,x).is_file()]
                if len(catalogs)!=1:raise ValueError('找不到唯一的本地资源目录，已取消安装。')
                rel=catalogs[0]
                src=safe(self.game,rel);raw=src.read_bytes()
                stage(rel,raw,addressables.update(raw,src.suffix,catalog_changes))
            if not entries:raise ValueError('没有可安装的有效译文。')
            self.validate(entries);atom(self.state,entries)
            try:
                for rel,meta in entries.items():
                    dest=safe(self.game,rel)
                    if sha(dest.read_bytes())!=meta['before']:raise ValueError('写入前资源已变化')
                    b=(Path(td)/meta['backup']).read_bytes()
                    if sha(b)!=meta['after']:raise ValueError('临时文件校验失败')
                    replace(dest,b)
            except BaseException:
                self.uninstall();raise
    def uninstall(self):
        if not self.installed():raise ValueError('未找到已安装补丁')
        entries=self.manifest();self.validate(entries)
        for rel,meta in entries.items():
            p=safe(self.game,rel)
            if sha(p.read_bytes())==meta['after']:replace(p,safe(self.back,meta['backup']).read_bytes())
            if sha(p.read_bytes())!=meta['before']:raise ValueError('还原失败：'+rel)
        self.state.unlink()

def open_game(path,notify=lambda s:None,language='自动'):
    lang=formats.LANGUAGES[language]
    kind,g=formats.detect(path)
    notify(kind+'  ·  正在提取文本')
    if kind=='Ren’Py':
        roles={};base,q,err=reader.scan(g,notify,roles,lang)
        obj=Project(base,q,err,roles);obj.engine=kind;obj.errors=err
    else:obj=DataProject(kind,g,notify,lang)
    obj.language=language
    if not obj.q and not obj.installed():raise ValueError(kind+' 已识别，未找到可翻译文本。'+(' 首条提示：'+obj.errors[0] if obj.errors else '请检查语言包或资源格式。'))
    return obj

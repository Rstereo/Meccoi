from pathlib import Path
import re,json,csv,io

def detect(path):
    inp=Path(path).resolve()
    base=inp.parent if inp.is_file() else inp
    for root in (base,base/'www',base.parent if base.name.lower()=='data' else base):
        if not (root/'data/System.json').is_file():continue
        for mark,kind in [('rmmz_core.js','MZ'),('rpg_core.js','MV')]:
            if (root/'js'/mark).is_file():return 'RPG Maker '+kind,root
    if base.name.endswith('_Data'): candidates=[base]
    elif inp.suffix.lower()=='.exe' and (base/(inp.stem+'_Data')).is_dir():candidates=[base/(inp.stem+'_Data')]
    else:candidates=list(base.glob('*_Data'))
    candidates=[x for x in candidates if x.is_dir() and ((x.parent/'UnityPlayer.dll').exists() or (x/'globalgamemanagers').exists() or (x/'data.unity3d').exists() or (x/'Managed/Assembly-CSharp.dll').exists())]
    if len(candidates)>1:raise ValueError('发现多款 Unity 游戏，请直接选择目标游戏 EXE。')
    if candidates:
        d=candidates[0]
        return ('Unity IL2CPP' if (d/'il2cpp_data').exists() or (d.parent/'GameAssembly.dll').exists() else 'Unity Mono' if (d/'Managed').exists() else 'Unity'),d
    g=base/'game' if (base/'game').is_dir() else base
    if g.name.lower()=='game' and (any(g.glob('*.rp[ya]*')) or (g.parent/'renpy').is_dir()):return 'Ren’Py',g
    raise ValueError('无法识别游戏。请选游戏主程序、根目录、Unity 的 _Data 或 RPG Maker 的 www 目录。')

def visible(s):
    if not isinstance(s,str) or not 0<len(s)<=1300:return False
    x=re.sub(r'<[^>]+>|\{[^{}]*\}|\\[a-z]+\[\d+\]|\[[^\]]+\]','',s,flags=re.I)
    if re.search(r'[\x00-\x08\ud800-\udfff]|https?://|^(?:Assets/|[A-Za-z]:\\)|\.(?:png|wav|jpg|prefab|asset|ogg|dll)$',s,re.I):return False
    return bool(re.search('[A-Za-z\u3040-\u30ff\uac00-\ud7af\u00c0-\u024f\u0400-\u04ff]',x))

def edit(obj,key,put,role=''):
    if isinstance(obj,dict) and key not in obj:return
    if isinstance(obj,list) and (not isinstance(key,int) or key>=len(obj)):return
    if isinstance(obj,(dict,list)) and (visible(obj[key]) or (isinstance(obj[key],str) and re.search("[一-龥]",obj[key]))):
        if role and hasattr(put,'mark'):put.mark(obj[key],role)
        obj[key]=put(obj[key])

def rpg(doc,name,put):
    def commands(items):
        last=""
        for row in items or []:
            if not isinstance(row,dict):continue
            code=row.get('code');p=row.get('parameters',[])
            if code in (401,405):edit(p,0,put,'dialogue')
            if code==101:edit(p,4,put)
            if code==102 and p and isinstance(p[0],list):
                for i,option in enumerate(p[0]):
                    if last and isinstance(option,str) and hasattr(put,'context'):put.context.setdefault(option,last)
                    edit(p[0],i,put,'choice')
            if code in (402,320,324,325):edit(p,1,put,'choice' if code==402 else 'dialogue')
            last=p[0] if code==401 and p and isinstance(p[0],str) else ''
    if name=='System':
        edit(doc,'currencyUnit',put)
        def walk(x,role='menu'):
            if isinstance(x,(list,dict)):
                for k in range(len(x)) if isinstance(x,list) else x:
                    if isinstance(x[k],str):edit(x,k,put,role)
                    else:walk(x[k],'dialogue' if k=='messages' else role)
        for field in ['terms','skillTypes','weaponTypes','armorTypes','equipTypes','elements']:walk(doc.get(field))
    elif re.fullmatch(r'Map\d+',name):
        edit(doc,'displayName',put)
        for e in doc.get('events',[]):
            if e:
                for page in e.get('pages',[]):commands(page.get('list'))
    elif isinstance(doc,list):
        for row in doc:
            if not isinstance(row,dict):continue
            if name=='CommonEvents':commands(row.get('list'))
            elif name=='Troops':
                for page in row.get('pages',[]):commands(page.get('list'))
            elif name in ['Actors','Classes','Items','Weapons','Armors','Enemies','Skills','States']:
                for f in ('name','nickname','profile','description','message1','message2','message3','message4'):edit(row,f,put)
RPG_FILES=re.compile(r'^(System|Map\d+|CommonEvents|Troops|Actors|Classes|Items|Weapons|Armors|Enemies|Skills|States)\.json$')
def rpg_bytes(raw,name,put):
    doc=json.loads(raw.decode('utf-8-sig'))
    rpg(doc,name,put)
    return json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode('utf8')

def unity_role(name):
    if re.search('dialog|subtitle|story|conversation',name,re.I):return 'dialogue'
    if re.search('choice|decision',name,re.I):return 'choice'
    if re.search(r'menu|button|settings|(?:^|[_. -])ui(?:$|[_. -])',name,re.I):return 'menu'
    return ''

def structured(s,name,put):
    # Only translate known display fields. Do not rewrite IDs, paths, flags or code.
    norm=re.sub('[^a-z]','',name.lower())
    if norm.startswith(('credits','donor','supporters')):return s
    loc=bool(re.search('locali[sz]|translation|dialog|language|english|strings|subtitles|i18n',norm)) or norm in ('en','enus','eng')
    if s.lstrip().startswith(('{','[')):
        try:doc=json.loads(s)
        except ValueError:return s
        def walk(obj,depth=0):
            if depth>65:return
            if isinstance(obj,(list,dict)):
                for k in range(len(obj)) if isinstance(obj,list) else obj:
                    if isinstance(obj[k],(dict,list)):walk(obj[k],depth+1)
                    elif str(k).lower() in ('text','m_text','message','subtitle','caption','description','dialogue','dialog','english','en','en-us','localizedstring','displayname','line','m_localized') or (loc and depth==0 and str(k).lower() not in ['id','key','name','version','locale','language','path','type','code']):edit(obj,k,put,unity_role(str(k)) or unity_role(name))
        walk(doc)
        return json.dumps(doc,ensure_ascii=False,separators=(',',':'))
    if '\n' in s and any(c in s.splitlines()[0] for c in ',;\t'):
        header=s.splitlines()[0]
        delim=max(',;\t',key=header.count)
        rows=list(csv.reader(io.StringIO(s),delimiter=delim))
        cols=[i for i,k in enumerate(rows[0]) if k.strip().lower() in ('english','en','en-us','en_us','text','dialogue','message','subtitle','description','source')]
        if not cols:return s
        for row in rows[1:]:
            for col in cols:edit(row,col,put,unity_role(rows[0][col]) or unity_role(name))
        buf=io.StringIO();csv.writer(buf,delimiter=delim,lineterminator='\r\n' if '\r\n' in s else '\n').writerows(rows)
        return buf.getvalue()
    if loc and not any(x in s for x in ['\0','<script','function(','=>']) and not s.lstrip().startswith('<'):
        return ''.join((put(l.rstrip('\r\n')) if re.search("[一-龥]",l) or visible(l.rstrip('\r\n')) else l.rstrip('\r\n'))+l[len(l.rstrip('\r\n')):] for l in s.splitlines(True))
    return s


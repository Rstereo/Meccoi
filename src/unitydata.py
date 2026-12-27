import gc,io,os,re
from formats import structured,edit,unity_role,match_locale,locale
# No game code or player is loaded. Only serialized asset data is read.
def payload(blob,put,emit=False,lang='auto'):
    import UnityPy
    env=UnityPy.load(blob)
    if not env.file:raise ValueError('无法读取 Unity 资源')
    changed=False
    for obj in env.objects:
        kind=obj.type.name
        if kind not in ('MonoBehaviour','TextAsset'):continue
        if kind=='MonoBehaviour' and not getattr(obj.serialized_type,'nodes',None):continue
        try:tree=obj.read_typetree()
        except Exception:continue
        dirty=[False]
        def local(s):
            v=put(s)
            if v!=s:dirty[0]=True
            return v
        if hasattr(put,'mark'):local.mark=put.mark
        role=unity_role(tree.get('m_Name') or '')
        if kind=='MonoBehaviour':
            locale=tree.get('m_LocaleId') or {}
            code=str(locale.get('m_Code','')).lower() if isinstance(locale,dict) else ''
            if code and not match_locale(code,lang):continue
            if hasattr(put,'mark'):put.hint=locale(code) or lang
            for item in tree.get('m_TableData') or []:
                if isinstance(item,dict):edit(item,'m_Localized',local,role)
            if 'm_FontData' in tree or 'm_fontAsset' in tree:
                for k in ('m_text','m_Text'):edit(tree,k,local,role)
        else:
            if hasattr(put,'mark'):put.hint=locale(tree.get('m_Name')) or lang
            s=tree.get('m_Script')
            if not isinstance(s,str) or len(s)>10000000 or '\0' in s:continue
            head='\ufeff' if s.startswith('\ufeff') else ''
            new=structured(s[len(head):],tree.get('m_Name',''),local,lang)
            if dirty[0]:tree['m_Script']=head+new
        if dirty[0] and emit:
            obj.save_typetree(tree);changed=True
    if changed:
        return env.file.save(packer='original') if isinstance(env.file,UnityPy.files.BundleFile) else env.file.save()
    return blob

def candidates(root):
    for p in root.iterdir():
        if p.is_file() and (p.suffix.lower() in ('.assets','.bundle','.unity3d') or re.fullmatch('level[0-9]+',p.name)):yield p
    data=root/'StreamingAssets'
    if not data.is_dir():return
    for p in data.rglob('*'):
        if not p.is_file() or any(x.lower() in ('saves','save','dlsave','mods','mod') for x in p.relative_to(data).parts):continue
        ext=p.suffix.lower()
        if ext in ('.bundle','.unity3d','.assets'):yield p
        elif ext in ('.json','.csv','.tsv','.txt') and (locale(p.stem) or re.search('dialog|locale|locali[sz]|translation|strings|english|language|i18n|subtitles|^en[-_.]',p.stem+'/'+'/'.join(p.relative_to(data).parts[:-1]),re.I)):yield p

def handle(p,raw,put,emit,lang='auto'):
    if p.suffix.lower() in ('.json','.csv','.tsv','.txt'):
        bom=raw.startswith(b'\xef\xbb\xbf')
        if hasattr(put,'mark'):put.hint=locale(p.stem) or lang
        return structured(raw.decode('utf-8-sig'),p.stem,put,lang).encode('utf-8-sig' if bom else 'utf8')
    return payload(raw,put,emit,lang)

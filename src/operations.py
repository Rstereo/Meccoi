"""Local translation management. Inspection never installs or launches a game."""
import json, os, subprocess
from pathlib import Path
import core
from adapters import DataProject, safe, sha

def executable(selected):
    path=Path(selected).resolve()
    if path.is_file() and path.suffix.lower()=='.exe':return path
    if not path.is_dir():return None
    if path.name.endswith('_Data'):
        exe=path.parent/(path.name[:-5]+'.exe')
        if exe.is_file():return exe
    if path.name.lower() in ('game','www','data'):path=path.parent
    if path.name.lower()=='www':path=path.parent
    files=[x for x in path.glob('*.exe') if x.is_file() and not x.stem.lower().startswith(
        ('unitycrashhandler','unins','setup','crashreport','notification_helper','install'))]
    return files[0] if len(files)==1 else None

def launch(selected):
    path=executable(selected)
    if not path:raise ValueError('请选择明确的游戏 EXE，或将它拖到窗口。')
    subprocess.Popen([str(path)],cwd=path.parent)

def clear(p):
    if p.installed() or (p.path/'installed.json').exists():
        raise ValueError('请先卸载补丁，再删除项目译文。')
    for name in ('review.json','zh.jsonl'):
        file=p.path/name
        if file.is_symlink() or file.resolve().parent!=p.path.resolve():raise ValueError('文件路径异常，已停止。')
    for name in ('review.json','zh.jsonl'):(p.path/name).unlink(missing_ok=True)
    p.d.clear()

def pairs(p):
    with p.open('rb') as stream:
        for line in stream:
            if line.endswith(b'\n'):
                k,v=json.loads(line)
                if isinstance(k,str) and isinstance(v,str):yield k,v

def coverage(p):
    valid={k:v for k,v in p.d.items() if k in p.q and v.strip() and v!=k and core.TAG.findall(k)==core.TAG.findall(v)}
    applied=set()
    warnings=[]
    if p.installed():
        if isinstance(p,DataProject):
            for rel,meta in p.manifest().items():
                file=safe(p.game,rel)
                if not file.is_file() or sha(file.read_bytes())!=meta['after']:
                    warnings.append('已安装资源发生变化，无法确认覆盖率。')
                    return valid,None,warnings
                if rel not in p.files:continue
                original=safe(p.back,meta['backup']).read_bytes()
                if sha(original)!=meta['before']:raise ValueError('原始备份校验失败')
                def texts(raw):
                    result=[]
                    def record(s):
                        result.append(s)
                        return s
                    p.process(rel,raw,record,False)
                    return result
                before=texts(original)
                after=texts(file.read_bytes())
                if len(before)!=len(after):
                    return valid,None,['文本结构不一致，无法确认覆盖率。']
                applied.update(k for k,v in zip(before,after) if k in valid and valid[k]==v)
        else:
            target=p.target/'zh.jsonl'
            if target.is_file() and (p.target/'cn.ttc').is_file() and (p.target/'zz_gamelens.rpy').is_file():
                actual=dict(pairs(target))
                applied.update(k for k,v in valid.items() if actual.get(k)==v)
            else:warnings.append('游戏补丁文件不完整。')
    else:warnings.append('未检测到 Meccoi 已安装补丁。')
    return valid,applied,warnings

def report(p):
    valid,applied,warnings=coverage(p)
    total=len(p.q)
    def ratio(n):return f'{n:,} / {total:,} 条  ({100*n/total:.2f}%)' if total else '无可统计文本'
    return '\n'.join([p.game.parent.name if p.game.name=='game' else p.game.name,
        f'{p.engine}  ·  {p.language} → 简体中文','',
        '项目已翻译    '+ratio(len(valid)),
        '游戏已写入    '+(ratio(len(applied)) if applied is not None else '未知'),
        f'未译或需复核    {total-len(valid):,} 条',
        f'读取异常    {len(p.errors)} 个文件',*warnings,'',
        '按当前扫描到的去重原文统计，仅核对本工具译文。',
        '不含图片、未识别资源和游戏自带中文，不代表全游戏覆盖率。'])

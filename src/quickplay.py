"""Per-project shortcuts for games with installed Meccoi patches."""
from pathlib import Path
import hashlib
import core, formats, operations

def resolve_entry(folder, path):
    exe = operations.executable(path)
    if not exe or exe.suffix.lower() != '.exe' or not exe.is_file():
        raise ValueError('启动文件不可用，请重新拖入游戏 EXE。')
    kind, base = formats.detect(exe)
    key = hashlib.sha256(str(base.resolve()).lower().encode()).hexdigest()[:10]
    if not folder.name.endswith('-' + key):
        raise ValueError('游戏路径与汉化项目不匹配，请重新选择游戏。')
    if kind == 'Ren’Py':
        patch = base / 'gl_ai_zh'
        if not ((patch/'owner.txt').is_file() and (patch/'owner.txt').read_text('utf8') == folder.name
                and (patch/'zz_gamelens.rpy').is_file() and (patch/'zh.jsonl').is_file()):
            raise ValueError('游戏补丁已移除，请重新安装。')
    elif not (folder/'installed.json').is_file():
        raise ValueError('游戏补丁已卸载。')
    return exe

def remember(folder, selection):
    file = folder / 'launch.json'
    exe = operations.executable(selection)
    if not exe and file.exists():
        exe = Path(core.read(file)['exe'])
    if not exe:
        raise ValueError('请拖入游戏 EXE 添加快捷启动。')
    path = resolve_entry(folder, exe)
    core.atom(file, {'exe':str(path)})

def entries():
    result = []
    for file in (core.ROOT/'projects').glob('*/launch.json'):
        try:
            exe = Path(core.read(file)['exe'])
            if not exe.is_absolute():continue
            valid = True
            try:resolve_entry(file.parent,exe)
            except (ValueError,OSError):valid = False
            label = exe.parent.name if exe.stem.lower() in ('game','nw','launcher') else exe.stem
            result.append((file.stat().st_mtime_ns,label,file.parent,exe,valid))
        except (ValueError,OSError,TypeError,KeyError):
            continue
    return sorted(result,reverse=True)

def play(folder, exe):
    operations.launch(resolve_entry(folder,exe))

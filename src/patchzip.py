"""Portable translation-only patches. Never extract files from a received ZIP."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile
from core import TAG

URL = 'https://github.com/Rstereo/Meccoi'
LIMIT = 64 * 1024 * 1024
PAGE = f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><title>Meccoi · GitHub</title>
<meta http-equiv="refresh" content="0;url={URL}">
<a href="{URL}">打开 Meccoi GitHub 仓库</a></html>"""


def key(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()


def signature(project):
    return key(''.join(sorted(key(s) for s in project.q)))


def export_patch(project, filename):
    dest = Path(filename)
    if dest.suffix.lower() != '.zip':
        raise ValueError('请选择 ZIP 文件。')
    rows = {key(s): v for s, v in project.d.items() if s in project.q and
            v.strip() and s != v and TAG.findall(s) == TAG.findall(v)}
    if not rows:
        raise ValueError('请先完成至少一条有效翻译。')
    data = json.dumps(dict(format='Meccoi/1', engine=project.engine,
                           language=project.language, source=signature(project),
                           translations=rows), ensure_ascii=False).encode()
    if len(data) > LIMIT:
        raise ValueError('补丁数据超过 64 MiB。')
    guide = f"""Meccoi 简体中文补丁 · {project.engine} · {len(rows)} 条
1. 下载 Meccoi v1.1.4 或更新版本。导入补丁无需模型。
2. 备份存档，退出游戏。在 Meccoi 中选择相同版本游戏，原文选择「{project.language}」。
3. 如已安装补丁，请先卸载。在「导入补丁」中选择收到的原始 ZIP，无需解压。
4. 点击「安装补丁」，启动游戏并选择原文语言。卸载请使用同一项目。
仅导入可信来源的补丁。导入保留本地已有译文，请保留项目目录。
{URL}
"""
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('patch.json', data)
            z.writestr('安装说明.txt', guide.encode('utf-8-sig'))
            z.writestr('Meccoi-GitHub.html', PAGE.encode())
        os.replace(path, dest)
    finally:
        path.unlink(missing_ok=True)
    return len(rows)


def import_patch(project, filename):
    if project.installed():
        raise ValueError('请先卸载当前补丁，项目译文会保留。')
    try:
        with zipfile.ZipFile(filename) as z:
            if z.namelist().count('patch.json') != 1 or z.getinfo('patch.json').file_size > LIMIT:
                raise ValueError('缺少有效的 patch.json 或补丁过大。')
            data = json.loads(z.read('patch.json'))
    except (zipfile.BadZipFile, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('补丁损坏，请选择 Meccoi 导出的原始 ZIP。') from exc
    if not isinstance(data, dict) or data.get('format') != 'Meccoi/1':
        raise ValueError('无法识别补丁格式。')
    if data.get('engine') != project.engine or data.get('source') != signature(project):
        raise ValueError('游戏文本不匹配，请核对游戏版本、原文语言和扫描结果。')
    rows = data.get('translations')
    index = {key(s): s for s in project.q}
    if not isinstance(rows, dict) or not rows or not rows.keys() <= index.keys():
        raise ValueError('补丁条目无效。')
    new = {}
    for digest, value in rows.items():
        s = index[digest]
        if (not isinstance(value, str) or not value.strip() or '\0' in value
                or TAG.findall(s) != TAG.findall(value)):
            raise ValueError('译文或变量校验失败，已取消导入。')
        value.encode('utf8')
        if s not in project.d and s != value:
            new[s] = value
    if new:
        project.save(new)
    return new

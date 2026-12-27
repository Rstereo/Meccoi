from pathlib import Path
import json, tempfile, threading, subprocess, sys
from unittest.mock import patch
import adapters, core, operations, formats
with tempfile.TemporaryDirectory() as td:
 root=Path(td)
 core.ROOT=root
 g=root/'游戏 folder'
 game=g/'game';game.mkdir(parents=True)
 exe=g/'My Game.exe';exe.touch()
 assert operations.executable(g)==operations.executable(exe)==exe
 with patch.object(subprocess,'Popen') as start:
  operations.launch(g)
  start.assert_called_once_with([str(exe)],cwd=g)
 lines=['こんにちは！','안녕하세요.','Добро пожаловать!', '水曜日']
 (game/'script.rpy').write_text('\n'.join('e "'+s+'"' for s in lines),'utf8')
 p=adapters.open_game(exe,language='日语')
 assert set(p.q)==set(lines),p.q
 def infer(part,*args):
  if len(part)>1:raise subprocess.TimeoutExpired('test',400)
  return {part[0]:'译文'}
 with patch.object(core,'infer',infer):
  p.translate('test','',threading.Event(),lambda *a:None)
 assert len(p.d)==4
 p.install()
 assert len(operations.coverage(p)[1])==4
 try:operations.clear(p)
 except ValueError:pass
 else:raise AssertionError('installed patch not protected')
 p.uninstall()
 operations.clear(p)
 assert not p.log.exists() and not p.d and (game/'script.rpy').exists()
 with patch.object(core,'infer',side_effect=subprocess.TimeoutExpired('test',400)):
  assert '暂停' in p.translate('test','',threading.Event(),lambda *a:None)
 stop=threading.Event();stop.set()
 with core.translating(stop,lambda *a:None):
  try:core.execute_model([sys.executable,'-c','import time;time.sleep(10)'],60)
  except core.Paused:pass
  else:raise AssertionError('pause')
 print('launch selection, scripts, deletion, patch, timeout and pause OK')
 rpg=root/'data';rpg.mkdir();(root/'js').mkdir();(root/'js/rmmz_core.js').touch()
 f=rpg/'System.json'
 f.write_text(json.dumps(dict(terms=dict(commands=lines))),'utf8')
 p=adapters.open_game(root,language='日语')
 p.save({lines[0]:'你好！'})
 assert not operations.coverage(p)[1]
 p.install()
 p.save({lines[1]:'您好。'})
 assert operations.coverage(p)[1]=={lines[0]}
 p.uninstall()
 operations.clear(p)
 assert p.back.is_dir()
 for lang,key in [('ja','ja-JP'),('ko','ko'),('ru','Russian')]:
  d={key:'Hello','zh':'中文','en':'Hello'}
  out=json.loads(formats.structured(json.dumps(d),'localization',lambda s:'译文',lang))
  assert out==dict(d,**{key:'译文'}),out
  assert 'Hi,译文,你好' in formats.structured('en,'+key+',zh\nHi,Hi,你好\n','localization',lambda s:'译文',lang)
 print('RPG patch coverage and Unity locales OK')

from pathlib import Path
import tempfile, threading
from unittest.mock import patch
import core, adapters

with tempfile.TemporaryDirectory() as td:
 root=Path(td)
 core.ROOT=root
 game=root/'sample'/'game'
 game.mkdir(parents=True)
 exe=game.parent/'Sample.exe'
 exe.touch()
 (game/'aaa.rpy').write_text('e "Later scene."\ne "Existing dialogue."','utf8')
 (game/'intro.rpy').write_text('player "Hello from the intro."\nplay sound "x.mp3"','utf8')
 (game/'screens.rpy').write_text('screen main_menu():\n    textbutton __("Start").upper() action Start()','utf8')
 p=adapters.open_game(exe)
 p.save({'Existing dialogue.':'原译文'})
 calls=[]
 def infer(part,*args):
  calls.extend(part)
  return {} if len(calls)==1 else {k:'译文' for k in part}
 with patch.object(core,'infer',infer):
  p.translate('test','',threading.Event(),lambda *a:None)
 assert calls==['Start','Start','Hello from the intro.','Later scene.'],calls
 assert p.d['Existing dialogue.']=='原译文'
 print('priority OK')

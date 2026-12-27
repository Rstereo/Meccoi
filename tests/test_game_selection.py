from pathlib import Path
import tempfile,time,tkinter as tk
from unittest.mock import patch
import adapters,core,quickplay

with tempfile.TemporaryDirectory() as temp, patch.object(tk.Misc,'mainloop',lambda *a:None):
    core.ROOT=Path(temp)
    for name in ['First','Second']:
        d=core.ROOT/name
        (d/'data').mkdir(parents=True)
        (d/'js').mkdir()
        (d/'js/rmmz_core.js').touch()
        (d/'data/System.json').write_text('{"currencyUnit":"Gold"}')
        exe=d/(name+'.exe')
        exe.touch()
        obj=adapters.open_game(exe)
        obj.save({'Gold':'金币'+name})
        obj.install()
        quickplay.remember(obj.path,exe)
    import app
    app.root.withdraw()
    app.autoplay.set(True)
    assert app.play_btn['state']=='disabled'
    with patch('subprocess.Popen') as launch:
        for name in ['First','Second']:
            menu=app.game_menu
            idx=next(i for i in range(menu.index('end')+1) if menu.entrycget(i,'label').startswith(name))
            menu.invoke(idx)
            assert app.play_btn['state']=='disabled'
            until=time.monotonic()+8
            while app.busy and time.monotonic()<until:
                app.root.update()
                time.sleep(.02)
            assert not app.busy and name in app.current_name.get()
            assert app.project.d=={'Gold':'金币'+name}
            launch.assert_not_called()
            app.play_btn.invoke()
            exe=core.ROOT/name/(name+'.exe')
            launch.assert_called_once_with([str(exe)],cwd=exe.parent)
            launch.reset_mock()
            print(name,'OK')
    app.root.destroy()

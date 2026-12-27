import tempfile
from pathlib import Path
from unittest.mock import patch
import core,adapters,quickplay

with tempfile.TemporaryDirectory() as td:
    core.ROOT=Path(td)
    for kind in ['MV','MZ']:
        base=core.ROOT/('测试 Game '+kind)
        root=base/'www' if kind=='MV' else base
        (root/'js').mkdir(parents=True)
        (root/'data').mkdir()
        (root/'js'/('rpg_core.js' if kind=='MV' else 'rmmz_core.js')).touch()
        (root/'data/System.json').write_text('{"currencyUnit":"Gold"}')
        exe=base/'Game.exe'
        exe.touch()
        obj=adapters.open_game(exe)
        obj.save({'Gold':'金币'})
        obj.install()
        quickplay.remember(obj.path,root)
        assert quickplay.entries()[0][1]==base.name
        with patch('subprocess.Popen') as call:
            quickplay.play(obj.path,exe)
            call.assert_called_once_with([str(exe)],cwd=base)
            exe.rename(base/'Other.exe')
            assert not quickplay.entries()[0][-1]
            (base/'Other.exe').rename(exe)
            obj.uninstall()
            try:quickplay.play(obj.path,exe)
            except ValueError:pass
            else:raise AssertionError('uninstalled game was launched')
            assert call.call_count==1
        print(kind,'OK')

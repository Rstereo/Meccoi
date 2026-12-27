from pathlib import Path
import tempfile, zipfile, json
import adapters, core, patchzip


def refuses(project, path):
    before = dict(project.d)
    try:
        patchzip.import_patch(project, path)
    except ValueError:
        assert before == project.d
    else:
        raise AssertionError('Invalid patch accepted')


with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    core.ROOT = root / 'app'
    for engine in ('RenPy', 'MV', 'MZ'):
        def sample(folder):
            game = root / engine / folder
            game.mkdir(parents=True)
            exe = game / 'Game.exe'
            exe.touch()
            if engine == 'RenPy':
                (game/'game').mkdir()
                (game/'game/script.rpy').write_text('player "Welcome [name]!"\ne "Good morning!"', 'utf8')
            else:
                if engine == 'MV':
                    game = game / 'www'
                (game/'js').mkdir(parents=True)
                (game/'js'/('rpg_core.js' if engine == 'MV' else 'rmmz_core.js')).touch()
                (game/'data').mkdir()
                (game/'data/System.json').write_text('{}')
                (game/'data/Items.json').write_text(json.dumps([None,{'name':'Welcome [name]!', 'description':'Good morning!'}]))
            return adapters.open_game(exe)
        a, b = sample('sender'), sample('receiver')
        a.save({'Welcome [name]!':'欢迎你，[name]！','Good morning!':'早上好！'})
        b.save({'Good morning!':'早安！'})
        path = root/'patch.zip'
        assert patchzip.export_patch(a, path) == 2
        with zipfile.ZipFile(path) as z:
            assert len(z.namelist()) == 3 and not z.testzip()
            assert patchzip.URL.encode() in z.read('Meccoi-GitHub.html')
            raw = z.read('patch.json')
            assert b'Welcome' not in raw and b'sender' not in raw
        bad = root/'invalid.zip'
        with zipfile.ZipFile(bad, 'w') as z:
            z.writestr('patch.json', raw.replace(b'[name]',b'[changed]'))
        refuses(b, bad)
        b.q['Other game'] = ''
        refuses(b, path)
        del b.q['Other game']
        assert len(patchzip.import_patch(b, path)) == 1
        assert not patchzip.import_patch(b, path)
        assert b.d['Good morning!'] == '早安！'
        b.install()
        refuses(b, path)
        b.uninstall()
        print(engine, 'portable patch OK')

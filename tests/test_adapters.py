import tempfile,sys,json,threading
from pathlib import Path
import core,adapters
from formats import detect
from unittest.mock import patch
import shutil
with tempfile.TemporaryDirectory() as td:
    base=Path(td).resolve()
    core.ROOT=base/'App';core.ROOT.mkdir()
    for kind,script in [('MV','rpg_core.js'),('MZ','rmmz_core.js')]:
        folder=base/kind;game=folder/'www' if kind=='MV' else folder
        data=game/'data';data.mkdir(parents=True);(game/'js').mkdir();(game/'js'/script).touch()
        exe=folder/'Game.exe';exe.touch()
        def dump(f,x):(data/(f+'.json')).write_text(json.dumps(x),encoding='utf8')
        dump('System',{'gameTitle':'Save title','currencyUnit':'Gold','terms':{'commands':['Attack','Guard']},'switches':['Do not touch']})
        dump('Items',[None,{'name':'Potion','description':'Restore HP','note':'<code>Secret</code>','iconIndex':2}])
        line=r'Welcome \N[1]! \C[3]';choices=['Go','Leave']
        rows=[dict(code=i,parameters=x) for i,x in [(101,['face',0,0,2,'Alice']),(401,[line]),(102,[choices,0]),(402,[0,'Go']),(355,['alert("secret")']),(405,['Slow text'])]]
        dump('Map001',dict(displayName='Forest',events=[None,dict(pages=[dict(list=rows)])]))
        dump('CommonEvents',[None,dict(list=rows)])
        dump('Troops',[None,dict(pages=[dict(list=rows)])])
        before={p:p.read_bytes() for p in data.glob('*')}
        for arg in [exe,game,data,folder]:assert detect(arg)==('RPG Maker '+kind,game)
        obj=adapters.open_game(exe)
        assert not obj.errors and len(obj.q)==11,(len(obj.q),obj.q)
        assert core.TAG.findall(line)==[r'\N[1]',r'\C[3]']
        prot,info=core.protect(line)
        assert core.restore(line,'欢迎 @1@！ @2@',info)==r'欢迎 \N[1]！ \C[3]'
        assert core.restore(line,'欢迎！',info)==None
        d={s:'译文'+str(j) for j,s in enumerate(obj.q)}
        d[line]=r'欢迎 \N[1]！ \C[3]'
        seen=[]
        def infer(batch,style,prev,terms,model):
            seen.append((style,terms,model));assert len({core.role_for(s,obj.roles.get(s)) for s in batch})==1;return {k:d[k] for k in batch}
        with patch.object(core,'infer',infer):
            obj.translate('风格','术语',threading.Event(),lambda *a:None,Path('new.gguf'))
        assert {t[0] for t in seen}=={'风格',*core.UI_STYLES.values()} and all(t[1:]==('术语',Path('new.gguf')) for t in seen)
        obj.install()
        assert len(obj.manifest())==5
        changed=core.read(data/'Map001.json')['events'][1]['pages'][0]['list']
        assert changed[1]['parameters'][0]==d[line] and changed[2]['parameters'][0][0]==changed[3]['parameters'][1] and changed[4]==rows[4]
        assert core.read(data/'System.json')['gameTitle']=='Save title'
        reloaded=adapters.open_game(data)
        assert reloaded.d==d
        item=data/'Items.json';prev=item.read_bytes();item.write_bytes(prev+b'\n')
        try:reloaded.uninstall()
        except ValueError:pass
        else:raise AssertionError('external modification ignored')
        item.write_bytes(prev);reloaded.uninstall()
        assert all(p.read_bytes()==orig for p,orig in before.items())
        print(kind,'ok',len(obj.q),'entries',len(before),'files',flush=True)
    ren=base/'test'/'game';ren.mkdir(parents=True)
    (ren/'script.rpy').write_text('label start:\n    "Hello, world!"\n    return\n',encoding='utf8')
    project=adapters.open_game(ren)
    assert project.engine=='Ren’Py' and 'Hello, world!' in project.q
    project.install();project.uninstall();print('Renpy OK')



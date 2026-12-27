from core import *
import operations,formats,quickplay,patchzip
from tkinterdnd2 import DND_FILES,TkinterDnD
from adapters import open_game,DataProject
import threading,queue,tkinter as tk,traceback
from tkinter import ttk,filedialog,messagebox
styles={'剧情对白':'这是一部视觉小说。口语自然，符合人物情绪，保留笑点和语气。','成人向':'成人向恋爱视觉小说。对白自然，忠实保留原作亲密、暧昧或露骨的程度，不增删情节。','通用游戏':'按游戏语境翻译。菜单、任务、选项简洁，专有名词保持一致。'}
SAMPLE="You're still energetic, huh?"
examples={'剧情对白':'你还挺有精神的嘛？','成人向':'怎么，还这么有精力呀～？','通用游戏':'你还有不少精力啊。'}
model=selected_model()
def model_name():
 return '默认   ·   HY-MT1.5-1.8B   /   Q4_K_M' if model==DEFAULT_MODEL else model.name+'   ·   '+str(model.parent)
def change_model(path=None):
 global model
 if not path:
  path=filedialog.askopenfilename(title='选择本地 GGUF 指令或翻译模型',filetypes=[('GGUF 模型','*.gguf')])
 if not path:return
 try:model=save_model(path)
 except (ValueError,OSError) as e:
  messagebox.showerror('无法切换模型',str(e));return
 model_text.set(model_name())
 info.set('已切换模型。仅翻译尚未完成的条目，已有译文保留。')
 highlight()
def highlight(*args):
 for name,group in previews.items():
  on=name==mode.get()
  group[0].config(bg='#dceafe' if on else '#ffffff')
  for w in group[1:]:w.config(bg='#dceafe' if on else '#ffffff',fg=blue if on else '#506584')
 result.set('选择风格可对照示例，点击右侧按钮查看模型实际译文。')
def try_sample():
 current=model;style=styles[mode.get()];glossary=terms.get()
 result.set('正在用所选模型试译…')
 def task():
  out=infer([SAMPLE],style,terms=glossary,model=current)
  if SAMPLE not in out:raise ValueError('模型未返回可识别的中文译文，请换用兼容的 GGUF 指令模型。')
  events.put(('sample',out[SAMPLE],None))
 run('sample',task)
events=queue.Queue()
stop=threading.Event()
project=None;busy=False
def pick():
 p=filedialog.askdirectory(title='选择游戏根目录')
 if p:load(p)
def exe():
 p=filedialog.askopenfilename(title='选择游戏主程序',filetypes=[('游戏程序','*.exe')])
 if p:load(p)
def dropped(event):
 if busy:
  info.set('请等待当前操作完成后再拖入。');return 'refuse_drop'
 paths=root.tk.splitlist(event.data)
 if len(paths)!=1 or not (Path(paths[0]).is_dir() or (Path(paths[0]).is_file() and Path(paths[0]).suffix.lower()=='.exe')):
  messagebox.showinfo('拖入游戏','请一次拖入一个游戏 EXE 或目录。');return 'refuse_drop'
 load(paths[0],autoplay.get());return 'copy'
def launch_game():
 if not project or busy=='patch':return
 try:
  selected=location.get()
  if not operations.executable(selected) and project.installed() and (project.path/'launch.json').exists():
   selected=quickplay.resolve_entry(project.path,Path(read(project.path/'launch.json')['exe']))
  operations.launch(selected)
 except (OSError,ValueError,KeyError,TypeError) as err:messagebox.showerror('启动游戏',str(err))
def erase():
 if project.installed():
  messagebox.showinfo('删除译文','请先退出游戏并卸载补丁，再删除项目译文。');return
 if not messagebox.askyesno('删除译文',f'删除这个项目所有语言的译文和复核记录？此操作无法撤销。\n\n{project.game}\n\n游戏文件、存档和资源备份会保留。',default='no'):return
 try:operations.clear(project)
 except (ValueError,OSError) as err:messagebox.showerror('删除失败',str(err));return
 table.delete(*table.get_children());progress();info.set('项目译文已删除，可重新翻译。')
def inspect_game():
 path=location.get();lang=source.get()
 def task():
  obj=open_game(path,lambda name:events.put(('scanning',name,None)),lang)
  summary=operations.report(obj)
  events.put(('loaded',obj,len(obj.errors)))
  events.put(('report',summary,None))
 run('check',task)
def load(p,play=False):
 if busy:return
 lang=source.get()
 global project
 project=None;header.set('自动识别引擎');hint.set('扫描不会修改原游戏。');location.set(p);table.delete(*table.get_children());info.set('正在读取脚本…');progress()
 def task():
  obj=open_game(p,lambda name:events.put(('scanning',name,None)),lang)
  events.put(('loaded',obj,len(obj.errors)))
  if play:events.put(('play',None,None))
 run('scan',task)
def run(mode,fn):
 global busy
 busy=mode;stop.clear();controls()
 def task():
  try:fn()
  except subprocess.TimeoutExpired:
   events.put(('error','模型响应超时，请稍后重试或切换较小模型。',None))
  except Exception as e:
   (ROOT/'error.log').write_text(traceback.format_exc(),encoding='utf8')
   events.put(('error',str(e),None))
  finally:events.put(('end',None,None))
 threading.Thread(target=task,daemon=True).start()
def controls():
 menu_button.config(state='disabled' if busy or game_menu.index('end') is None else 'normal')
 if project:
  path=Path(location.get())
  name=path.stem if path.suffix.lower()=='.exe' and path.stem.lower() not in ('game','nw','launcher') else (project.game.parent if project.game.name in ('game','www') else project.game).name
  current_name.set('当前游戏    '+name)
 else:current_name.set('正在加载汉化项目…' if busy=='scan' else '请从右侧选择游戏，或拖入游戏 EXE')
 for b in [folder,program,auto_btn,install,remove,export_btn,import_btn,openfolder,check_btn,clear_btn,play_btn,terms,pickmodel,resetmodel,trial]:
  b.config(state='disabled' if busy or (not project and b in (install,remove,export_btn,import_btn,openfolder,check_btn,clear_btn,play_btn)) else 'normal')
 if project and busy=='translate':play_btn.config(state='normal')
 langbox.config(state='disabled' if busy else 'readonly')
 choice.config(state='disabled' if busy else 'readonly')
 start.config(text='暂停翻译' if busy=='translate' else '开始 / 继续翻译',state='normal' if busy=='translate' or (project and not busy) else 'disabled')
def progress():
 n=len(project.d) if project else 0;m=len(project.q) if project else 0
 bar['value']=100*n/max(1,m)
 count.set(f'{n:,} / {m:,} 条    {100*n/max(1,m):.1f}%')
def add(rows):
 for k,v in rows:
  table.insert('',0,values=(k.replace('\n',' ')[:150],v.replace('\n',' ')[:150]))
 for i in table.get_children()[100:]:table.delete(i)
def select_saved(folder_path,exe):
 if busy:return
 try:
  selected=quickplay.resolve_entry(folder_path,exe)
 except (ValueError,OSError) as err:
  messagebox.showerror('加载汉化项目',str(err))
  refresh_games()
  return
 load(str(selected),play=False)

def refresh_games():
 game_menu.delete(0,'end')
 items=quickplay.entries()
 menu_button.config(text=f'全部游戏 ({len(items)})',state='disabled' if busy or not items else 'normal')
 for _,name,directory,exe,valid in items:
  game_menu.add_command(label=f'{name}   ·   {exe}'+('' if valid else '  [不可用]'),
     command=lambda f=directory,x=exe:select_saved(f,x),state='normal' if valid else 'disabled')

def sync_shortcut():
 try:
  if project.installed():quickplay.remember(project.path,location.get())
  else:(project.path/'launch.json').unlink(missing_ok=True)
 except (OSError,ValueError,TypeError,KeyError):
  hint.set('未能记录快捷启动，请检查路径并拖入对应的游戏 EXE。')
 refresh_games()

def poll():
 while not events.empty():
  global project,busy
  action,x,y=events.get()
  if action=='scanning':info.set('处理中   '+x[-56:])
  if action=='play':launch_game()
  if action=='notice':messagebox.showinfo(x,y)
  if action=='report':messagebox.showinfo('汉化程度',x)
  if action=='loaded':
   table.delete(*table.get_children())
   project=x
   header.set(x.engine+'    /    离线汉化')
   hint.set('退出游戏后安装。新增译文需卸载补丁后重新安装，卸载保留进度。' if isinstance(x,DataProject) else 'Ren’Py 支持先安装再翻译，后续译文自动同步。')
   info.set(('已安装补丁' if x.installed() else '已扫描，尚未安装补丁')+('    ·    跳过 %d 个文件，详见 scan.json'%y if y else ''))
   add(list(x.d.items())[-70:] or [(s,'等待翻译') for s in list(x.q)[:12]][::-1])
   progress()
  if action=='status':
   info.set(x)
   if y:add(list(y.items())[-100:])
   progress()
  if action=='sample':result.set('实际试译    '+x)
  if action=='error':
   if busy=='sample':result.set('试译未成功，可切回默认模型。')
   info.set('操作未完成，详见 error.log');messagebox.showerror('Meccoi',x[:350])
  if action=='end':
   if project and busy in ('patch','scan','check'):sync_shortcut()
   busy=False;controls()
 root.after(200,poll)
def begin():
 if busy:
  stop.set();info.set('正在暂停，已完成的译文会保留。');return
 style=styles[mode.get()];glossary=terms.get();current=model
 def task():
  result=project.translate(style,glossary,stop,lambda x,y:events.put(('status',x,y)),model=current)
  events.put(('status',result,None))
 run('translate',task)
def transfer(exporting):
 if busy or not project:return
 opts=dict(parent=root,filetypes=[('Meccoi 补丁','*.zip')],defaultextension='.zip')
 if exporting:
  name=current_name.get().split('    ',1)[-1]
  path=filedialog.asksaveasfilename(title='导出补丁',initialfile=name+'-Meccoi.zip',**opts)
 else:
  path=filedialog.askopenfilename(title='导入补丁',**opts)
 if not path:return
 def task():
  if exporting:
   n=patchzip.export_patch(project,path)
   msg=f'已导出 {n} 条译文，附安装说明和 GitHub 网页。'
   events.put(('status',msg,None))
   events.put(('notice','导出补丁',msg+'\n'+path))
  else:
   rows=patchzip.import_patch(project,path)
   msg=f'已导入 {len(rows)} 条，保留本地译文。请点击「安装补丁」。'
   events.put(('status',msg,rows))
   events.put(('notice','导入补丁',msg))
 info.set('正在导出补丁…' if exporting else '正在校验补丁…')
 run('transfer',task)
def patch(delete=False):
 if isinstance(project,DataProject):
  if not delete and (not project.d or project.installed()):
   messagebox.showinfo('安装提示','已有补丁，请先卸载再重新安装。' if project.installed() else '请先翻译，暂停或完成后再安装。');return
  text='请先退出游戏。\n\n'
  if delete:text+='将从备份恢复原资源，项目翻译进度会保留。'
  else:
   text+='将使用已完成的 %d 条译文。受影响的文件将先备份并校验，再写入游戏。请保留项目目录。'%len(project.d)
   if project.unity:text+='\n游戏内请切换到相应的原文语言。游戏的资源校验或字体可能导致补丁无法加载或中文缺字。'
  if not messagebox.askokcancel(project.engine+'  ·  '+('还原资源' if delete else '安装汉化'),text+'\n\n'+str(project.game)):return
  def work():
   if delete:project.uninstall()
   else:project.install()
   events.put(('status','原文件已恢复，进度已保留。' if delete else '已备份并安装。后续新增译文需重新安装。',None))
  run('patch',work);return
 if not messagebox.askokcancel('卸载补丁' if delete else '安装补丁','请先退出游戏。\n\n'+('只移除本工具安装的补丁，保留翻译进度。' if delete else '在此目录添加简体中文补丁。后续译文会自动同步，游戏内请选择原文语言。')+'\n\n'+str(project.target)):return
 def task():
  if delete:project.uninstall()
  else:project.install()
  events.put(('status','已卸载，翻译进度保留' if delete else '补丁已安装，后续译文自动同步。',None))
 run('patch',task)
def close():
 if busy:
  if busy=='translate':stop.set()
  info.set('正在安全停止，请等待当前批次结束…');root.after(600,close);return
 root.destroy()
root=TkinterDnD.Tk()
icon_path=(Path(sys._MEIPASS) if getattr(sys,'frozen',False) else ROOT)/'assets'/'Meccoi.ico'
if icon_path.exists():root.iconbitmap(default=str(icon_path))
root.title('Meccoi   /   多引擎汉化助手');root.geometry('930x'+str(min(790,root.winfo_screenheight()-85)));root.minsize(900,610)
root.configure(bg='#f4f6fa')
root.option_add('*Font',('Microsoft YaHei UI',10))
steel='#182941';blue='#215cc8';paper='#f4f6fa'
sty=ttk.Style();sty.theme_use('clam')
sty.configure('Treeview',rowheight=30,background='white',fieldbackground='white',foreground=steel,borderwidth=0)
sty.configure('Treeview.Heading',background='#e1e8f3',foreground=steel,padding=6)
sty.configure('Horizontal.TProgressbar',background=blue,troughcolor='#dbe3ef',borderwidth=0)
def label(parent,s,size=10,bg=paper,fg=steel):
 return tk.Label(parent,text=s,bg=bg,fg=fg,font=('Microsoft YaHei UI',size,'bold' if size>11 else 'normal'))
def button(parent,s,fn,primary=False):
 return tk.Button(parent,text=s,command=fn,relief='flat',bg=blue if primary else '#e1e8f3',fg='white' if primary else steel,padx=9,pady=6,cursor='hand2')
head=tk.Frame(root,bg=steel,padx=24,pady=12);head.pack(fill='x')
label(head,'Meccoi',17,steel,'white').pack(side='left')
header=tk.StringVar(value='Ren’Py   /   RPG Maker MV · MZ   /   Unity');tk.Label(head,textvariable=header,bg=steel,fg='#cedcf0').pack(side='right')
main=tk.Frame(root,bg=paper);main.pack(fill='both',expand=True,padx=24,pady=17)
def row():
 r=tk.Frame(main,bg=paper);r.pack(fill='x',pady=(0,9));return r
games=row()
play_btn=button(games,'▶  启动当前游戏',launch_game,True);play_btn.pack(side='left')
menu_button=ttk.Menubutton(games,text='全部游戏')
game_menu=tk.Menu(menu_button,tearoff=False)
menu_button.configure(menu=game_menu);menu_button.pack(side='right')
current_name=tk.StringVar()
tk.Label(games,textvariable=current_name,bg=paper,fg=steel,anchor='w').pack(side='left',fill='x',expand=True,padx=12)
refresh_games()
r=row();location=tk.StringVar(value='拖入游戏 EXE 或文件夹，自动扫描')
folder=button(r,'选择目录',pick);folder.pack(side='left')
program=button(r,'选择 EXE',exe);program.pack(side='left',padx=7)
autoplay=tk.BooleanVar(value=False)
auto_btn=ttk.Checkbutton(r,text='拖入后启动游戏',variable=autoplay);auto_btn.pack(side='right',padx=(8,0))
ttk.Entry(r,textvariable=location,state='readonly').pack(side='left',fill='x',expand=True,ipady=4)
r=row();label(r,'本地模型').pack(side='left')
model_text=tk.StringVar(value=model_name())
ttk.Entry(r,textvariable=model_text,state='readonly').pack(side='left',fill='x',expand=True,padx=9,ipady=4)
pickmodel=button(r,'更换模型',change_model);pickmodel.pack(side='left')
resetmodel=button(r,'恢复默认',lambda:change_model(DEFAULT_MODEL));resetmodel.pack(side='left',padx=(7,0))
r=row();label(r,'原文').pack(side='left')
source=tk.StringVar(value='自动')
langbox=ttk.Combobox(r,state='readonly',values=list(formats.LANGUAGES),textvariable=source,width=9)
langbox.pack(side='left',padx=7)
langbox.bind('<<ComboboxSelected>>',lambda e:load(location.get()) if not busy and Path(location.get()).exists() else None)
label(r,'翻译风格').pack(side='left');mode=tk.StringVar(value='剧情对白')
choice=ttk.Combobox(r,state='readonly',values=list(styles),textvariable=mode,width=11);choice.pack(side='left',padx=9)
label(r,'术语提示（可选）').pack(side='left');terms=ttk.Entry(r);terms.pack(side='left',fill='x',expand=True,padx=(5,0))
r=row();label(r,'风格示例     '+SAMPLE,11,fg=steel).pack(side='left')
label(r,'对白用所选风格，菜单和选项自动精简',9,fg='#506584').pack(side='right')
r=row();previews={}
for col,(name,example) in enumerate(examples.items()):
 r.columnconfigure(col,weight=1,uniform='style')
 frame=tk.Frame(r,bg='white',pady=6,cursor='hand2')
 frame.grid(row=0,column=col,sticky='ew',padx=(0 if not col else 4,0 if col==2 else 4))
 title=label(frame,name,9,bg='white');title.pack()
 value=label(frame,example,10,bg='white');value.pack()
 previews[name]=(frame,title,value)
 for child in previews[name]:child.bind('<Button-1>',lambda e,n=name:mode.set(n) if not busy else None)
r=row();result=tk.StringVar()
trial=button(r,'试译这句',try_sample);trial.pack(side='right')
tk.Label(r,textvariable=result,bg=paper,fg=blue,anchor='w').pack(side='left',fill='x',expand=True)
mode.trace_add('write',highlight);highlight()
r=row();start=button(r,'开始 / 继续翻译',begin,True);start.pack(side='left')
install=button(r,'安装补丁',patch);install.pack(side='left',padx=7)
remove=button(r,'卸载补丁',lambda:patch(True));remove.pack(side='left')
export_btn=button(r,'导出补丁',lambda:transfer(True));export_btn.pack(side='left',padx=5)
import_btn=button(r,'导入补丁',lambda:transfer(False));import_btn.pack(side='left')
check_btn=button(r,'检测汉化率',inspect_game);check_btn.pack(side='left',padx=5)
clear_btn=button(r,'删除译文',erase);clear_btn.pack(side='left')

openfolder=button(r,'项目文件夹',lambda:os.startfile(str(project.path)));openfolder.pack(side='right')
r=row();info=tk.StringVar(value='仅扫描脚本，点击安装后才会写入游戏目录。');count=tk.StringVar()
tk.Label(r,textvariable=info,bg=paper,fg=steel).pack(side='left')
tk.Label(r,textvariable=count,bg=paper,fg=blue).pack(side='right')
bar=ttk.Progressbar(main);bar.pack(fill='x',pady=(0,12))
table=ttk.Treeview(main,columns=['original','zh'],show='headings',height=6)
for k,t in [('original','原文'),('zh','简体中文  ·  最近译文')]:
 table.heading(k,text=t,anchor='w');table.column(k,width=330)
table.pack(fill='both',expand=True)
hint=tk.StringVar(value='选择游戏后加载汉化项目，点击左上角按钮启动。翻译时可息屏，请勿手动休眠。');tk.Label(main,textvariable=hint,bg=paper,fg='#506584').pack(anchor='w',pady=(10,0))
root.drop_target_register(DND_FILES)
root.dnd_bind('<<Drop>>',dropped)
controls();progress();poll();root.protocol('WM_DELETE_WINDOW',close)
if '--smoke' in sys.argv:
 try:
  import unitydata,UnityPy
  if len(sys.argv)>2:
   demo=open_game(sys.argv[2])
   assert len(demo.q)>1
   (ROOT/'engine-test.txt').write_text(demo.engine+' '+str(len(demo.q)))
  assert (BIN/'model.gguf').exists()
  assert root.title().startswith('Meccoi') and icon_path.is_file()
  root.withdraw()
  for name in styles:
   mode.set(name);root.update_idletasks()
   assert previews[name][2].cget('text')==examples[name] and previews[name][0].cget('bg')=='#dceafe'
  assert trial['state']=='normal' and pickmodel['state']=='normal'
  (ROOT/'smoke.txt').write_text('OK');root.destroy()
 except Exception:
  (ROOT/'smoke-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.exit(2)
else:
 if len(sys.argv)>1:root.after(220,lambda:load(sys.argv[1]))
 root.mainloop()


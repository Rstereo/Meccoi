from core import *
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
def load(p):
 global project
 project=None;header.set('自动识别引擎');hint.set('扫描不会修改原游戏。');location.set(p);table.delete(*table.get_children());info.set('正在读取脚本…');progress()
 def task():
  obj=open_game(p,lambda name:events.put(('scanning',name,None)))
  events.put(('loaded',obj,len(obj.errors)))
 run('scan',task)
def run(mode,fn):
 global busy
 busy=mode;stop.clear();controls()
 def task():
  try:fn()
  except Exception as e:
   (ROOT/'error.log').write_text(traceback.format_exc(),encoding='utf8')
   events.put(('error',str(e),None))
  finally:events.put(('end',None,None))
 threading.Thread(target=task,daemon=True).start()
def controls():
 for b in [folder,program,install,remove,openfolder,terms,pickmodel,resetmodel,trial]:
  b.config(state='disabled' if busy or (not project and b in (install,remove,openfolder)) else 'normal')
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
def poll():
 while not events.empty():
  global project,busy
  action,x,y=events.get()
  if action=='scanning':info.set('处理中   '+x[-56:])
  if action=='loaded':
   project=x
   header.set(x.engine+'    /    离线汉化')
   hint.set('退出游戏后安装。新增译文需卸载补丁后重新安装，卸载保留进度。' if isinstance(x,DataProject) else 'Ren’Py 支持先安装再翻译，后续译文自动同步。')
   info.set(('已安装补丁' if x.installed() else '已扫描，尚未安装补丁')+('    ·    跳过 %d 个文件，详见 scan.json'%y if y else ''))
   add(list(x.d.items())[-70:] or [(s,'等待翻译') for s in list(x.q)[:12]][::-1])
   progress()
  if action=='status':
   info.set(x)
   if y:add(y.items())
   progress()
  if action=='sample':result.set('实际试译    '+x)
  if action=='error':
   if busy=='sample':result.set('试译未成功，可切回默认模型。')
   info.set('操作未完成，详见 error.log');messagebox.showerror('Meccoi',x[:350])
  if action=='end':busy=False;controls()
 root.after(200,poll)
def begin():
 if busy:
  stop.set();info.set('本批完成后暂停，进度会自动保存。');return
 style=styles[mode.get()];glossary=terms.get();current=model
 def task():
  result=project.translate(style,glossary,stop,lambda x,y:events.put(('status',x,y)),model=current)
  events.put(('status',result,None))
 run('translate',task)
def patch(delete=False):
 if isinstance(project,DataProject):
  if not delete and (not project.d or project.installed()):
   messagebox.showinfo('安装提示','已有补丁，请先卸载再重新安装。' if project.installed() else '请先翻译，暂停或完成后再安装。');return
  text='请先退出游戏。\n\n'
  if delete:text+='将从备份恢复原资源，项目翻译进度会保留。'
  else:
   text+='将使用已完成的 %d 条译文。受影响的文件将先备份并校验，再写入游戏。请保留项目目录。'%len(project.d)
   if project.unity:text+='\nUnity 资源表优先使用英语。游戏的资源校验或字体可能导致补丁无法加载或中文缺字。'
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
root=tk.Tk()
icon_path=(Path(sys._MEIPASS) if getattr(sys,'frozen',False) else ROOT)/'assets'/'Meccoi.ico'
if icon_path.exists():root.iconbitmap(default=str(icon_path))
root.title('Meccoi   /   多引擎汉化助手');root.geometry('930x'+str(min(790,root.winfo_screenheight()-85)));root.minsize(800,610)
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
 return tk.Button(parent,text=s,command=fn,relief='flat',bg=blue if primary else '#e1e8f3',fg='white' if primary else steel,padx=13,pady=6,cursor='hand2')
head=tk.Frame(root,bg=steel,padx=24,pady=12);head.pack(fill='x')
label(head,'Meccoi',17,steel,'white').pack(side='left')
header=tk.StringVar(value='Ren’Py   /   RPG Maker MV · MZ   /   Unity');tk.Label(head,textvariable=header,bg=steel,fg='#cedcf0').pack(side='right')
main=tk.Frame(root,bg=paper);main.pack(fill='both',expand=True,padx=24,pady=17)
def row():
 r=tk.Frame(main,bg=paper);r.pack(fill='x',pady=(0,12));return r
r=row();location=tk.StringVar(value='选择游戏目录，或选择游戏主程序')
folder=button(r,'选择目录',pick);folder.pack(side='left')
program=button(r,'选择 EXE',exe);program.pack(side='left',padx=7)
ttk.Entry(r,textvariable=location,state='readonly').pack(side='left',fill='x',expand=True,ipady=4)
r=row();label(r,'本地模型').pack(side='left')
model_text=tk.StringVar(value=model_name())
ttk.Entry(r,textvariable=model_text,state='readonly').pack(side='left',fill='x',expand=True,padx=9,ipady=4)
pickmodel=button(r,'更换模型',change_model);pickmodel.pack(side='left')
resetmodel=button(r,'恢复默认',lambda:change_model(DEFAULT_MODEL));resetmodel.pack(side='left',padx=(7,0))
r=row();label(r,'翻译风格').pack(side='left');mode=tk.StringVar(value='剧情对白')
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
openfolder=button(r,'项目文件夹',lambda:os.startfile(str(project.path)));openfolder.pack(side='right')
r=row();info=tk.StringVar(value='仅扫描脚本，点击安装后才会写入游戏目录。');count=tk.StringVar()
tk.Label(r,textvariable=info,bg=paper,fg=steel).pack(side='left')
tk.Label(r,textvariable=count,bg=paper,fg=blue).pack(side='right')
bar=ttk.Progressbar(main);bar.pack(fill='x',pady=(0,12))
table=ttk.Treeview(main,columns=['original','zh'],show='headings',height=6)
for k,t in [('original','原文'),('zh','简体中文  ·  最近译文')]:
 table.heading(k,text=t,anchor='w');table.column(k,width=330)
table.pack(fill='both',expand=True)
hint=tk.StringVar(value='选择主程序或游戏目录，自动识别引擎。');tk.Label(main,textvariable=hint,bg=paper,fg='#506584').pack(anchor='w',pady=(10,0))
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


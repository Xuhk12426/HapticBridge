#!/usr/bin/env python3
"""Only normal bounded game UI actions on an isolated X display. No memory,
console commands, arbitrary shell, source changes, or network actions."""
import json,pathlib,re,subprocess,sys,time,os
run=pathlib.Path(sys.argv[1]);actions=json.loads((run/'ui-command.active').read_text())
if not isinstance(actions,list) or not 1<=len(actions)<=20:raise ValueError('action count')
keys={'Escape','Return','space','w','a','s','d','Left','Right','Up','Down','Shift_L','F9','F11','F6','F3','m','z','r','Home','Alt_L','F4','ctrl+a','BackSpace','Insert','Delete','e','y','n'}
def xd(*args):
 env=os.environ.copy();root=env.get('HB_X11_ROOT');exe='xdotool'
 if root:exe=str(pathlib.Path(root)/'usr/bin/xdotool');env['LD_LIBRARY_PATH']=str(pathlib.Path(root)/'usr/lib/x86_64-linux-gnu')
 return subprocess.run([exe,*args],env=env,check=True,timeout=8,capture_output=True,text=True).stdout.strip()
for a in actions:
 if not isinstance(a,list) or not a or not all(isinstance(x,str) and len(x)<=80 for x in a):raise ValueError('action syntax')
 op=a[0];v=a[1:];print(json.dumps({'utc_ms':time.time_ns()//1_000_000,'action':a}),flush=True)
 if op=='focus':
  if len(v)!=1 or not re.fullmatch(r'[\w .-]{1,80}',v[0]):raise ValueError('exact window name needed')
  ids=xd('search','--onlyvisible','--name','^'+re.escape(v[0])+'$').splitlines()
  if len(ids)!=1 or not ids[0].isdigit():raise ValueError('expected one visible game window')
  xd('windowfocus','--sync',ids[0]);actual=xd('getwindowfocus','getwindowname')
  if actual!=v[0]:raise ValueError('focus failed');
  print('focused',actual,flush=True)
 elif op=='screenshot':
  if len(v)!=1 or not re.fullmatch(r'[a-zA-Z0-9_-]{1,60}',v[0]):raise ValueError('screenshot filename')
  subprocess.run(['import','-window','root',str(run/(v[0]+'.png'))],check=True,timeout=8)
 elif op=='sleep':
  if len(v)!=1 or not 0<=float(v[0])<=10:raise ValueError('bounded sleep')
  time.sleep(float(v[0]))
 elif op=='type':
  if len(v)!=1 or not re.fullmatch(r'[a-zA-Z0-9_./ -]{1,80}',v[0]):raise ValueError('bounded plain UI text')
  xd('type','--clearmodifiers','--',v[0])
 elif op=='key':
  if len(v)!=1 or v[0] not in keys:raise ValueError('key')
  xd('key',v[0])
 elif op=='hold':
  if len(v)!=2 or v[0] not in keys or not .1<=float(v[1])<=10:raise ValueError('hold')
  xd('keydown',v[0]);
  try:time.sleep(float(v[1]))
  finally:xd('keyup',v[0])
 elif op in ('click','double'):
  if len(v)!=2 or not all(x.isdigit() for x in v) or not (0<=int(v[0])<960 and 0<=int(v[1])<540):raise ValueError('position')
  xd('mousemove',*v)
  for i in range(2 if op=='double' else 1):
   xd('mousedown','1');time.sleep(.12);xd('mouseup','1')
   if i==0 and op=='double':time.sleep(.12)

 else:raise ValueError('unsupported action')
 print(json.dumps({'complete_utc_ms':time.time_ns()//1_000_000,'op':op}),flush=True)

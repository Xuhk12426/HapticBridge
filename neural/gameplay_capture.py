"""Authorized local gameplay capture with sample-aligned WebAudio role taps.

Game code runs its real simulation and normal controls. Taps record the actual
post-mixer game audio, plus optional independent licensed speech/music buses.
No visual labels are treated as acoustic targets. Original game audio is left
unchanged outside the isolated research browser.
"""
import os,argparse,base64,hashlib,http.server,threading,functools,time,json,math,gzip
from urllib.parse import urlsplit,unquote
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from local_guard import atomic,digest,read
from semantic_train import corpus
from semantic_render import run,PROFILE
from teacher_source_conditioned import CLIP,CONTEXT,CENTER,RATE,pcm
from final_mixture_eval import assess,render_frozen_panel
from teacher_learning_gate import summarize

HOOK=r"""
(() => {
 const orig = AudioNode.prototype.connect;
 const roleMap=new WeakMap();
 const oldMedia=AudioContext.prototype.createMediaElementSource;
 AudioContext.prototype.createMediaElementSource=function(el){
   const path=new URL(el.currentSrc||el.src,location.href).pathname;
   if(path!=="/assets/music/play.ogg")throw Error("unreviewed game media role: "+path);
   const src=oldMedia.call(this,el);roleMap.set(src,2);return src;
 };
 const link=(s,d,...args)=>orig.call(s,d,...args);
 AudioNode.prototype.connect=function(dest,...args){
   const c=this.context;
   if(dest!==c.destination || !c.createScriptProcessor){
     if(roleMap.has(this)&&dest instanceof AudioNode)roleMap.set(dest,roleMap.get(this));
     return link(this,dest,...args);
   }
   if(!window.hbCapture){
     const buses=Array.from({length:3},()=>c.createGain());
     const mix=c.createGain();mix.channelCount=2;mix.channelCountMode='explicit';mix.channelInterpretation='speakers'; for(const b of buses) { b.channelCount=2;b.channelCountMode='explicit';b.channelInterpretation='speakers';link(b,mix); }
     // Connect audible mix and identical pre-output sample capture. Never
     // place capture callbacks in the game's own DSP chain.
     link(mix,c.destination);
     const merger=c.createChannelMerger(8);
     [...buses,mix].forEach((b,i)=>{
       const splitter=c.createChannelSplitter(2);link(b,splitter);
       link(splitter,merger,0,i*2);link(splitter,merger,1,i*2+1);
     });
     // AudioWorklet currentFrame is the audio sample clock, unlike
     // ScriptProcessor callback/playbackTime, which can jump under CPU load.
     let seq=0, inflight=0, dropped=0, ready=false;
     const cap=window.hbCapture={ctx:c,buses,mix,overlays:[],status:()=>({seq,dropped,inflight,ready,rate:c.sampleRate,time:c.currentTime})};
     const code=`class HBRecorder extends AudioWorkletProcessor {
       constructor(){super();this.n=0;this.buf=new Float32Array(4096*8);this.frame=0;}
       process(inputs,outputs){
         const channels=inputs[0];if(channels.length!==8)return true;
         let n=channels[0].length;
         for(let i=0;i<n;i++){
           if(this.n===0)this.frame=currentFrame+i;
           for(let ch=0;ch<8;ch++)this.buf[this.n*8+ch]=channels[ch][i];
           if(++this.n===4096){this.port.postMessage({frame:this.frame,data:this.buf.buffer},[this.buf.buffer]);this.buf=new Float32Array(4096*8);this.n=0;}
         }
         return true;
       }
     }registerProcessor('hb-recorder',HBRecorder);`;
     const url=URL.createObjectURL(new Blob([code],{type:'text/javascript'}));
     c.audioWorklet.addModule(url).then(()=>{
       URL.revokeObjectURL(url);
       const proc=new AudioWorkletNode(c,'hb-recorder',{numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[1],channelCount:8,channelCountMode:'explicit',channelInterpretation:'discrete'});
       const zero=c.createGain();zero.gain.value=0;
       link(merger,proc);link(proc,zero);link(zero,c.destination);cap.proc=proc;cap.zero=zero;
       proc.port.onmessage=e=>{
         const bytes=new Uint8Array(e.data.data);
         let s='';for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));
         if(inflight>32){dropped++;return;}
         inflight++;window.hbWrite({seq:seq++,frame:e.data.frame,clock:e.data.frame/c.sampleRate,rate:c.sampleRate,dropped,data:btoa(s)}).finally(()=>inflight--);
       };ready=true;
     }).catch(e=>{window.hbCaptureError=String(e);});
     window.hbOverlay=async (items)=>{
       const cap=window.hbCapture;
       // Fetch from isolated local server, not the Internet.
       const clips=await Promise.all(items.map(async it=>({it,buf:await c.decodeAudioData(await (await fetch(it.file)).arrayBuffer())})));
       const t=c.currentTime+.1;
       for(const {it,buf} of clips){
         const s=c.createBufferSource(),g=c.createGain();
         s.buffer=buf;s.loop=true;g.gain.value=it.gain;
         link(s,g);link(g,cap.buses[it.role]);s.start(t);cap.overlays.push(s);
       }
       return t;
     };
   }
   // Actual game's destination connection now enters physical role bus.
   if(window.hbCapture.ctx!==c)throw Error('multiple audio contexts require separate capture');
   const role=roleMap.get(this)??(window.CA?.Audio?.musicGain===this?2:0);return link(this,window.hbCapture.buses[role],...args);
 };
})();
"""

GAME_SOURCES={
 'turbo':('jibarclay2006-sketch/turbo-circuit','1af73beec3ae179500792bb958b09d93da7deeeb',('LICENSE','README.md','index.html','src/core.js','src/game.js','style.css','manifest.webmanifest','sw.js')),
 'shooter':('artinbahmani/space-shooter','51e6d0c83dc9139fc6991a542a7b12b2d1a3ca46',('LICENSE','README.md','index.html','app.js','logic.js','style.css')),
 # Original graphics CC BY-NC; private visual inspection only. Code MIT.
 # Explicit CC0 Kenney effects and Abstraction gameplay music only; never
 # fetch the protected menu track or unverified effects.
 'squeak':('lospolosadwords-dev/squeak-and-destroy','8121f1da74d6e7e7e588a24ffab1497f920708c9',
   ('LICENSE','LICENSE-ASSETS.md','ATTRIBUTIONS.md','README.md','index.html','bundle.min.js','css/style.css','css/menu.css',
    'assets/music/play.ogg',*('assets/audio/impact_'+k+'.ogg' for k in ('heavy','metal','punch','soft','wood')),
    *('assets/audio/step_'+k+'.wav' for k in ('grass','rock','water','wood')),'assets/audio/pickup.ogg','assets/audio/coin.ogg',
    *('assets/audio/ui_'+k+'.ogg' for k in ('click','hover','select'))))
}
def fetch_game(root,kind):
    from established_acquire import get
    from data import put
    repo,rev,names=GAME_SOURCES[kind];root.mkdir(exist_ok=True,parents=True)
    tree=json.loads(get(f'https://api.github.com/repos/{repo}/git/trees/{rev}?recursive=1',2_000_000))
    if tree.get('sha')!=rev or tree.get('truncated'):raise ValueError('game source tree identity changed')
    index={r['path']:r for r in tree['tree'] if r['type']=='blob'}
    if kind=='squeak':names=(*names,*sorted(x for x in index if x.startswith('js/') and x.endswith('.js')))
    for name in names:
        row=index[name];p=root/name;p.parent.mkdir(exist_ok=True,parents=True)
        if not p.exists():put(p,get(f'https://raw.githubusercontent.com/{repo}/{rev}/{name}',min(2_000_000,row['size']+10)))
        b=p.read_bytes()
        if hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()!=row['sha']:raise ValueError('game source identity changed')
    atomic(root/'hb-source.json',dict(repository=repo,revision=rev,files={n:digest(root/n) for n in names}))

def validate_game_source(root,kind):
    repo,rev,names=GAME_SOURCES[kind]
    identity=read(root/'hb-source.json')
    if not isinstance(identity,dict) or identity.get('repository')!=repo or identity.get('revision')!=rev:
        raise ValueError('game source is not a verified pinned fetch')
    files=identity.get('files',{})
    if not isinstance(files,dict) or not set(names)<=files.keys():
        raise ValueError('incomplete pinned game source')
    for rel,h in files.items():
        x=Path(rel)
        if x.is_absolute() or '..' in x.parts or chr(92) in rel or (rel not in names and not
                (kind=='squeak' and rel.startswith('js/') and rel.endswith('.js'))):
            raise ValueError('unreviewed game source path: '+rel)
        p=root/x
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()) or digest(p)!=h:
            raise ValueError('pinned game file changed: '+rel)
    prior={'shooter':'shooter-gameplay.json.gz','squeak':'squeak-easy-capture.json.gz'}.get(kind)
    if prior:
        path=Path(__file__).parent/'evidence/source-conditioned'/prior
        with gzip.open(path,'rt') as f:record=json.load(f)['capture']
        if record['repository']!=repo or record['revision']!=rev or record['source_hashes']!=files:
            raise ValueError('game source differs from independently archived pin')
    return files


def instrument_shooter_ui(raw):
    """Pure telemetry for known ambiguous UI cues. Keep the actual synthesis,
    gains, simulation and inputs unchanged; exclude their intervals from
    physical-target windows. Refuse unexpected source variants."""
    text=raw.decode('utf-8')
    edits={
       "tone(880, 0.12, 'triangle', 0.12, 1200); },":"tone(880, 0.12, 'triangle', 0.12, 1200); hbUi('power', .17); },",
       "tone(660, 0.14, 'triangle', 0.12, 880); },":"tone(660, 0.14, 'triangle', 0.12, 880); hbUi('wave', .19); },",
       "tone(300, 0.5, 'sawtooth', 0.2, 70); }":"tone(300, 0.5, 'sawtooth', 0.2, 70); hbUi('over', .55); }"
    }
    for before,after in edits.items():
        if text.count(before)!=1:raise ValueError('shooter UI telemetry source mismatch')
        text=text.replace(before,after)
    marker='    function noise(dur, vol) {'
    if text.count(marker)!=1:raise ValueError('shooter telemetry marker mismatch')
    helper="""    function hbUi(name,duration) {
      if (actx) {
        const t=actx.currentTime;
        (window.hbUiEvents ||= []).push({name,start:Math.max(0,t-.05),end:t+duration});
      }
    }
"""
    return text.replace(marker,helper+marker).encode('utf-8')


def allowed_capture_url(url,port,allowed):
    try:q=urlsplit(url);actual_port=q.port
    except ValueError:return False
    if q.scheme!='http' or q.hostname!='127.0.0.1' or actual_port!=port or q.username or q.password:
        return False
    path=unquote(q.path).lstrip('/')
    if not path:path='index.html'
    if chr(92) in path or '..' in Path(path).parts:
        return False
    return path in allowed


def capture_gap_intervals(gaps,rate,target=RATE):
    if rate<=0 or target<=0:raise ValueError('invalid sample rate')
    d=math.gcd(rate,target);up,down=target//d,rate//d
    # scipy resample_poly default FIR half length is 10*max(up,down) in
    # upsampled units. Exclude its support on either side of missing input.
    margin=0 if up==down else math.ceil(10*max(up,down)/down)+2
    return [(max(0,int(math.floor(a*target/rate))-margin),
             int(math.ceil(b*target/rate))+margin) for a,b in gaps]


def context_summary(root):
    """Coarse visual/telemetry supervision. Never interpret a screenshot as
    5ms ground truth. Report time-window context and measured acoustic target
    independently; no image or game state is consumed by deployed inference."""
    r=read(root/'capture.json');a,rate=sf.read(root/'stems.flac',dtype='float32',always_2d=True)
    a=a.reshape(-1,4,2);last=None;rows=[]
    for frame in r['frames']:
        s=frame.get('state')
        if not s:continue
        label=[]
        if r['game']=='turbo':
            if s.get('speed',0)>20:label.append('moving-vehicle')
            if last and s.get('wallHits',0)>last.get('wallHits',0):label.append('collision-window')
            if last and s.get('lap',0)>last.get('lap',0):label.append('lap-transition')
        else:
            if s.get('state')=='playing':label.append('active-combat')
            if last and s.get('score',0)>last.get('score',0):label.append('score-change')
            if last and s.get('lives',0)<last.get('lives',0):label.append('life-loss')
        k=round((frame['audio_time']-r['first_clock'])*rate);end=min(len(a),k+rate)
        if 0<=k<end and not any(k<e and b<end for b,e in r.get('invalid_intervals',[])):
            rows.append(dict(frame=frame['frame'],start_seconds=k/rate,window_seconds=(end-k)/rate,tags=label,physical_rms=float(np.sqrt(np.mean(a[k:end,0]**2))),nuisance_rms=float(np.sqrt(np.mean(a[k:end,1:3].sum(1)**2)))))
        last=s
    atomic(root/'context-supervision.json',dict(capture=r['sha256'],labels='coarse 1s auxiliary context; not precise acoustic targets',rows=rows))
    print('coarse context',len(rows),flush=True)

def make_overlay(root,game,split,seed,native_music=False,music_group=None,dialogue_only=False):
    rows=corpus(root,required_splits=(split,),required_roles=('dialogue',)) if dialogue_only else corpus(root);rng=np.random.default_rng(seed);items=[];records=[]
    # Training vs held-out speaker/music families kept separate. No protected
    # music or external soundtrack audio is acquired by this script.
    for role,label,gains in ((1,'dialogue',[.035,.09,.17]),(2,'music',[.025,.07,.14])):
        if role==2 and (native_music or dialogue_only):continue
        pool=[r for r in rows if r['split']==split and r['label']==label and (label!='music' or (r['license']=='CC0-1.0' and (not music_group or r['group']==music_group)))]
        if not pool:raise ValueError('no eligible overlay sources: '+label)
        chosen=rng.choice(len(pool),size=min(10,len(pool)),replace=False)
        waves=[]
        for k in chosen:
            r=pool[int(k)]
            with sf.SoundFile(r['path']) as f:
                x=f.read(min(len(f),f.samplerate*12),always_2d=True,dtype='float32');rate=f.samplerate
            if x.shape[1]>2:x=x[:,:2]
            if x.shape[1]==1:x=np.repeat(x,2,axis=1)
            g=math.gcd(RATE,rate);x=resample_poly(x,RATE//g,rate//g,axis=0)
            rms=np.sqrt(np.mean(x*x));x=x*min(.7/max(.001,float(np.max(np.abs(x)))),float(gains[len(waves)%len(gains)])/max(.001,float(rms)))
            waves.append(x);records.append(dict(role=label,sha=r['sha256'],group=r['group'],license=r['license'],credit=r['credit']))
        path=game/f'hb-overlay-{role}.wav';sf.write(path,np.concatenate(waves),RATE,subtype='PCM_16')
        items.append(dict(role=role,file=path.name,gain=1.0))
    return items,records

def capture(game,out,base,kind,split,seed,seconds,music_group=None,dialogue_only=False):
    from playwright.sync_api import sync_playwright
    repo,rev,_=GAME_SOURCES[kind]
    if dialogue_only and kind=='squeak':
        raise ValueError('dialogue-only capture requires a game without native soundtrack')
    source_hashes=validate_game_source(game,kind)
    if 'MIT License' not in (game/'LICENSE').read_text():raise ValueError('unexpected game license')
    out.mkdir(exist_ok=False,parents=True);(out/'frames').mkdir()
    items,records=make_overlay(base,game,split,seed,kind=='squeak' and not music_group,music_group,dialogue_only)
    allowed=set(source_hashes)|{it['file'] for it in items}
    instrumented=instrument_shooter_ui((game/'app.js').read_bytes()) if kind=='shooter' else None
    if kind=='squeak':records.append(dict(role='music',sha=digest(game/'assets/music/play.ogg'),group='Abstraction:Tallbeard',license='CC0-1.0',credit='https://tallbeard.itch.io/music-loop-bundle; The Verdant Grove; pinned game ATTRIBUTIONS.md'))
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(game)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    chunks=[];events=[];meta=[];errors=[];ui_events=[]
    def collect(source,row):
        b=base64.b64decode(row.pop('data'),validate=True);a=np.frombuffer(b,'<f4').reshape(-1,8)
        if len(a)!=4096 or not np.isfinite(a).all():raise ValueError('invalid captured audio')
        chunks.append(a.copy());meta.append(row)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('HB_CHROMIUM','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--autoplay-policy=no-user-gesture-required','--disable-background-timer-throttling','--disable-renderer-backgrounding'])
            page=browser.new_page(viewport={'width':960,'height':600},service_workers='block')
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.expose_binding('hbWrite',collect);page.add_init_script(HOOK)
            # The only authorized networking is local game/overlay server.
            def authorized(route):
                u=route.request.url
                if not allowed_capture_url(u,server.server_port,allowed):return route.abort()
                if instrumented is not None and unquote(urlsplit(u).path).lstrip('/')=='app.js':
                    return route.fulfill(status=200,content_type='application/javascript',body=instrumented)
                return route.continue_()
            page.route('**/*',authorized)
            page.goto(f'http://127.0.0.1:{server.server_port}/index.html',wait_until='load')
            if kind=='turbo':
                page.locator('#startButton').click();page.wait_for_function('window.hbCapture && window.__turboCircuit')
                # Wait for real countdown; skip nothing in production gameplay.
                page.wait_for_function("window.__turboCircuit.game.state==='racing'",timeout=15000)
                page.evaluate('window.__turboCircuit.setAutopilot(true)') # game’s own AI drives ordinary physics
            elif kind=='squeak':
                page.wait_for_function('window.CA && CA.newGame && CA.Audio',timeout=30000)
                page.mouse.click(480,300)
                page.evaluate("(extra)=>{const C=window.CA;if(extra&&C.settings)C.settings.musicVol=1;C.Audio.unlock();C.newGame({gameMode:'aivsai',theme:'grass',weather:'clear',teamSize:3,vsAI:true,numTeams:2,teams:[{kind:extra?'beaver':'capybara',name:'Team A',isAI:true,aiLevel:1,size:3},{kind:extra?'owl':'frog',name:'Team B',isAI:true,aiLevel:1,size:3}]});}",bool(music_group))
                page.wait_for_function('window.hbCapture && CA.state.mode===CA.GameState.PLAYING',timeout=30000)
            else:
                # Game's actual UI/input; no internal simulation or physics replacement.
                page.locator('#btn-play').click()
                page.keyboard.down('Space');page.wait_for_function('window.hbCapture',timeout=15000)
            page.wait_for_function('window.hbCapture && window.hbCapture.status().ready',timeout=15000)
            t0=page.evaluate('window.hbCapture.ctx.currentTime')
            frame=0;started=False;key=None
            while True:
                st=page.evaluate('window.hbCapture.status()');elapsed=st['time']-t0
                if elapsed>=seconds:break
                if elapsed>=8 and not started:
                    onset=page.evaluate('x=>window.hbOverlay(x)',items);started=True;events.append(dict(event='overlay-start',audio_time=onset))
                newkey=('ArrowLeft' if frame%5 in (0,1) else 'ArrowRight' if frame%5 in (3,4) else None)
                if key!=newkey:
                    if key:page.keyboard.up(key)
                    if newkey:page.keyboard.down(newkey)
                    key=newkey
                if kind=='turbo' and frame%7==3:page.keyboard.press('Shift')
                if kind=='shooter' and page.evaluate("window.__SS__.G.state==='over'"):page.keyboard.press('Enter')
                scene=(page.evaluate('window.__turboCircuit.getState()') if kind=='turbo' else page.evaluate("({state:CA.state.mode===CA.GameState.PLAYING?'playing':'other',turn:CA.state.turn,mode:CA.state.mode})") if kind=='squeak' else page.evaluate("({state:window.__SS__.G.state,score:window.__SS__.G.score,wave:window.__SS__.G.wave,lives:window.__SS__.G.lives})"))
                page.screenshot(path=str(out/'frames'/f'{frame:04d}.jpg'),type='jpeg',quality=70)
                events.append(dict(frame=frame,audio_time=st['time'],input=newkey,state=scene))
                frame+=1;page.wait_for_timeout(900)
            end=page.evaluate('window.hbCapture.status()')
            if instrumented is not None:ui_events=page.evaluate('window.hbUiEvents||[]')
            page.wait_for_timeout(250);browser.close()
    finally:server.shutdown()
    if errors:raise ValueError('game runtime error: '+str(errors))
    if len(chunks)<50 or [m['seq'] for m in meta]!=list(range(len(meta))):raise ValueError('capture missing messages')
    rate=meta[0]['rate'];frame0=meta[0]['frame']
    if not isinstance(rate,int) or not 8000<=rate<=192000 or any(m['rate']!=rate for m in meta):raise ValueError('capture sample rate changed')
    # Headless hardware audio can skip render quanta. Preserve time and
    # sample-aligned roles in valid runs; do NOT pretend inserted zeros
    # are captured gameplay. Exclude every window touching a gap.
    offsets=[m['frame']-frame0 for m in meta]
    if offsets[0]!=0 or any(b-a<4096 for a,b in zip(offsets,offsets[1:])) or offsets[-1]>rate*(seconds+15):raise ValueError('invalid sample clock')
    gaps=[(a+4096,b) for a,b in zip(offsets,offsets[1:]) if b>a+4096]
    a=np.zeros((offsets[-1]+4096,4,2),'f')
    for offset,chunk in zip(offsets,chunks):a[offset:offset+4096]=chunk.reshape(-1,4,2)
    gap_samples=sum(b-a for a,b in gaps)
    if gap_samples>len(a)*.15:raise ValueError(f'excessive audio loss {gap_samples}/{len(a)}')
    valid_gaps=capture_gap_intervals(gaps,rate)
    residual=a[:,3]-a[:,:3].sum(1)
    if np.max(np.abs(residual))>1e-5:raise ValueError(f'role sum is not sample-aligned: {np.max(np.abs(residual))}')
    if np.max(np.abs(a))>=1:raise ValueError('clipped capture')
    if source_hashes!=validate_game_source(game,kind):raise ValueError('game changed during capture')
    if rate!=RATE:
        d=math.gcd(rate,RATE);a=resample_poly(a,RATE//d,rate//d,axis=0)
    # Compressed lossless 24-bit, eight channels; not full video recordings.
    sf.write(out/'stems.flac',a.reshape(-1,8),RATE,subtype='PCM_24')
    atomic(out/'capture.json',dict(game=kind,repository=repo,revision=rev,source_hashes=source_hashes,split=split,seed=seed,sample_rate=rate,first_clock=meta[0]['clock'],duration=len(a)/RATE,frames=events,source_roles=records,errors=errors,physical_rms=float(np.sqrt(np.mean(a[:,0]**2))),music_rms=float(np.sqrt(np.mean(a[:,2]**2))),residual=float(np.max(np.abs(residual))),sha256=digest(out/'stems.flac'),invalid_intervals=valid_gaps,gap_samples=gap_samples,capture_blocks=len(chunks),dialogue_only=dialogue_only,ui_events=ui_events,ui_telemetry_sha256=hashlib.sha256(instrumented).hexdigest() if instrumented else None,note='actual game sound with separately captured licensed overlays; no claim of authentic in-game commentary; Squeak uses native CC0 soundtrack and private-only visual inspection'))
    print(kind,'captured',len(a)/RATE,'seconds',end,'residual',float(np.max(np.abs(residual))),flush=True)

def panel(capture_dir,out,count):
    info=read(capture_dir/'capture.json');p=capture_dir/'stems.flac'
    if info['sha256']!=digest(p):raise ValueError('capture changed')
    a,rate=sf.read(p,dtype='float32',always_2d=True);a=a.reshape(-1,4,2)
    if rate!=RATE:raise ValueError('capture sample rate')
    out.mkdir(exist_ok=False);cases=[];ctx=[];clean=[];isolated=[];stems=[]
    # Frozen, nonoverlapping gameplay windows. Select based ONLY on clean
    # reference activity and measured overlay, never model predictions.
    starts=range(int(11*RATE),len(a)-CONTEXT,CONTEXT)
    for k in starts:
        if any(k<e+480 and s-480<k+CONTEXT for s,e in info.get('invalid_intervals',[])):continue
        begin=info['first_clock']+k/RATE;end=begin+CONTEXT/RATE
        if any(begin<float(v['end']) and float(v['start'])<end for v in info.get('ui_events',[])):continue
        scenes=[f['state'] for f in info['frames'] if 'state' in f and begin-.7<=f['audio_time']<=end+.7]
        if not scenes or any(s and s.get('state') not in ('playing','racing') for s in scenes):continue
        block=a[k:k+CONTEXT];pc=block[CENTER:CENTER+CLIP,0];nc=block[CENTER:CENTER+CLIP,1:3].sum(1)
        strength=np.sqrt(np.mean(pc**2));noise=np.sqrt(np.mean(nc**2))
        if strength<.001 or noise<.001:continue
        side=int(np.mean(pc**2,axis=0).argmax());quiet=strength/noise<.35
        scale=min(1.,.94/max(.001,float(np.abs(block).max())))
        effect=pcm(block[:,0]*scale);speech=pcm(block[:,1]*scale);music=pcm(block[:,2]*scale)
        nuisance=pcm(block[:,1:3].sum(1)*scale);mix=pcm(block[:,3]*scale);zero=np.zeros_like(effect)
        ctx.extend((mix,nuisance));clean.extend((effect[CENTER:CENTER+CLIP],zero[CENTER:CENTER+CLIP]));isolated.extend((effect,zero));stems.extend((np.stack((effect,speech,music)),np.stack((zero,speech,music))))
        cases.append(dict(side=side,level=.1 if quiet else .5,band='varied',game=info['game'],capture=info['sha256'],offset=k,physical_rms=float(strength),nuisance_rms=float(noise),effect_group=info['game'],duration=CLIP,onset=0))
        if len(cases)>=count:break
    if not cases:raise ValueError('no valid gameplay windows')
    x=np.stack(ctx);x.tofile(out/'context.pcm');x[:,CENTER:CENTER+CLIP].copy().tofile(out/'mixed.pcm')
    np.stack(clean).tofile(out/'clean.pcm');np.stack(isolated).tofile(out/'isolated-context.pcm');np.stack(stems).tofile(out/'true-stems.pcm')
    atomic(out/'cases.json',dict(split=info['split'],game=info['game'],capture=info['sha256'],context=digest(out/'context.pcm'),mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),cases=cases))
    render_frozen_panel(out)
    print('gameplay',info['game'],len(cases),'oracle',summarize(read(out/'oracle.json')),'V2',summarize(read(out/'v2.json')),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='action',required=True)
    q=sp.add_parser('capture')
    for k in ('game','out','corpus'):q.add_argument(k,type=Path)
    q.add_argument('--kind',choices=tuple(GAME_SOURCES),required=True);q.add_argument('--split',choices=('train','validation'),required=True);q.add_argument('--seed',type=int,required=True);q.add_argument('--seconds',type=int,default=45);q.add_argument('--music-group');q.add_argument('--dialogue-only',action='store_true')
    q=sp.add_parser('panel');q.add_argument('capture',type=Path);q.add_argument('out',type=Path);q.add_argument('--count',type=int,default=16)
    q=sp.add_parser('fetch');q.add_argument('game',type=Path);q.add_argument('--kind',choices=tuple(GAME_SOURCES),required=True)
    q=sp.add_parser('context');q.add_argument('capture',type=Path)
    a=p.parse_args()
    if a.action=='fetch':fetch_game(a.game.resolve(),a.kind)
    elif a.action=='context':context_summary(a.capture.resolve())
    elif a.action=='capture':capture(a.game.resolve(),a.out.resolve(),a.corpus.resolve(),a.kind,a.split,a.seed,a.seconds,a.music_group,a.dialogue_only)
    else:panel(a.capture.resolve(),a.out.resolve(),a.count)

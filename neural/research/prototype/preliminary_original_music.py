"""Original procedural score snippets for preliminary curriculum only.
Different compositions, meters and synth voices; a common procedural
generator remains a domain shortcut. Not licensed real-world background music,
and cannot qualify unseen nuisance sources. No external material is used.
"""
import argparse, hashlib, json, math, wave
from pathlib import Path
import numpy as np

RATE=48000
# Explicitly original motifs. Each entry: unique composition, tempo, scale notes,
# rhythm (in beats), bass root/voice variation. No existing work is referenced.
SCORES={
'train':[
(107,[67,71,66,69,64,70,62],[.75,.5,1.25,.5,.75,1.0,.25],43,0),
(83,[54,60,58,65,59,61,56],[1.25,.5,.75,2.,.5,1.5,.5],42,1),
(139,[70,63,72,65,75,68,64],[.5,.75,.5,.25,1.25,.75,.75],45,2),
(96,[57,63,65,60,66,62,55],[1.,.75,.25,1.5,.5,.75,.75],40,3)],
'val':[
(117,[61,66,63,71,65,68,59],[.5,1.,1.5,.25,.75,.5,.5],39,4),
(71,[73,69,64,70,66,61,74],[1.5,.5,.5,1.,2.,.25,.75],44,5)],
'test':[
(151,[63,70,65,61,68,72,66],[.5,.25,.75,1.,.25,1.25,.5],41,6),
(89,[69,62,67,75,70,64,72],[1.5,.25,.75,.5,.25,1.5,.25],46,7),
(126,[58,64,60,69,66,63,71],[.75,.5,.25,1.25,.5,.5,1.25],38,8)]
}


def compose(tempo,notes,rhythm,root,voice):
    duration=9;out=np.zeros((2,duration*RATE),np.float64);beat=60/tempo
    def add(start,length,note,volume,pan,timbre):
        first=int(start*RATE);n=min(int(length*RATE),out.shape[1]-first)
        if n<=0:return
        t=np.arange(n)/RATE;freq=440*2**((note-69)/12)
        attack=.011+(timbre%3)*.027;release=max(.015,min(.11,length/5))
        envelope=np.minimum(t/attack,1)*np.minimum((length-t)/release,1)*np.exp(-t*(.4+timbre%4))
        if timbre%4==0:
            signal=np.sin(2*np.pi*freq*t)+.24*np.sin(2*np.pi*3*freq*t)
        elif timbre%4==1:
            signal=np.sin(2*np.pi*freq*t+1.7*np.sin(2*np.pi*2*freq*t)*np.exp(-4*t))+.14*np.sin(2*np.pi*freq/2*t)
        elif timbre%4==2:
            signal=sum(np.sin(2*np.pi*k*freq*t)/k**1.5 for k in range(1,7))
        else:
            signal=np.sin(2*np.pi*freq*t+.35*np.sin(2*np.pi*5*t))+.32*np.sin(2*np.pi*2.01*freq*t)
        signal=volume*signal*np.maximum(envelope,0)
        out[0,first:first+n]+=math.sqrt((1-pan)/2)*signal
        out[1,first:first+n]+=math.sqrt((1+pan)/2)*signal
    time=0;i=0
    while time<duration:
        step=rhythm[i%len(rhythm)]*beat
        add(time,step*.9,notes[i%len(notes)],.13,(-.4,.1,.5)[(i+voice)%3],voice)
        if i%2==0:
            add(time,step*1.55,root+[0,3,7,5][(i//2+voice)%4],.08,-.2,voice+1)
        if i%3==1:
            add(time,step*.63,notes[(i+2)%len(notes)]-12,.045,.55,voice+2)
        time+=step;i+=1
    if np.max(np.abs(out))>.8:raise ValueError('Original arrangement overrange')
    return np.round(out.T*32767).astype('<i2').tobytes()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('manifest',type=Path);a=p.parse_args()
    folder=a.root/'original_music';folder.mkdir(exist_ok=True)
    rows=[]
    for split,scores in SCORES.items():
        for i,score in enumerate(scores):
            id=f'original-score-{split}-{i}';path=folder/(id+'.wav')
            with wave.open(str(path),'wb') as f:
                f.setnchannels(2);f.setsampwidth(2);f.setframerate(RATE);f.writeframes(compose(*score))
            rows.append({'id':id,'role':'mx','split':split,'family':id,'path':str(path.relative_to(a.root)),
                'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                'provenance':'New original procedural score, no third-party composition or recording. Synthetic controlled diagnostic music only.'})
    a.manifest.write_text(json.dumps({'sources':rows},indent=2)+'\n')
if __name__=='__main__':main()

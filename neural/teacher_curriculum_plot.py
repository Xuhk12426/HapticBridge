"""Create a dependency-free SVG of reserved development measurements."""
import argparse,json,gzip,html
from pathlib import Path
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def plot(root,out):
    stage=[('Absolute curriculum','stage0-train.json.gz',0,'#3875c5'),('Paired continuation','paired-train.json.gz',0,'#e18a25'),('Balanced role ranking','balanced-train.json.gz',0,'#ad4e84'),('Rich source supervision','rich-train.json.gz',1200,'#2c9a72')]
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="690" viewBox="0 0 1024 690"><rect width="1024" height="690" fill="#fff"/>']
    def txt(x,y,t,size=13,color='#333',anchor='start'):s.append(f'<text x="{x}" y="{y}" font-family="sans-serif" font-size="{size}" fill="{color}" text-anchor="{anchor}">{html.escape(str(t))}</text>')
    def line(x,y,x2,y2,color='#ccc',dash=''):s.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-dasharray="{dash}"/>')
    def poly(points,color,dash=''):s.append('<polyline fill="none" stroke="%s" stroke-width="2.5" stroke-dasharray="%s" points="%s"/>'%(color,dash,' '.join(f'{x:.2f},{y:.2f}' for x,y in points)))
    xx=lambda v:72+v/2200*840
    yy=lambda v:350-v/100*240
    zy=lambda v:635-max(0,min(50,v))/50*220
    txt(30,31,'Teacher training: retention versus suppression',23)
    txt(30,54,'Reserved development data — 85 measurable events, 77 quiet; solid = all, dashed = quiet',13)
    for i,(title,_,_,color) in enumerate(stage):
        x=30+(i%2)*460;y=77+(i//2)*20;line(x,y-4,x+25,y-4,color);txt(x+32,y,title,12,color)
    for val in (0,20,40,60,80,100):
        line(72,yy(val),912,yy(val));txt(62,yy(val)+4,val,11,anchor='end')
    txt(72,107,'Relaxed rendered-event retention (%)',13)
    for val,label in [(100*34/85,'V2 all'),(100*27/77,'V2 quiet')]:
        line(72,yy(val),912,yy(val),'#555','3 4');txt(915,yy(val)+4,label,10)
    for val in (0,10,20,30,40,50):
        line(72,zy(val),912,zy(val));txt(62,zy(val)+4,val,11,anchor='end')
    txt(72,409,'Nuisance-only attenuation (dB)',13)
    for val,label in [(6,'6 dB research'),(15,'15 dB target')]:
        line(72,zy(val),912,zy(val),'#555','3 4');txt(915,zy(val)+4,label,9)
    for title,file,offset,color in stage:
        p=root/file
        if not p.exists():continue
        r=read(p)['curve']
        poly([(xx(v['step']+offset),yy(v['validation']['all']['relaxed']/85*100)) for v in r],color)
        poly([(xx(v['step']+offset),yy(v['validation']['quiet']['relaxed']/77*100)) for v in r],color,'6 4')
        poly([(xx(v['step']+offset),zy(v['validation']['all']['attenuation_db'])) for v in r],color)
    for v in range(0,2201,400):
        line(xx(v),635,xx(v),639,'#333');txt(xx(v),656,v,11,anchor='middle')
    txt(72,677,'Optimizer updates; rich branch inherits step 1200 (not a restart); lower panel clipped at 50 dB',12)
    s.append('</svg>');out.write_text(''.join(s))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('evidence',type=Path);p.add_argument('out',type=Path);a=p.parse_args();plot(a.evidence,a.out)

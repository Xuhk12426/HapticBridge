#!/usr/bin/env python3
"""Plot actual independently measured game retention and exact final renderer latency.
Run after the final regression report is generated; does not play or fetch audio.
"""
from pathlib import Path
import argparse,json,os
os.environ.setdefault('MPLBACKEND','Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
p=argparse.ArgumentParser()
p.add_argument('--evidence',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
e=json.loads((a.evidence/'marathon-same-install-incremental-summary.json').read_text())['independentPanels']
r=json.loads((a.evidence/'final-qualification-summary.json').read_text())
assert e['before-identical-GUI']['TraceDigest']==e['after-identical-GUI']['TraceDigest']
assert e['after-identical-GUI']['TraceDigest']!=e['fresh-result']['TraceDigest']
proofs=[e['before-identical-GUI'],e['after-identical-GUI'],e['fresh-result']]
labels=['Reserved GUI\nbefore','Same reserved GUI\nafter incremental','Independent native film\nafter incremental']
ret=[x['Retained']/x['PhysicalInstances'] for x in proofs]; sem=[x['SemanticCorrect']/x['HeldoutSourceIds'] for x in proofs]
pts=r['metrics']['primary-spectrum.json'];pts=[x for x in pts if x['Spectrum']]
assert [x['Emitters'] for x in pts]==[1,6,32]
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'text.color':'#15253b','axes.labelcolor':'#15253b','xtick.color':'#15253b','ytick.color':'#15253b','font.family':'DejaVu Sans','svg.fonttype':'none'})
fig,axs=plt.subplots(2,1,figsize=(10,9),layout='constrained',gridspec_kw={'height_ratios':[1.14,1]})
fig.patch.set_facecolor('#ffffff')
fig.suptitle('HapticBridge 3.0.0 Alpha 1 | digital qualification',fontsize=17,weight='bold',x=.02,ha='left')
ax=axs[0];pos=np.arange(3);w=.3
ba=ax.bar(pos-w/2,ret,w,label='Physical-effect instances retained (digital)',color='#187c79');bb=ax.bar(pos+w/2,sem,w,label='Exact source categories correct',color='#5266ad')
for bars,counts in [(ba,[(x['Retained'],x['PhysicalInstances']) for x in proofs]),(bb,[(x['SemanticCorrect'],x['HeldoutSourceIds']) for x in proofs])]:
 for rect,(n,d) in zip(bars,counts):ax.text(rect.get_x()+rect.get_width()/2,rect.get_height()+.025,f'{n}/{d}',ha='center',fontweight='bold')
ax.set_xticks(pos,labels);ax.set_ylim(0,1.18);ax.yaxis.set_major_formatter(PercentFormatter(1));ax.set_yticks(np.arange(0,1.01,.2));ax.yaxis.grid(True,alpha=.18);ax.set_axisbelow(True);ax.set_title('Real Marathon 2 gameplay: incremental adaptive profiling',loc='left',weight='bold')
ax.legend(loc='upper left',bbox_to_anchor=(0,.995),frameon=False,ncols=2)
ax.text(.02,-.25,'False digital output: 0/48, 0/48 and 0/24 nuisance instances. Both after panels fail the unchanged strict semantic gate.\nNo positive quiet-reference cases on these panels; no physical motor claims. Prior/fresh evidence and profile correction combined.',transform=ax.transAxes,fontsize=9,va='top')
ax=axs[1];col=['#5266ad','#187c79','#e49b3d','#bf4b51'];fmt=[('MedianUs','Median'),('P95Us','P95'),('P99Us','P99'),('WorstUs','Worst observed')]
for i,(k,title) in enumerate(fmt):
 ax.bar(pos+(i-1.5)*.19,[x[k]/1000 for x in pts],.18,label=title,color=col[i]);
ax.axhline(5,color='#64748b',linestyle='--',linewidth=1.4,label='5 ms block budget');ax.set_yscale('log');ax.set_ylim(.045,20);ax.set_ylabel('Milliseconds (log scale)');ax.set_xticks(pos,['1 emitter / 1 route','6 emitters / 6 routes','32 emitters / 16 routes']);ax.yaxis.grid(True,which='both',alpha=.2);ax.set_axisbelow(True);ax.set_title('Exact candidate: measured spectral renderer, 3,000 blocks per case',loc='left',weight='bold');ax.legend(ncols=3,loc='upper left',frameon=False)
ax.text(.02,-.15,'Zero steady rendering allocations. Worst-case cloud spikes exceed 5 ms at 32 emitters; no hard real-time guarantee.\nSource: exact candidate '+r['testedRevision'][:12]+' and independent same-installation game result.',transform=ax.transAxes,fontsize=9,va='top')
fig.savefig(a.output,dpi=180,facecolor='white',bbox_inches='tight')

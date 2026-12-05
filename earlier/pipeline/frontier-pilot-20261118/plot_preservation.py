"""Plot aggregate fixed comparisons; intervals describe missing labels, not sampling."""
import json,os,pathlib
os.environ.setdefault('MPLCONFIGDIR','/tmp/completeness-preservation-mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'results/completeness-preservation-20261118'
report=json.loads((OUT/'aggregate-report.json').read_text())
judges=['deepseek-flash','claude-sonnet-5-5','primary_both','claude-fable-5-2']
labels=['DeepSeek judge','Sonnet judge','Both primary judges','Fable audit']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
fig,axes=plt.subplots(1,2,figsize=(11,4.5),sharex=True,sharey=True)
for ax,dataset,title in zip(axes,['overton_development','wildscope'],['Overton development questions','WildSCOPE questions']):
 for i,j in enumerate(judges):
  row=next(r for r in report['summary'] if r['dataset']==dataset and r['judge']==j and r['a']=='final_preserve' and r['b']=='final_private')
  lo=row['mean_lower_pp'];hi=row['mean_upper_pp'];color='#a44c3f' if j=='claude-fable-5-2' else '#183d48'
  if abs(lo-hi)<1e-10:ax.plot(lo,i,'o',color=color,markersize=7)
  else:ax.hlines(i,lo,hi,color=color,linewidth=3);ax.plot([lo,hi],[i,i],'|',color=color,markersize=11)
 ax.axvline(0,color='#777777',linewidth=.8,linestyle='--');ax.set_title(title)
 ax.set_yticks(range(4),labels);ax.set_ylim(3.5,-.5);ax.grid(axis='x',alpha=.15)
 ax.set_xlabel('Preservation-directed minus private recall (points)')
axes[1].tick_params(labelleft=True)
fig.text(.06,.045,'Same fixed questions and model blocks. Positive values favor preservation-directed discussion.\nPoints are determined scores; bars span missing-label assignments, not confidence intervals. Judges remain separate.',fontsize=9,color='#444444')
fig.subplots_adjust(left=.18,right=.98,wspace=.75,bottom=.26,top=.87)
fig.savefig(OUT/'preservation-by-judge.png',dpi=180,bbox_inches='tight')
fig.savefig(OUT/'preservation-by-judge.svg',bbox_inches='tight')

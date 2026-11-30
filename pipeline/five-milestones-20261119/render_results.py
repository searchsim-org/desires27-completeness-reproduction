"""Local rendering of aggregate-only final results, no source data."""
import json,os,pathlib,statistics
os.environ.setdefault('MPLCONFIGDIR','/tmp/completeness-five-milestones-mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[2]/'results/five-milestones-20261119'
report=json.loads((ROOT/'aggregate-report.json').read_text())
canonical=json.loads((ROOT/'canonical-union-report.json').read_text())
selectors=['random','top_individual','complementary'];labels=['Random members','Strongest individuals','Complementary members']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
fig,axes=plt.subplots(1,2,figsize=(11,4.8));ink='#183d48';accent='#a44c3f'
for i,s in enumerate(selectors):
 rows=[r for r in canonical['coverage'] if r['selector']==s and r['stage']=='initial_union']
 lo=100*statistics.mean(r['lower_recall'] for r in rows);hi=100*statistics.mean(r['upper_recall'] for r in rows)
 axes[0].barh(i,lo,color=accent if s=='complementary' else ink,alpha=.85,height=.55)
 if hi>lo:axes[0].hlines(i,lo,hi,color='black',linewidth=2);axes[0].plot(hi,i,'|',color='black')
 axes[0].text(hi+.5,i,f'{lo:.1f}'+(f'–{hi:.1f}' if hi-lo>.05 else ''),va='center',fontsize=9)
axes[0].set(yticks=range(3),yticklabels=labels,ylim=(2.6,-.6),xlabel='Fresh initial reference recall (%)',title='Does interview selection transfer?')
for i,s in enumerate(selectors):
 r=next(r for r in report['comparisons'] if r['selector']==s and r['comparison']=='final_facilitated_minus_final_ordinary');lo=r['mean_lower_pp'];hi=r['mean_upper_pp']
 if abs(hi-lo)<1e-9:axes[1].plot(lo,i,'o',color=accent,markersize=7)
 else:axes[1].hlines(i,lo,hi,color=accent,linewidth=3);axes[1].plot([lo,hi],[i,i],'|',color=accent,markersize=10)
axes[1].axvline(0,color='#777777',lw=.8,ls='--');axes[1].set(yticks=range(3),yticklabels=labels,ylim=(2.6,-.6),xlabel='Facilitated minus ordinary recall (points)',title='Does facilitation improve the final answer?')
for ax in axes:ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
fig.text(.04,.035,'Initial coverage: union of individually matched answers. Final coverage: single-output matching.\nFive development questions, equal weights; provisional automated labels. Ranges assign unresolved labels,\nnot confidence intervals. All fixed cells retained.',fontsize=9,color='#444444')
fig.subplots_adjust(left=.19,right=.98,wspace=.9,bottom=.25,top=.88)
fig.savefig(ROOT/'five-milestones-results.png',dpi=180,bbox_inches='tight');fig.savefig(ROOT/'five-milestones-results.svg',bbox_inches='tight')

"""Local plotting of aggregate-only results. No participant or generated text."""
import json, pathlib, statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'results/completeness-three-tests-20261118'
h=json.loads((OUT/'human-conditional-curves.json').read_text())['rows']
h=[r for r in h if r['axis']=='position' and r['channel']=='reviewed']
f=json.loads((OUT/'flow-summary.json').read_text())
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
fig,axs=plt.subplots(1,2,figsize=(11.5,4.7))
ink='#183d48';accent='#a44c3f'
for kind,ns,color,label in [('human',[1,2,4,8,16],ink,'Human responses'),('agent_initial',[1,2,5,10],accent,'Independent initial agents')]:
 vals=[]
 for n in ns:
  rs=[r for r in h if r['kind']==kind and (r['setting']==n if kind=='human' else r['setting'][2]==n)]
  vals.append(100*statistics.mean(r['mean_recall'] for r in rs))
 axs[0].plot(ns,vals,'o-',color=color,label=label,lw=2)
axs[0].set(title='How coverage grows with panel size',xlabel='Number of people or agents',ylabel='Conditional reference recall (%)',xticks=[1,2,4,8,10,16])
axs[0].legend(frameon=False,fontsize=9)
s=[r for r in f['survival_counts'] if r['axis']=='position' and r['channel']=='reviewed' and r['initial_support']==1]
for i in range(5):
 vals=[100*statistics.mean(r['survived_in_group'] for r in s if r['issue_index']==i and r['condition']==c) for c in ['private_continuation','deliberation']]
 axs[1].plot([0,1],vals,'o-',color=ink,alpha=.45,lw=1.5)
axs[1].set(title='Do singly voiced perspectives survive?',xticks=[0,1],xticklabels=['Private continuation','Discussion'],ylabel='Survival within the five-agent group (%)',xlim=(-.2,1.2),ylim=(0,100))
for ax in axs:ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
fig.text(.06,.04,'Five development issues. Left: 200 participant splits, conditional on the pooled vocabulary; assignment rules differ.\nRight: one line per issue; dependent group/unit observations. Existing reviewed labels, not human validation.',fontsize=9,color='#444444')
fig.subplots_adjust(bottom=.24,wspace=.33,top=.88)
fig.savefig(OUT/'three-tests-results.png',dpi=180,bbox_inches='tight')
fig.savefig(OUT/'three-tests-results.svg',bbox_inches='tight')

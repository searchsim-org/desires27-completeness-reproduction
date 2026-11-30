"""Publication-style figures from local aggregate census results only."""
from study_prompts import prompt as _prompt
import collections,json,os,pathlib,statistics
os.environ.setdefault('MPLCONFIGDIR','/tmp/completeness-rq-census-mpl')
os.environ.setdefault('XDG_CACHE_HOME','/tmp/completeness-rq-font-cache')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[2]/'results/rq-development-closure-20261119/census'
INK='#183d48';RED='#a44c3f';GOLD='#b18d5d';GRAY='#777777'
SELECTORS=['random','top_individual','complementary'];LABELS=['Random members','Strongest individuals','Complementary members']
COLORS=[GRAY,GOLD,INK]


def main():
    report=json.loads((ROOT/'rq-report.json').read_text());context=json.loads((ROOT/'context-report.json').read_text())
    exact=json.loads((ROOT/'exact-expectations.json').read_text())
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','pdf.fonttype':42})
    def save(fig,name):
        fig.text(.99,1.015,'Development diagnostics: cross-judge disagreement remains unresolved',ha='right',fontsize=8,color=RED)
        for ext in ['png','svg','pdf']:fig.savefig(ROOT/(name+'.'+ext),dpi=190,bbox_inches='tight')
        plt.close(fig)
    def coverage(selector,stage):
        rows=[r for r in report['coverage'] if r['selector']==selector and r['stage']==stage]
        return tuple(100*statistics.mean(r[k] for r in rows) for k in ['lower','upper'])
    def interval(ax,y,lo,hi,color):
        if abs(hi-lo)<1e-8:ax.plot(lo,y,'o',color=color,ms=6)
        else:ax.hlines(y,lo,hi,color=color,lw=3);ax.plot([lo,hi],[y,y],'|',color=color,ms=9)
    fig,axes=plt.subplots(1,2,figsize=(11,4.7))
    for i,(selector,label,color) in enumerate(zip(SELECTORS,LABELS,COLORS)):
        lo,hi=coverage(selector,'initial');axes[0].barh(i,lo,color=color,height=.52)
        axes[0].barh(i,hi-lo,left=lo,color=color,alpha=.2,height=.52);axes[0].text(hi+.7,i,f'{lo:.1f}–{hi:.1f}' if hi>lo+.05 else f'{lo:.1f}',va='center',fontsize=9)
    axes[0].set(yticks=range(3),yticklabels=LABELS,ylim=(2.6,-.6),xlabel='Human-reference positions recovered (%)',title='Selecting ten members')
    family_names=['qwen_only','mistral_only','mixed'];family_labels=['Qwen only','Mistral only','Five Qwen + five Mistral']
    for i,(name,color) in enumerate(zip(family_names,[GRAY,GOLD,INK])):
        rows=[r for r in exact['matched_role_family_supply'] if r['population']==name];lo=100*statistics.mean(r['lower'] for r in rows);hi=100*statistics.mean(r['upper'] for r in rows)
        axes[1].barh(i,lo,color=color,height=.52);axes[1].barh(i,hi-lo,left=lo,color=color,alpha=.2,height=.52);axes[1].text(hi+.7,i,f'{lo:.1f}–{hi:.1f}' if hi>lo+.05 else f'{lo:.1f}',va='center',fontsize=9)
    axes[1].set(yticks=range(3),yticklabels=family_labels,ylim=(2.6,-.6),xlabel='Human-reference positions recovered (%)',title='Mixing model families at ten members')
    for ax in axes:ax.set_xlim(0,max(70,ax.get_xlim()[1]*1.13));ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
    fig.text(.03,.02,'Five development questions, equal question weights. Light segments allow unclear matches.\nFamily supply is an exact random-roster expectation with ten distinct roles; names remain confounded with family.',fontsize=8,color='#444')
    fig.subplots_adjust(left=.19,right=.98,wspace=.95,bottom=.23,top=.85);save(fig,'rq-membership-and-family')
    fig,axes=plt.subplots(1,3,figsize=(13,4.4))
    specs=[('update_ordinary_minus_private','Peer exposure versus private revision'),('update_facilitated_minus_ordinary','Facilitated versus ordinary updates'),('readout_facilitated_minus_ordinary','Facilitated versus ordinary readout')]
    for ax,(comparison,title) in zip(axes,specs):
        for i,(selector,color) in enumerate(zip(SELECTORS,COLORS)):
            row=next(r for r in report['comparisons'] if r['selector']==selector and r['comparison']==comparison)
            interval(ax,i,row['mean_lower_pp'],row['mean_upper_pp'],color)
            for fold in row['folds']:ax.plot((fold['lower_pp']+fold['upper_pp'])/2,i,'o',color=color,ms=3,alpha=.3)
        ax.axvline(0,color=GRAY,lw=.8,ls='--');ax.set(title=title,yticks=range(3),yticklabels=LABELS if ax is axes[0] else [],ylim=(2.6,-.6),xlabel='Reference recall difference (points)');ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
    fig.text(.03,.025,'Ranges assign unclear single-case judgments; dots show question-level interval midpoints.\nThese are annotation ranges, not confidence intervals. All fixed cases remain in the primary comparisons.',fontsize=8,color='#444')
    fig.subplots_adjust(left=.18,right=.98,wspace=.36,bottom=.24,top=.83);save(fig,'rq-interaction-effects')
    fig,axes=plt.subplots(1,2,figsize=(11,4.8),sharey=True)
    for ax,sel,title in zip(axes,['random','complementary'],['Random membership','Complementary membership']):
        for cond,color,label in [('private',GRAY,'Private revision'),('ordinary',GOLD,'Ordinary discussion'),('facilitated',RED,'Facilitated discussion')]:
            vals=[coverage(sel,s) for s in ['initial','update_'+cond,'public_'+cond,'readout_'+cond]]
            lo=[v[0] for v in vals];hi=[v[1] for v in vals];ax.plot(range(4),lo,'o-',color=color,lw=1.7,label=label);ax.fill_between(range(4),lo,hi,color=color,alpha=.13)
        ax.set(title=title,xticks=range(4),xticklabels=['Initial\nanswers','Agent\nupdates','Collected\nrecord','Consolidated\nanswer']);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    axes[0].set_ylabel('Human-reference positions recovered (%)');axes[1].legend(frameon=False,fontsize=9,loc='upper right')
    fig.text(.03,.02,_prompt('rq-development-closure-20261119', 'render.58.21'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.09,right=.98,wspace=.12,bottom=.28,top=.88);save(fig,'rq-discovery-and-readout')
    fig,axes=plt.subplots(1,2,figsize=(10.8,4.6),sharey=True)
    for name,color,label in [('all',INK,'Whole candidate pool'),('qwen',GRAY,'Qwen candidates'),('mistral',RED,'Mistral candidates')]:
        ks=sorted({r['k'] for r in exact['accumulation'] if r['population']==name});lo=[];hi=[];tok=[]
        for k in ks:
            rows=[r for r in exact['accumulation'] if r['population']==name and r['k']==k];lo.append(100*statistics.mean(r['lower'] for r in rows));hi.append(100*statistics.mean(r['upper'] for r in rows));tok.append(statistics.mean(r['generation_tokens'] for r in rows))
        for ax,x in zip(axes,[ks,tok]):ax.plot(x,lo,'o-',color=color,label=label,lw=1.7);ax.fill_between(x,lo,hi,color=color,alpha=.12)
    axes[0].set(xlabel='Number of independent initial answers',ylabel='Human-reference positions recovered (%)',title='Accumulation within the fixed bank');axes[1].set(xlabel='Initial generation tokens (input + output)',title='The same answers by generation expenditure');axes[0].legend(frameon=False,fontsize=8)
    for ax in axes:ax.grid(alpha=.15);ax.set_axisbelow(True)
    fig.text(.03,.02,'Exact expected recall and expenditure for uniform sampling from each fixed candidate pool; five questions.\nAccumulation is monotone by set construction. It does not establish a benefit from interaction or repeated sampling of one specification.',fontsize=8,color='#444')
    fig.subplots_adjust(left=.09,right=.98,wspace=.12,bottom=.24,top=.87);save(fig,'rq-accumulation')
    support=collections.Counter()
    for r in context['participant_support_summary']:support.update(r['support_bins'])
    fig,axes=plt.subplots(1,2,figsize=(10.8,4.5))
    counts=[support[x] for x in ['1','2-3','4+']];axes[0].bar(range(3),counts,color=[INK,GOLD,GRAY],width=.6)
    for i,v in enumerate(counts):axes[0].text(i,v+3,str(v),ha='center')
    axes[0].set(xticks=range(3),xticklabels=['One','Two or three','Four or more'],ylabel='Reference positions',xlabel='Contributing participants',title='How often positions appear in the panel',ylim=(0,max(counts)*1.17))
    for stage,color,label in [('initial',INK,'Initial society'),('update_facilitated',GOLD,'Facilitated updates'),('readout_facilitated',RED,'Consolidated answer')]:
        lo=[];hi=[]
        for bin_name in ['1','2-3','4+']:
            rows=[r['support_'+bin_name] for r in context['participant_support_coverage'] if r['selector']=='complementary' and r['stage']==stage];valid=[r for r in rows if r['references']]
            lo.append(100*statistics.mean(r['lower'] for r in valid));hi.append(100*statistics.mean(r['upper'] for r in valid))
        axes[1].plot(range(3),lo,'o-',color=color,label=label);axes[1].fill_between(range(3),lo,hi,color=color,alpha=.12)
    axes[1].set(xticks=range(3),xticklabels=['One','Two or three','Four or more'],ylabel='Reference positions recovered (%)',xlabel='Contributing participants',title='Complementary society: coverage by support');axes[1].legend(frameon=False,fontsize=8)
    for ax in axes:ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    fig.text(.03,.015,_prompt('rq-development-closure-20261119', 'render.84.22'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.09,right=.98,wspace=.3,bottom=.24,top=.85);save(fig,'rq-reference-frequency')


if __name__=='__main__':main()

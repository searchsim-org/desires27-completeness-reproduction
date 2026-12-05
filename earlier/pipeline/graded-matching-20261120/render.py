"""Local aggregate-only figures and full RQ tables."""
from study_prompts import prompt as _prompt
import json,os,pathlib
os.environ.setdefault('MPLCONFIGDIR','/tmp/completeness-graded-mpl')
os.environ.setdefault('XDG_CACHE_HOME','/tmp/completeness-graded-cache')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[2]/'results/graded-matching-20261120/final'
INK='#183d48';GOLD='#b18d5d';CLAY='#a44c3f';GRAY='#777777'


def main():
    r=json.loads((ROOT/'report.json').read_text());plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','pdf.fonttype':42})
    def save(fig,name):
        for ext in ['png','svg','pdf']:fig.savefig(ROOT/(name+'.'+ext),dpi=190,bbox_inches='tight')
        plt.close(fig)
    def cov(sel,cond,metric,mode='primary'):return next(x for x in r['coverage'] if x['selector']==sel and x['condition']==cond and x['metric']==metric and x['mode']==mode)
    labels={'complementary':'Complementary members','top_individual':'Strongest individuals','random':'Random members'}
    fig,axes=plt.subplots(1,2,figsize=(10.8,4.5),sharey=True)
    for ax,cond,title in zip(axes,['private','ordinary'],['After private revision','After ordinary peer exposure']):
        for i,sel in enumerate(labels):
            f=cov(sel,cond,'full');b=cov(sel,cond,'substantive');ff=100*f['lower'];pp=100*(b['lower']-f['lower']);uu=100*(b['upper']-b['lower'])
            left=0
            for v,color,label in [(ff,INK,'Full'),(pp,GOLD,'Partial'),(uu,GRAY,'Unclear')]:
                ax.barh(i,v,left=left,color=color,height=.55,alpha=.5 if label=='Unclear' else 1,label=label if i==0 and ax is axes[0] else None)
                if v>=4:ax.text(left+v/2,i,f'{v:.1f}',ha='center',va='center',color='white' if color==INK else '#111',fontsize=9)
                left+=v
        ax.set(yticks=range(3),yticklabels=list(labels.values()),ylim=(2.6,-.6),xlim=(0,100),xlabel='Reference positions expressed (%)',title=title);ax.grid(axis='x',alpha=.13);ax.set_axisbelow(True)
    axes[0].legend(frameon=False,fontsize=8,ncol=3,loc='upper left',bbox_to_anchor=(0,-.18))
    fig.text(.02,.005,_prompt('graded-matching-20261120', 'render.30.22'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.22,right=.98,wspace=.22,bottom=.29,top=.87);save(fig,'graded-endpoint-coverage')
    specs=[('selection_ordinary_minus_top_individual','Complementary versus strongest\nafter ordinary exposure'),('selection_ordinary_minus_random','Complementary versus random\nafter ordinary exposure'),('selection_private_minus_top_individual','Complementary versus strongest\nafter private revision'),('selection_private_minus_random','Complementary versus random\nafter private revision'),('selection_by_exposure_top_individual','Additional selection benefit from exposure\nversus strongest individuals'),('selection_by_exposure_random','Additional selection benefit from exposure\nversus random membership')]
    fig,ax=plt.subplots(figsize=(11,6))
    for i,(key,label) in enumerate(specs):
        for offset,metric,color,text in [(-.10,'full',INK,'Full-position recall'),(.10,'substantive',GOLD,'Full or partial expression')]:
            a=next(x for x in r['comparisons'] if x['mode']=='audit_sensitivity' and x['metric']==metric and x['comparison']==key)
            ax.hlines(i+offset,a['lower'],a['upper'],color=color,lw=2)
            ax.plot([a['lower'],a['upper']],[i+offset]*2,'|',color=color,ms=9,label=text if i==0 else None)
    ax.axvline(0,color=GRAY,lw=.8,ls='--');ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True);ax.set(yticks=range(len(specs)),yticklabels=[a[1] for a in specs],ylim=(len(specs)-.4,-.6),xlabel='Difference (percentage points)',title='Does complementary membership improve the final answer?')
    ax.legend(frameon=False,fontsize=8,loc='upper left',bbox_to_anchor=(0,-.11))
    fig.text(.02,.005,'Ranges preserve observed ordinal disagreement and reviewed-map uncertainty; they are not confidence intervals or semantic error bounds.\nAdditional selection benefit subtracts the membership difference after private revision. All effects concern five fixed development questions.',fontsize=8,color='#444')
    fig.subplots_adjust(left=.43,right=.98,bottom=.22,top=.90);save(fig,'graded-selection-rq')
    fig,ax=plt.subplots(figsize=(10,4.6))
    sels=['top_individual','complementary','random'];names=['Strongest individuals','Complementary members','Random members']
    for i,sel in enumerate(sels):
        for offset,metric,color,label in [(-.1,'full',INK,'Full-position recall'),(.1,'substantive',GOLD,'Full or partial expression')]:
            a=next(x for x in r['comparisons'] if x['mode']=='audit_sensitivity' and x['metric']==metric and x['comparison']=='ordinary_minus_private_'+sel)
            ax.hlines(i+offset,a['lower'],a['upper'],color=color,lw=2.6);ax.plot([a['lower'],a['upper']],[i+offset]*2,'|',color=color,ms=10,label=label if i==0 else None)
    ax.axvline(0,color=GRAY,lw=.8,ls='--');ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True);ax.set(yticks=range(3),yticklabels=names,ylim=(2.6,-.6),xlabel='Ordinary discussion minus private revision (points)',title='What discussion adds to each society')
    ax.legend(frameon=False,fontsize=8,loc='upper left',bbox_to_anchor=(0,-.15))
    fig.text(.02,.005,_prompt('graded-matching-20261120', 'render.51.22'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.25,right=.98,bottom=.31,top=.87);save(fig,'graded-interaction-rq')
    lines=['# Complete graded endpoint RQ tables','','Full-position recall and substantive expression are separate quantities. Ranges allow recorded unknowns and observed audit disagreement; they are not confidence intervals.','']
    for title,key,head,fields in [('Coverage','coverage',['Mode','Measure','Membership','Condition','Lower (%)','Upper (%)'],['mode','metric','selector','condition']),('Comparisons','comparisons',['Mode','Measure','Comparison','Lower (points)','Upper (points)'],['mode','metric','comparison'])]:
        lines.extend(['## '+title,'','| '+' | '.join(head)+' |','| '+' | '.join(['---']*len(head))+' |'])
        for a in r[key]:
            scale=100 if key=='coverage' else 1
            lines.append('| '+' | '.join([str(a[f]) for f in fields]+[f'{scale*a[v]:.3f}' for v in ['lower','upper']])+' |')
        lines.append('')
    (ROOT/'rq-tables.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':main()

"""Scientific planning figure from aggregate-only sensitivity scenarios."""
from study_prompts import prompt as _prompt
import json,os,pathlib
os.environ.setdefault('MPLCONFIGDIR','/tmp/completeness-confirm-planning-mpl')
os.environ.setdefault('XDG_CACHE_HOME','/tmp/completeness-confirm-planning-cache')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[2]/'results/parallel-rq-closure-20261120'


def main():
    d=json.loads((ROOT/'confirm-planning.json').read_text());rows=d['precision_rows'];ink='#183d48';gold='#b18d5d';clay='#a44c3f'
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
    fig,axes=plt.subplots(1,2,figsize=(10.8,4.6))
    for inflation,color in [(1.,ink),(1.5,gold),(2.,clay)]:
        data=[r for r in rows if r['metric']=='full' and r['questions']==55 and r['sd_inflation']==inflation and r['assumed_true_effect_pp']==2.]
        ks=[1,3,5];lo=[];hi=[]
        for k in ks:
            vv=[r['approx95_halfwidth_pp'] for r in data if r['seeds']==k];lo.append(min(vv));hi.append(max(vv))
        axes[0].plot(ks,lo,'o-',color=color,label=f'{inflation:g}× development SD');axes[0].fill_between(ks,lo,hi,color=color,alpha=.14)
        pp=[r for r in rows if r['metric']=='full' and r['questions']==55 and r['seeds']==3 and r['sd_inflation']==inflation and r['assumed_between_fraction']==.5]
        pp=sorted(pp,key=lambda r:r['assumed_true_effect_pp']);axes[1].plot([r['assumed_true_effect_pp'] for r in pp],[100*r['probability_lower_bound_above_zero'] for r in pp],'o-',color=color)
    axes[0].axhline(d['dev_one_reference_anchor_pp'],ls='--',color='#777',lw=.8);axes[0].set(xticks=[1,3,5],xlabel='Seeds per question',ylabel='Approximate interval half-width (points)',title='Precision comes mainly from questions')
    axes[0].legend(frameon=False,fontsize=8);axes[1].set(xlabel='Assumed true full-recall gain (points)',ylabel='Chance lower bound exceeds zero (%)',title='55 questions and three seeds',ylim=(0,100));axes[1].axvline(d['dev_one_reference_anchor_pp'],ls='--',color='#777',lw=.8)
    for ax in axes:ax.grid(alpha=.15);ax.set_axisbelow(True)
    fig.text(.02,.01,_prompt('parallel-rq-closure-20261120', 'confirm_plot.26.21'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.08,right=.98,wspace=.27,bottom=.28,top=.87)
    for ext in ['png','svg']:fig.savefig(ROOT/('confirm-precision-sensitivity.'+ext),dpi=190,bbox_inches='tight')


if __name__=='__main__':main()

"""Aggregate-only direct-synthesis figure and complete comparison tables."""
from study_prompts import prompt as _prompt
import json,os,pathlib
os.environ.setdefault('MPLCONFIGDIR','/tmp/completeness-direct-mpl')
os.environ.setdefault('XDG_CACHE_HOME','/tmp/completeness-direct-cache')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[2]/'results/parallel-rq-closure-20261120'
INK='#183d48';GOLD='#b18d5d';GRAY='#777777'


def main():
    r=json.loads((ROOT/'direct-report.json').read_text());plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','pdf.fonttype':42})
    sels=['top_individual','complementary','random'];labels=['Strongest individuals','Complementary members','Random members']
    fig,axes=plt.subplots(1,2,figsize=(12,4.8),sharey=True)
    for ax,comparison,title in zip(axes,['ordinary_minus_direct','private_minus_direct'],['Ordinary discussion versus direct synthesis','Private revision versus direct synthesis']):
        for i,sel in enumerate(sels):
            for offset,metric,color,label in [(-.1,'full',INK,'Full-position recall'),(.1,'substantive',GOLD,'Full or partial expression')]:
                a=next(x for x in r['comparisons'] if x['mode']=='existing_frontier_sensitivity' and x['metric']==metric and x['selector']==sel and x['comparison']==comparison)
                ax.hlines(i+offset,a['lower'],a['upper'],color=color,lw=2.4);ax.plot([a['lower'],a['upper']],[i+offset]*2,'|',color=color,ms=9,label=label if i==0 and ax is axes[0] else None)
        ax.axvline(0,color=GRAY,lw=.8,ls='--');ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True);ax.set(title=title,yticks=range(3),yticklabels=labels,ylim=(2.6,-.6),xlabel='Reference coverage difference (points)')
    axes[0].legend(frameon=False,fontsize=8,ncol=2,loc='upper left',bbox_to_anchor=(0,-.16))
    fig.text(.02,.005,_prompt('parallel-rq-closure-20261120', 'direct_figures.23.22'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.2,right=.98,wspace=.25,bottom=.31,top=.87)
    for ext in ['png','svg','pdf']:fig.savefig(ROOT/('direct-comparison.'+ext),dpi=190,bbox_inches='tight')
    plt.close(fig)
    lines=['# Existing direct-synthesis comparisons','','All837 source/reference pairs are retained. Ranges are conditional annotation ranges, not confidence intervals. Direct-synthesis endpoints have no new independent frontier audit.','',
        '| Mode | Measure | Membership | Comparison | Lower (points) | Upper (points) |','| --- | --- | --- | --- | --- | --- |']
    for a in r['comparisons']:lines.append('| '+' | '.join([a['mode'],a['metric'],a['selector'],a['comparison'],f"{a['lower']:.3f}",f"{a['upper']:.3f}"] )+' |')
    lines.append('');(ROOT/'direct-tables.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':main()

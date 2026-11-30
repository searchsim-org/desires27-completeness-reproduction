"""Aggregate audit and mechanism figures; raw case text stays remote."""
from study_prompts import prompt as _prompt
import collections,json,os,pathlib
os.environ.setdefault('MPLCONFIGDIR','/tmp/completeness-resolution-mpl')
os.environ.setdefault('XDG_CACHE_HOME','/tmp/completeness-resolution-cache')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[2]/'results/matching-resolution-20261120'
INK='#183d48';CLAY='#a44c3f';GOLD='#b18d5d';GRAY='#777777'


def main():
    r=json.loads((ROOT/'report.json').read_text());m=json.loads((ROOT/'mechanism-report.json').read_text())
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','pdf.fonttype':42})
    def save(fig,name):
        for ext in ['png','svg','pdf']:fig.savefig(ROOT/(name+'.'+ext),dpi=190,bbox_inches='tight')
        plt.close(fig)
    table=r['probability_audit']['table']
    rows=[('Effect-enriched positives (50)',[12,38,0]),('Random positives (50)',[table.get('True/True',0),table.get('True/False',0),table.get('True/None',0)]),('Random negatives (50)',[table.get('False/False',0),table.get('False/True',0),table.get('False/None',0)])]
    fig,axes=plt.subplots(1,2,figsize=(12,4.8))
    for i,(label,values) in enumerate(rows):
        left=0
        for v,color,name in zip(values,[INK,CLAY,GOLD],['Agree','Disagree','Unresolved']):
            axes[0].barh(i,v,left=left,color=color,height=.55,label=name if i==0 else None)
            if v:axes[0].text(left+v/2,i,str(v),ha='center',va='center',color='white' if color!=GOLD else '#111',fontsize=9)
            left+=v
    axes[0].set(yticks=range(3),yticklabels=[a[0] for a in rows],ylim=(2.65,-.65),xlim=(0,50),xlabel='Audited source/reference pairs',title='Agreement in difficult and random cases')
    axes[0].legend(frameon=False,fontsize=8,ncol=3,loc='upper center',bbox_to_anchor=(.5,-.19))
    names=[('deepseek-flash','DeepSeek (38 disputes)'),('claude-opus-5-5','Opus (17 sampled disputes)')]
    for i,(model,label) in enumerate(names):
        d=next(a for a in r['diagnostics'] if a['model']==model and a['group']=='old_positive_dispute');left=0
        values=[d['statuses'].get('full',0),d['statuses'].get('partial',0),d['statuses'].get('absent',0),d['cases']-sum(d['statuses'].get(k,0) for k in ['full','partial','absent'])]
        for v,color,name in zip(values,[INK,GOLD,CLAY,GRAY],['Full','Partial','Absent','Unresolved']):
            width=100*v/d['cases'];axes[1].barh(i,width,left=left,color=color,height=.5,label=name if i==0 else None)
            if v:axes[1].text(left+width/2,i,str(v),ha='center',va='center',color='white' if color in [INK,CLAY,GRAY] else '#111',fontsize=9)
            left+=width
    axes[1].set(yticks=range(2),yticklabels=[a[1] for a in names],ylim=(1.65,-.65),xlim=(0,100),xlabel='Share of diagnostic cases (%)',title='What the positive disputes contain')
    axes[1].legend(frameon=False,fontsize=8,ncol=4,loc='upper center',bbox_to_anchor=(.5,-.19))
    fig.text(.02,.005,_prompt('matching-resolution-20261120', 'render.39.22'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.2,right=.98,wspace=1.1,bottom=.3,top=.88);save(fig,'matching-diagnosis')
    fig,ax=plt.subplots(figsize=(10.6,5.1))
    specs=[('Membership after ordinary discussion','top_individual','membership'),('Additional membership benefit from discussion','top_individual','interaction'),('Membership after ordinary discussion','random','membership'),('Additional membership benefit from discussion','random','interaction')]
    for i,(label,comparator,kind) in enumerate(specs):
        for offset,color,mode in [(-.1,GRAY,'primary'),(.1,INK,'audited_uncertainty')]:
            if kind=='membership':
                d=next(a for a in r['comparisons'] if a['selector']=='complementary' and a['comparison']=='selection_readout_ordinary_minus_'+comparator)
                lo,hi=(d['primary_lower_pp'],d['primary_upper_pp']) if mode=='primary' else (d['updated_audit_lower_pp'],d['updated_audit_upper_pp'])
            else:
                d=next(a for a in m['selection_by_exposure'] if a['mode']==mode and a['comparator']==comparator and a['exposure']=='ordinary');lo,hi=d['mean_lower_pp'],d['mean_upper_pp']
            ax.hlines(i+offset,lo,hi,color=color,lw=2);ax.plot([lo,hi],[i+offset]*2,'|',color=color,ms=9,label=('Primary labels' if mode=='primary' else 'Observed audit disagreement allowed') if i==0 else None)
    ax.axvline(0,color=GRAY,lw=.8,ls='--');ax.set(yticks=range(4),yticklabels=[label+'\nversus '+('strongest individuals' if comparator=='top_individual' else 'random membership') for label,comparator,_ in specs],ylim=(3.6,-.6),xlabel='Difference in final-answer reference recall (points)',title='Does complementary selection benefit from discussion?')
    ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True);ax.legend(frameon=False,fontsize=8,loc='upper left',bbox_to_anchor=(0,-.15))
    fig.text(.02,.005,'Five development questions. Additional benefit subtracts the membership difference after private revision.\nRanges allow shared unknown labels; they are not confidence intervals and do not bound unreviewed semantic error.',fontsize=8,color='#444')
    fig.subplots_adjust(left=.44,right=.98,bottom=.27,top=.88);save(fig,'selection-mechanism')
    fig,ax=plt.subplots(figsize=(10.3,4.6))
    labels=[('both_initial','Both rosters initially expressed the view'),('complementary_only_initial','Only complementary members expressed it'),('comparator_only_initial','Only strongest individuals expressed it'),('neither_initial','Neither roster initially expressed it')]
    for i,(key,label) in enumerate(labels):
        for offset,color,mode in [(-.09,GRAY,'primary'),(.09,INK,'audited_uncertainty')]:
            d=next(a for a in m['strata'] if a['mode']==mode and a['comparator']=='top_individual' and a['condition']=='ordinary' and a['initial_stratum']==key)
            lo,hi=d['mean_lower_pp'],d['mean_upper_pp'];ax.hlines(i+offset,lo,hi,color=color,lw=2);ax.plot([lo,hi],[i+offset]*2,'|',color=color,ms=9,label=('Primary labels' if mode=='primary' else 'Observed audit disagreement allowed') if i==0 else None)
    ax.axvline(0,color=GRAY,lw=.8,ls='--');ax.set(yticks=range(4),yticklabels=[a[1] for a in labels],ylim=(3.6,-.6),xlabel='Contribution to final-answer recall difference (points)',title='Which perspectives account for the selection signal?')
    ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True);ax.legend(frameon=False,fontsize=8,loc='upper left',bbox_to_anchor=(0,-.15))
    fig.text(.02,.005,_prompt('matching-resolution-20261120', 'render.63.22'),fontsize=8,color='#444')
    fig.subplots_adjust(left=.43,right=.98,bottom=.31,top=.87);save(fig,'selection-perspectives')


if __name__=='__main__':main()

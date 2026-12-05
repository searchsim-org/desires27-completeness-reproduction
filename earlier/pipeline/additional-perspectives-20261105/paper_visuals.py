#!/usr/bin/env python3
"""Build paper assets exclusively from local aggregate results."""
from study_prompts import prompt as _prompt
from pathlib import Path
import json
import statistics as st
import subprocess
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

BASE = Path(__file__).resolve().parents[2]
PAPER = BASE / 'build/supplementary'
NOTES = BASE / 'results/additional-perspectives-20261105'
RESULTS = NOTES / 'results'


def rows(name, channel, axis, sensitivity, frame='participant'):
    d = json.loads((RESULTS / (name + '-aggregate.json')).read_text())
    return [r for r in d['paired_cells'] if r['frame'] == frame and r['judge'] == channel
            and r['axis'] == axis and r['sensitivity'] == sensitivity]


def mean(rs, side, metric):
    assert len(rs) in [3, 15, 30]
    return st.mean(r[side][metric] for r in rs)


def run():
    tex = Path(subprocess.check_output(['kpsewhich', 'LinLibertine_R.otf'], text=True).strip()).parent
    for name in ['LinLibertine_R.otf', 'LinLibertine_RB.otf', 'LinBiolinum_R.otf', 'LinBiolinum_RB.otf']:
        font_manager.fontManager.addfont(str(tex / name))
    plt.rcParams.update({'font.family': 'Linux Biolinum O', 'font.size': 8.3,
                         'axes.labelsize': 8, 'axes.titlesize': 9.3, 'svg.fonttype': 'none',
                         'pdf.fonttype': 42, 'axes.edgecolor': '#4d5866',
                         'text.color': '#1d2733', 'axes.labelcolor': '#1d2733',
                         'xtick.color': '#4d5866', 'ytick.color': '#4d5866'})
    fig, axs = plt.subplots(2, 2, figsize=(7.0, 3.9), sharex=True, sharey=True)
    methods = [('reviewed-expression', 'reviewed_all_expression', 'role_aware', 'Extracted units'),
               ('reviewed-raw-set-comparison', 'direct_raw_set', 'raw_set_audit', 'Full responses')]
    for col, (name, ch, sens, label) in enumerate(methods):
        for row, axis in enumerate(['position', 'consideration']):
            ax = axs[row, col]
            rr = rows(name, ch, axis, sens)
            for family, color, marker, offset in [('mistral', '#1d2733', 's', -.045),
                                                   ('qwen', '#1F5A96', 'o', .045)]:
                selected = [r for r in rr if r['family'] == family]
                ys = []
                for x, metric in enumerate(['public_coverage', 'endpoint_coverage']):
                    issues = sorted({r['issue'] for r in selected})
                    vals = [100 * mean([r for r in selected if r['issue'] == issue],
                                       'discussion_minus_private', metric) for issue in issues]
                    ax.scatter([x + offset] * len(vals), vals, s=13, marker=marker,
                               facecolors='white', edgecolors=color, linewidths=.65, zorder=2)
                    ys.append(st.mean(vals))
                ax.plot([offset, 1 + offset], ys, color=color, marker=marker,
                        markersize=4.5, linewidth=1.55, label=family.capitalize(), zorder=3)
            ax.axhline(0, color='#4d5866', linewidth=.65, linestyle=(0,(3,3)), zorder=1)
            operation = 'Matching extracted units' if col == 0 else 'Matching full responses'
            ax.set_title(f"({chr(97 + row*2+col)}) {'Positions' if row == 0 else 'Supporting considerations'}\n{operation}", loc='left', pad=7)
            ax.set_xticks([0, 1], ['Public\nstatements', 'Final\nanswers'])
            ax.tick_params(axis='both', length=2.5, width=.6)
            ax.set_xlim(-.22, 1.22)
            ax.set_ylim(-4.4, 3.45)
            ax.set_yticks([-4,-2,0,2])
            for side in ['top','right']:ax.spines[side].set_visible(False)
            for side in ['left','bottom']:ax.spines[side].set_linewidth(.55)
            if col == 0:ax.set_ylabel('Deliberation −\nprivate continuation (pp)')
    handles, labels = axs[0,0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(.53,1.015),
               ncol=2, frameon=False, handlelength=2.0, columnspacing=2)
    fig.subplots_adjust(left=.085, right=.985, top=.83, bottom=.14, wspace=.23, hspace=.53)
    out = PAPER / 'figures'; out.mkdir(exist_ok=True)
    fig.savefig(RESULTS / 'paper-discovery-endpoint.svg', facecolor='white')
    # Outline figure glyphs to avoid CFF embedding mismatches in PDF consumers.
    outlined = RESULTS / 'paper-discovery-endpoint-outlined.svg'
    with plt.rc_context({'svg.fonttype': 'path'}):
        fig.savefig(outlined, facecolor='white')
    subprocess.run(['rsvg-convert', '--format=pdf', '--output',
                    str(out / 'discovery-endpoint.pdf'), str(outlined)], check=True)
    fig.savefig(RESULTS / 'paper-discovery-endpoint.png', dpi=220, facecolor='white')
    plt.close(fig)
    svg = (RESULTS / 'paper-discovery-endpoint.svg').read_text()
    svg = svg[svg.index('<svg'):]
    svg = svg.replace('<svg ', '<svg role="img" aria-labelledby="paper-discovery-title paper-discovery-desc" ', 1)
    i = svg.index('>') + 1
    svg = svg[:i] + '<title id="paper-discovery-title">Cumulative and endpoint coverage</title><desc id="paper-discovery-desc">Differences between discussion and private continuation across two models, two content axes, and two automated procedures.</desc>' + svg[i:]
    (RESULTS / 'paper-discovery-endpoint.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Cumulative and endpoint coverage</title><style>body{margin:24px;background:white;color:#1d2733}main{max-width:1050px;margin:auto}svg{width:100%;height:auto}</style><main>'+svg+'</main></html>')

    records = []
    for name, ch, sens, label in methods:
        for axis, axislabel in [('position','Positions'),('consideration','Considerations')]:
            rr = rows(name,ch,axis,sens)
            vals = [100 * mean(rr, side, metric) for metric in ['public_coverage','endpoint_coverage']
                    for side in ['private','discussion']]
            delta = 100 * mean(rr,'discussion_minus_private','endpoint_coverage')
            records.append(label+' & '+axislabel+' & '+' & '.join(f'{v:.2f}' for v in vals)+f' & ${delta:+.2f}$ '+r'\\')
    table = _prompt('additional-perspectives-20261105', 'paper_visuals.98.12')+ '\n'.join(records[:2])+ '\n'+r'\addlinespace'+'\n'+'\n'.join(records[2:])+r'''
\bottomrule
\end{tabular}
\end{table*}
'''
    (PAPER/'tables/reference-coverage.tex').write_text(table)
    addrows = []
    for ch,label in [('reviewed_own_claim','Individual units'),('new_underlying_family','New idea families'),
                      ('all_parent_components_supported','All units supported')]:
        rr = rows('reviewed-additional-claims',ch,'all_distinct_claims',
                  'corrected_expression_reviewed_classes','additional_to_observed_panel')
        vals = [mean(rr,side,metric) for metric in ['public_count','endpoint_count']
                for side in ['private','discussion']]
        addrows.append(label+' & '+' & '.join(f'{v:.3f}' for v in vals)+' '+r'\\')
    table = r'''\begin{table}[t]
\centering
\caption{Additional information absent from the participant statements, averaged over 30 paired settings. New idea families group variants of the same idea. The last row requires supporting evidence, where needed, for every unit extracted from the same statement. Rows overlap and must not be summed.}
\label{tab:additional-coverage}
\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}p{0.40\columnwidth}rrrr@{}}
\toprule
 & \multicolumn{2}{c}{Cumulative} & \multicolumn{2}{c}{Endpoint} \\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}
Additional information & Private & Delib. & Private & Delib. \\
\midrule
'''+ '\n'.join(addrows)+r'''
\bottomrule
\end{tabular}
\end{table}
'''
    (PAPER/'tables/additional-coverage.tex').write_text(table)
    print('Generated vector figure, self-contained HTML, and two TeX tables from aggregates.')


if __name__ == '__main__':run()

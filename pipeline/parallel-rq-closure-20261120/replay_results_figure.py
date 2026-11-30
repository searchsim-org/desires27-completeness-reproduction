"""Plot completed aggregate scores only; never read case or source data."""
from study_prompts import prompt as _prompt
import json, os, pathlib
os.environ.setdefault('MPLCONFIGDIR', '/tmp/completeness-replay-mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parents[2] / 'results/parallel-rq-closure-20261120'
INK, GOLD = '#183d48', '#b18d5d'


def main():
    report = json.loads((ROOT / 'corrected-hosted-results.json').read_text())
    assert report['status'] == 'complete corrected replay-v3 BASIC hosted review'
    primary = report['original_reference_frame']
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False,
                         'svg.fonttype': 'none'})
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.3), sharey=True)
    frames = {r['fold']: r['reference_count'] for r in primary['coverage'] if r['metric'] == 'full'}
    labels = [f'Question {i + 1} ({frames[i]} positions)' for i in range(5)] + ['Equal-question mean']
    for ax, metric, title in zip(axes, ['full', 'substantive'],
                                 ['Fully expressed positions', 'Full or partial expression']):
        extent = [0.]
        for offset, comparison, color, name in [(-.11, 'ordinary_minus_private', INK, 'Versus private revision'),
                                                 (.11, 'ordinary_minus_direct', GOLD, 'Versus direct synthesis')]:
            rows = sorted([r for r in primary['paired_question_means'] if r['metric'] == metric and r['comparison'] == comparison], key=lambda r: r['fold'])
            total = next(r for r in primary['contrasts'] if r['metric'] == metric and r['comparison'] == comparison)
            values = [(r['lower_pp'], r['upper_pp']) for r in rows] + [(total['lower_pp'], total['upper_pp'])]
            for i, (a, b) in enumerate(values):
                ax.hlines(i + offset, a, b, color=color, linewidth=2)
                ax.plot((a + b) / 2, i + offset, marker='D' if i == 5 else 'o',
                        color=color, markersize=6 if i == 5 else 4.5,
                        label=name if i == 0 and metric == 'full' else None)
                extent += [a, b]
        span = max(abs(v) for v in extent) * 1.18 + .4
        ax.set_xlim(-span, span)
        ax.axvline(0, color='#777777', linewidth=.9, linestyle='--')
        ax.axhline(4.5, color='#cccccc', linewidth=.7)
        ax.grid(axis='x', color='#dddddd', linewidth=.6)
        ax.set_axisbelow(True)
        ax.set(title=title, xlabel='Discussion minus comparator (percentage points)',
               yticks=range(6), yticklabels=labels, ylim=(5.5, -.5))
    fig.suptitle('Does discussion improve the society’s final coverage?', x=.02, ha='left',
                 fontsize=15, color=INK, fontweight='bold')
    axes[0].legend(frameon=False, fontsize=9, loc='upper left', bbox_to_anchor=(0, -.15))
    fig.text(.02, .015,
             _prompt('parallel-rq-closure-20261120', 'replay_results_figure.48.13'),
             fontsize=8, color='#444444')
    fig.subplots_adjust(left=.23, right=.98, top=.83, bottom=.28, wspace=.22)
    for extension in ['png', 'svg']:
        fig.savefig(ROOT / ('corrected-comparison.' + extension), dpi=190, bbox_inches='tight')
    plt.close(fig)


if __name__ == '__main__':
    main()

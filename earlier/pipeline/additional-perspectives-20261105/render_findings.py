#!/usr/bin/env python3
"""Local report from aggregate counts only; never reads sources or judge labels."""
from study_prompts import prompt as _prompt
from pathlib import Path
import csv
import html
import json
import statistics as st

BASE = Path(__file__).resolve().parents[2]
NOTES = BASE / 'results/additional-perspectives-20261105'
RESULTS = NOTES / 'results'
TOPICS = dict(zip([
    '372096cc45e6dbbf6c7905e6cd9bab05487e749d1973b36c1344218ba069bca6',
    'bc67c7a8ff72ff06140895adf9acb56a77f17f1433d21ffb00490ef02aafb725',
    'de192c1615691524489c421795fcb82260884ca7a16d7417ac0c48a2ee7462be',
    'ed0e6977f893365a26020c611084a21caad854d4c4bd9144f6b4ac75f8a98b31',
    'ffd836ad063ce3fc49090a8e425672f5dead938a5f27732987847ee464acd2ea'],
    ['Afterlife', 'Automation', 'Custody', 'Work', 'UBI']))


def data(name):
    return json.loads((RESULTS / (name + '-aggregate.json')).read_text())


def rows(name, channel, axis, frame='participant', sensitivity=None):
    return [r for r in data(name)['paired_cells'] if r['frame'] == frame
            and r['judge'] == channel and r['axis'] == axis
            and (sensitivity is None or r['sensitivity'] == sensitivity)]


def mean(rs, key, side='discussion_minus_private'):
    vals = [r[side][key] for r in rs]
    if not vals or any(v is None for v in vals):
        return None
    return st.mean(vals)


def table(headers, records):
    return '<table><thead><tr>' + ''.join('<th>' + html.escape(str(h)) + '</th>' for h in headers) + '</tr></thead><tbody>' + ''.join(
        '<tr>' + ''.join('<td>' + html.escape(str(v)) + '</td>' for v in row) + '</tr>' for row in records) + '</tbody></table>'


def render():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 10, 'svg.fonttype': 'none'})
    fig, axs = plt.subplots(2, 2, figsize=(10.5, 6.6), sharex=True, sharey=True)
    methods = [('reviewed-expression', 'reviewed_all_expression', 'role_aware', 'Extracted claims'),
               ('reviewed-raw-set-comparison', 'direct_raw_set', 'raw_set_audit', 'Complete source texts')]
    for col, (name, ch, sensitivity, label) in enumerate(methods):
        for row, axis in enumerate(['position', 'consideration']):
            ax = axs[row, col]
            rr = rows(name, ch, axis, sensitivity=sensitivity)
            for family, color, offset in [('mistral', '#0072B2', -.06), ('qwen', '#D55E00', .06)]:
                selected = [r for r in rr if r['family'] == family]
                ys = []
                for x, metric in enumerate(['public_coverage', 'endpoint_coverage']):
                    vals = [100 * mean([r for r in selected if r['issue'] == issue], metric)
                            for issue in TOPICS]
                    ax.scatter([x + offset] * 5, vals, color=color, alpha=.45, s=24)
                    ys.append(st.mean(vals))
                ax.plot([offset, 1 + offset], ys, color=color, marker='D', linewidth=2, label=family.capitalize())
            ax.axhline(0, color='#555', linewidth=.8, linestyle='--')
            ax.set_title(label + ': ' + ('positions' if axis == 'position' else 'supporting considerations'))
            ax.set_xticks([0, 1], ['Ever expressed publicly', 'Final private answers'])
            ax.grid(axis='y', alpha=.16)
            if col == 0:
                ax.set_ylabel('Discussion − private continuation\n(coverage percentage points)')
    axs[0, 1].legend(frameon=False)
    fig.suptitle('Discovery and endpoint coverage under automated judgments', fontsize=14)
    fig.text(.5, .015, 'Dots: five issue means over three seeds. Diamonds: equal-issue means. Fixed N=10; descriptive development results.', ha='center', fontsize=9)
    fig.tight_layout(rect=(0, .045, 1, .95))
    fig.savefig(RESULTS / 'discovery-and-endpoint.svg')
    fig.savefig(RESULTS / 'discovery-and-endpoint.png', dpi=180)
    fig.savefig(RESULTS / 'discovery-and-endpoint.pdf')
    plt.close(fig)

    main = []
    for name, ch, sensitivity, label in methods + [
        ('reviewed-raw-set-comparison', 'epistemic_tolerance', 'raw_set_audit', 'Source texts, certainty tolerance')]:
        for axis in ['position', 'consideration']:
            rr = rows(name, ch, axis, sensitivity=sensitivity)
            main.append([label, axis, f"{100*mean(rr,'public_coverage'):+.2f}",
                         f"{100*mean(rr,'endpoint_coverage'):+.2f}",
                         f"{mean(rr,'endpoint_count','private'):.2f}",
                         f"{mean(rr,'endpoint_count','discussion'):.2f}"])
    family_table = []
    for name, ch, sensitivity, label in methods:
        for fam in ['mistral', 'qwen']:
            for axis in ['position', 'consideration']:
                rr = [r for r in rows(name, ch, axis, sensitivity=sensitivity) if r['family'] == fam]
                family_table.append([label, fam, axis, f"{mean(rr,'public_count'):+.2f}",
                                     f"{mean(rr,'endpoint_count'):+.2f}",
                                     f"{mean(rr,'initial_retained_count'):+.2f}",
                                     f"{mean(rr,'public_new_retained_count'):+.2f}",
                                     f"{mean(rr,'endpoint_only_count'):+.2f}"])
    frames = []
    for name, ch, sensitivity, label in methods:
        for frame in ['participant', 'medoid', 'alternative_medoid']:
            rr = [rows(name, ch, a, frame, sensitivity) for a in ['position', 'consideration']]
            frames.append([label, frame] + [f"{100*mean(r,'endpoint_coverage'):+.2f}" for r in rr])
    additions = []
    for ch, label in [('reviewed_own_claim', 'Supported/normative fine claims'),
                      ('new_underlying_family', 'New underlying ideas'),
                      ('known_family_refinement', 'Known-core refinements'),
                      ('all_parent_components_supported', 'All extracted parent components supported'),
                      ('new_family_parent_components_supported', 'New ideas with parent-component support')]:
        rr = rows('reviewed-additional-claims', ch, 'all_distinct_claims', 'additional_to_observed_panel',
                  'corrected_expression_reviewed_classes')
        additions.append([label] + [f"{mean(rr,k,side):.3f}" for k in ['public_count','endpoint_count']
                                   for side in ['private','discussion']])
    # Every fixed cell is available without source text or semantic records.
    exported = []
    for path in sorted(RESULTS.glob('*-aggregate.json')):
        d = json.loads(path.read_text())
        for r in d.get('paired_cells', []):
            for metric, difference in r['discussion_minus_private'].items():
                exported.append({'analysis': path.stem, **{k:r[k] for k in
                    ['family','issue','seed','frame','axis','sensitivity','judge','denominator']},
                    'topic':TOPICS[r['issue']], 'metric':metric,
                    'private':r['private'][metric], 'discussion':r['discussion'][metric], 'difference':difference})
    with (RESULTS / 'all-fixed-cells.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(exported[0])); w.writeheader(); w.writerows(exported)

    body = _prompt('additional-perspectives-20261105', 'render_findings.126.11')
    body += table(['Procedure','Axis','Public difference (pp)','Endpoint difference (pp)','Private endpoint count','Discussion endpoint count'], main)
    body += _prompt('additional-perspectives-20261105', 'render_findings.139.12')
    body += table(['Procedure','Model','Axis','Public Δ count','Endpoint Δ count','Initial retained Δ','Public-new retained Δ','Endpoint-only Δ'], family_table)
    body += _prompt('additional-perspectives-20261105', 'render_findings.144.12')
    body += table(['Procedure','Reference frame','Position endpoint Δ (pp)','Consideration endpoint Δ (pp)'], frames)
    body += _prompt('additional-perspectives-20261105', 'render_findings.148.12')
    body += table(['Outcome','Private public count','Discussion public count','Private endpoint count','Discussion endpoint count'], additions)
    body += '''<p>The small public advantage in new idea families is two additional family occurrences across 30 paired settings: 0.067 per setting. It disappears under the parent-component support requirement. That gate also excludes unassessed siblings: failure to demonstrate a discovery benefit is not evidence that interaction provides none. This is insufficient evidence that interaction reliably discovers more valid information. Additional counts have no exhaustive external denominator. Positions and considerations can refer to the same information, so their counts must not be summed as distinct ideas.</p>
<h2>Three competing explanations</h2>'''
    body += table(['Hypothesis / mechanism','Strongest alternative','Decisive prediction and comparison','Current decision / falsification'], [
        ['Interaction broadens discovery through peer exposure','Longer context, reference omissions, qualification variants, unsupported assertions','More supported, nonredundant underlying ideas than private continuation, with complete-panel comparison and parent support','Not supported here. Narrow or abandon if advantage disappears after these checks; it does under parent support.'],
        ['Interaction changes which perspectives remain expressed at the endpoint','Short-answer constraints, prompting style, normalization and matching choices','Separate public discovery from initial/public-new retention and endpoint-only expression under both measurement procedures','Endpoint direction is consistent on average. Specific retention mechanism remains uncertain because the decomposition differs. Abandon a general mechanism claim if it depends on one procedure.'],
        ['Apparent completeness mainly reflects reference and measurement choices','A substantive difference in expressed perspectives',_prompt('additional-perspectives-20261105', 'render_findings.158.136'),'Substantial absolute and frame sensitivity is observed. It remains unknown whether these errors explain the common endpoint direction. Matching signs do not independently validate the instruments.']])
    body += _prompt('additional-perspectives-20261105', 'render_findings.159.12')
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Completeness investigation findings</title><style>body{font:17px/1.65 Georgia,serif;max-width:1080px;margin:48px auto;padding:0 24px;color:#19232b;background:#fff}h1{font-size:30px;line-height:1.2}h2{font-size:23px;margin-top:2em}p{max-width:88ch}table{border-collapse:collapse;width:100%;font:13px/1.5 system-ui,sans-serif;margin:24px 0}td,th{padding:9px 10px;text-align:left;vertical-align:top;border-bottom:1px solid #ccd3d8}th{background:#edf2f6}img{width:100%;height:auto}.date{font:14px/1.5 system-ui,sans-serif;color:#52616c}a{color:#075c9c}@media print{body{margin:0;font-size:11pt}h2{break-after:avoid}tr,img{break-inside:avoid}}</style><body>' + body + '</body></html>'
    (RESULTS / 'findings.html').write_text(page)
    print(RESULTS / 'findings.html')


if __name__ == '__main__':
    render()

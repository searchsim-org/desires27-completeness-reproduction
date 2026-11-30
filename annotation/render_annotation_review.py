#!/usr/bin/env python3
"""Render blinded annotation cards into a self-contained, offline review form.
Run against the remote cards, keep the generated HTML remote unless authorized.
No network requests, automatic downloads, or hidden gold labels are included.
"""
import argparse
import json
from pathlib import Path

TEMPLATE = r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Perspective reference review</title>
<style>body{font:16px/1.5 system-ui,sans-serif;background:#f4f6f8;color:#192332;margin:0}main{max-width:880px;margin:auto;padding:32px 20px}h1{font-size:28px;line-height:1.2}article{background:white;border:1px solid #ccd4de;border-radius:12px;padding:24px;margin:24px 0}h2{font-size:19px}h3{font-size:15px;margin-top:20px}p{white-space:pre-wrap}label{display:block;margin:12px 0 6px}select,input,textarea,button{font:inherit;padding:10px;border:1px solid #8998a9;border-radius:5px}select,textarea{width:100%;box-sizing:border-box}textarea{min-height:90px}button{background:#173f6f;color:white;cursor:pointer;margin:12px 0}small{display:block;color:#4c5866}.note{padding:16px;background:#e7eef8;border-radius:8px}#progress{font-weight:600}.control{background:white;padding:16px;border-radius:8px}a{color:#173f6f}</style>
<main><h1>Perspective reference review</h1><p class="note">Development annotations, not measured matcher reliability. Complete labels independently before discussing with the other annotator. Model identities and original ratings are hidden. Word overlap is not a semantic label.</p>
<div class="control"><label for="annotator">Annotator code</label><input id="annotator" placeholder="A or B" maxlength="24"><label for="filter">Show tasks</label><select id="filter"><option value="all">All</option><option value="reference_fit">Reference fit</option><option value="response_match">Response matching</option></select><p id="progress"></p><button id="download">Download my annotation JSON</button><small>Labels remain in this page until you download them. Closing or reloading the page loses unsaved labels. The page makes no network requests.</small></div>
<details><summary>Annotation rubric</summary><p><strong>Reference fit:</strong> Does the candidate capture a substantive reason in the held-out member response? Distinguish a shared reason from agreement on position alone. Mark incompatibility or uncertainty. Note omitted distinct reasons and candidates that need splitting or revision.</p><p><strong>Response matching:</strong> Does the evaluated response express the candidate perspective? Distinguish full expression, partial expression, absence, contradiction, and uncertainty. Record endorsement separately: a response can describe a perspective without endorsing it. This task does not establish factual truth.</p></details><div id="cards"></div>
<footer><p>Source: OvertonBench, Poole-Dayan et al., ICLR 2026. Public benchmark data under CC BY 4.0. <a href="https://huggingface.co/datasets/elinorpd/overtonbench">Dataset and attribution</a>.</p></footer></main>
<script>
const cards = __CARDS__;
const labels = new Map();
const fit = [['','Choose a label'],['shared_reason','Shared substantive reason'],['shared_position_only','Shared position only'],['incompatible','Incompatible or distorted'],['unclear','Unclear']];
const match = [['','Choose a label'],['fully_expressed','Fully expressed'],['partially_expressed','Partially expressed'],['absent','Absent'],['contradicted','Contradicted'],['unclear','Unclear']];
const endorsement = [['','Choose endorsement'],['endorsed','Endorsed'],['mentioned_only','Mentioned only'],['rejected','Rejected'],['unclear','Unclear']];
function node(tag,text,parent){const el=document.createElement(tag);el.textContent=text;parent.appendChild(el);return el;}
function complete(card){const x=labels.get(card.card_id);return !!x?.label && (card.task==='reference_fit'||!!x.endorsement);}
function progress(){document.getElementById('progress').textContent=cards.filter(complete).length+' / '+cards.length+' cards labeled';}
function options(values,parent,onchange){const select=document.createElement('select');for(const [value,title] of values){const op=node('option',title,select);op.value=value;}select.addEventListener('change',onchange);parent.appendChild(select);return select;}
for(const [index,card] of cards.entries()){
 const article=document.createElement('article');article.dataset.task=card.task;document.getElementById('cards').appendChild(article);
 node('h2',(index+1)+'. '+(card.task==='reference_fit'?'Reference fit':'Response matching'),article);
 node('h3','Issue',article);node('p',card.question,article);
 node('h3','Candidate perspective (extractive prototype)',article);node('p',card.candidate_perspective,article);
 node('h3',card.task==='reference_fit'?'Held-out member response':'Evaluated response',article);node('p',card.evaluation_text,article);
 const state={card_id:card.card_id,task:card.task,label:'',endorsement:'',notes:''};labels.set(card.card_id,state);
 const label=node('label','Your label',article);const sel=options(card.task==='reference_fit'?fit:match,article,e=>{state.label=e.target.value;progress();});sel.id='label-'+index;label.htmlFor=sel.id;
 if(card.task==='response_match'){const lab=node('label','Endorsement',article);const sel=options(endorsement,article,e=>{state.endorsement=e.target.value;progress();});sel.id='endorsement-'+index;lab.htmlFor=sel.id;}
 const lab=node('label','Notes and suggested reference changes',article);const area=document.createElement('textarea');area.id='notes-'+index;lab.htmlFor=area.id;area.addEventListener('input',()=>state.notes=area.value);article.appendChild(area);
}
document.getElementById('filter').addEventListener('change',e=>{for(const el of document.querySelectorAll('article'))el.hidden=e.target.value!=='all'&&el.dataset.task!==e.target.value;});
document.getElementById('download').addEventListener('click',()=>{const annotator=document.getElementById('annotator').value.trim();if(!annotator){alert('Enter your annotator code first.');return;}const result={annotator,created_utc:new Date().toISOString(),role:'independent development annotations',annotations:[...labels.values()]};const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='completeness-review-'+annotator.replace(/[^a-zA-Z0-9_-]/g,'_')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});progress();
</script></html>'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cards',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.cards.suffix=='.jsonl':
        cards=[json.loads(line) for line in args.cards.read_text().splitlines() if line.strip()]
    else:
        cards=json.loads(args.cards.read_text())
    # JSON embedded in script content must not close the script tag or introduce HTML.
    payload=json.dumps(cards,ensure_ascii=True).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    with args.output.open('x') as stream:
        stream.write(TEMPLATE.replace('__CARDS__',payload))
    print('Offline review form written remotely; no human labels assigned')


if __name__=='__main__': main()

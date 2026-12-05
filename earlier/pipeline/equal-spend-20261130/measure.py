"""Score only new solo contributions and add their matches to the archived solo procedure."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import sys

import score
from run import SOURCE, parts
from wildscope_measure import read_votes

WILD = SOURCE.parent
BASELINE = WILD / "scoring-repair" / "scoring"
ARCHIVE = WILD / "scoring-run" / "scoring"
REFERENCE_DATA = WILD / "development-reference-provenance.remote.json"
LINKS = score.SCORE / "links.remote.json"


def load_baseline():
    manifest = score.load(BASELINE / "manifest.json")
    votes = read_votes(BASELINE, manifest)
    archived = read_votes(ARCHIVE, score.load(ARCHIVE / "manifest.json"))
    receipt = BASELINE / "links.remote.json"
    assert manifest["links_sha256"] == score.sha(receipt)
    for row in score.load(receipt):
        for arm in row["reused_original_grades"]:
            key = row["thread"], arm
            assert key not in votes and archived[key]
            votes[key] = archived[key]
    return votes


def supported_targets():
    location = WILD / "reference-audit" / "scoring"
    index = score.load(location / "manifest.json")
    grades = {}
    for key in index["packets"]:
        grades.update(score.load(location / "responses" / f"{key}.validated.remote.json")["grades"])
    output = defaultdict(set)
    for ref in score.load(REFERENCE_DATA)["references"]:
        domain, thread, cluster = ref["key"]
        key = score.digest([2026112917,domain,thread,cluster])[:24]
        if grades[key]=="F":
            output[domain,thread].add(cluster)
    return output


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    plan_path = score.RUN / "plan.remote.json"
    source = score.load(SOURCE / "plan.remote.json")
    refs = defaultdict(list)
    for data in score.load(REFERENCE_DATA)["references"]:
        domain, thread, cluster = data["key"]
        refs[domain,thread].append((cluster,data["reference_summary"]))
    rng = random.Random(2026113003)
    pending, spend, packets = [], [], {}
    for i, row in enumerate(source["development"]):
        run = score.load(score.RUN / f"thread-{i:02d}.remote.json")
        assert run["plan_sha256"]==score.sha(plan_path) and not run["replication_opened"]
        answers = [p for item in run["extra"] if item["text"] for p in parts(item["text"])]
        keys = refs[row["domain"],row["id"]]
        assert keys
        spend.append({k: run[k] for k in ("index","domain","old_tokens","budget","tokens","residual")}
                     | {"answers":len(answers),"calls":len(run["extra"])})
        rng.shuffle(answers)
        for start in range(0,len(answers),5):
            case_list, aliases = [], {}
            for cluster,text in keys:
                cid = score.digest(["equal-solo", i, cluster, start])[:24]
                aliases[cid] = cluster
                case_list.append({"id":cid,"reference":text,"requirements":{"0":text}})
            rng.shuffle(case_list)
            for offset in range(0,len(case_list),30):
                chunk = case_list[offset:offset+30]
                pending.append((i, start, {c["id"]:aliases[c["id"]] for c in chunk},
                                {"question":row["question"],"texts":answers[start:start+5],"cases":chunk}))
    rng.shuffle(pending)
    for j,(i,group,ids,item) in enumerate(pending):
        label = f"{j:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        score.save(path,score.packet([item],rubric))
        packets[label] = {"sha256":score.sha(path),"cases":len(ids),"thread":i,"group":group,"ids":ids}
    score.save(LINKS,spend)
    score.save(score.SCORE / "manifest.json",{"model":score.MODEL,"code_sha256":score.sha(Path(score.__file__)),
         "links_sha256":score.sha(LINKS),"packets":packets,"replication_opened":False})
    print(json.dumps({"packets":len(packets),"threads":len(spend),"threads_extended":sum(x["calls"]>0 for x in spend)}))


def outcomes(grade, accepted):
    return (0,1) if grade=="U" else (int(grade in accepted),)


def contrast(positions, first, soc, solo, extra, accepted):
    bounds = []
    for key in positions:
        e = [outcomes(g,accepted) for g in [solo[key], *extra[key]]]
        combined = (max(x[0] for x in e), max(x[-1] for x in e))
        values = [(a-b)*(1-s) for a in outcomes(soc[key],accepted) for b in combined
                  for s in outcomes(first[key],accepted)]
        bounds.append((min(values),max(values)))
    return [100*mean(x[j] for x in bounds) for j in (0,1)]


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert manifest["links_sha256"] == score.sha(LINKS)
    spend = score.load(LINKS)
    votes = load_baseline()
    more = defaultdict(lambda:defaultdict(list))
    for packet,data in manifest["packets"].items():
        grades = score.load(score.SCORE/"responses"/f"{packet}.validated.remote.json")["grades"]
        assert grades.keys()==data["ids"].keys()
        for cid,g in grades.items():
            more[data["thread"]][data["ids"][cid]].append(g)
    target_support = supported_targets()
    source = score.load(SOURCE / "plan.remote.json")
    rows = []
    for row, meta in zip(spend,source["development"],strict=True):
        i = row["index"]
        initial, society, solo = (votes[i,a] for a in ("initial","informed","solo"))
        assert initial.keys()==society.keys()==solo.keys()
        assert set(more[i])==set(initial) if row["answers"] else not more[i]
        positions = {"all":list(initial),"supported":sorted(target_support[meta["domain"],meta["id"]])}
        metrics = {}
        for subset,refs in positions.items():
            metrics[subset] = {label:contrast(refs,initial,society,solo,more[i],wanted)
                            for label,wanted in (("full",{"F"}),("full_or_partial",{"F","P"}))}
        rows.append({**row,"society_minus_solo_pp":metrics})
    result = {subset:{metric:[mean(r["society_minus_solo_pp"][subset][metric][i] for r in rows)
                     for i in (0,1)] for metric in ("full","full_or_partial")} for subset in ("all","supported")}
    print(json.dumps({"questions":len(rows),"mean_costs":{k:mean(r[k] for r in rows)
               for k in ("old_tokens","budget","tokens","residual")},
               "threads_extended":sum(r["calls"]>0 for r in rows),
               "society_minus_extended_solo_pp":result,"by_thread":rows,"replication_opened":False}))


if __name__ == "__main__":
    {"prepare":prepare,"aggregate":aggregate}[sys.argv[1]]()

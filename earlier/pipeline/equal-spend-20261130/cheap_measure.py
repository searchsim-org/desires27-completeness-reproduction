"""Compare newly expressed reference positions under the shared lexical probing rule."""
from collections import defaultdict
import json
from statistics import mean
import random
import sys

import measure
import run
import score

ARMS = ("society","solo")


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    plan_hash = score.sha(score.RUN/"plan.remote.json")
    old = score.load(run.SOURCE/"plan.remote.json")
    references = defaultdict(list)
    for row in score.load(measure.REFERENCE_DATA)["references"]:
        domain, thread, cluster = row["key"]
        references[domain,thread].append((cluster,row["reference_summary"]))
    rng = random.Random(2026113008)
    groups, receipts, packets = [], [], {}
    for i,row in enumerate(old["development"]):
        generated = score.load(score.RUN/f"thread-{i:02d}.remote.json")
        assert generated["plan_sha256"] == plan_hash and not generated["replication_opened"]
        records = {}
        for arm in ARMS:
            record = generated["arms"][arm]
            # A reply is one contribution. Its subparagraphs retain their binding.
            texts = [x["text"] for x in record["answers"] if x["text"]]
            records[arm] = {"answers":len(texts), "tokens":record["tokens"],
                            "turns":len(record["answers"]), "under_spend":record["under_spend"],
                            "cues":[x["cue_id"] for x in record["answers"]]}
            if not texts:
                continue
            rng.shuffle(texts)
            targets = references[row["domain"],row["id"]]
            cases, ids = [], {}
            for cluster,ref in targets:
                ident = score.digest(["cheap-route",i,arm,cluster])[:24]
                cases.append({"id":ident,"reference":ref,"requirements":{"0":ref}})
                ids[ident] = cluster
            rng.shuffle(cases)
            for start in range(0,len(cases),30):
                block = cases[start:start+30]
                groups.append((i,arm,{c["id"]:ids[c["id"]] for c in block},
                               {"question":row["question"],"texts":texts,"cases":block}))
        receipts.append({"thread":i,"domain":row["domain"],"budget":generated["budget"],"arms":records})
    rng.shuffle(groups)
    for i,(thread,arm,ids,item) in enumerate(groups):
        label = f"{i:03d}"
        path = score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet([item],rubric))
        packets[label] = {"sha256":score.sha(path),"cases":len(ids),"thread":thread,"arm":arm,"ids":ids}
    score.save(measure.LINKS,receipts)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"code_sha256":score.sha(score.RUN/"score.py"),
        "links_sha256":score.sha(measure.LINKS),"packets":packets,"replication_opened":False})
    print(json.dumps({"packets":len(packets),"threads":len(receipts)}))


def aggregate():
    manifest = score.load(score.SCORE/"manifest.json")
    assert manifest["links_sha256"] == score.sha(measure.LINKS)
    votes = defaultdict(dict)
    for p,row in manifest["packets"].items():
        grades = score.load(score.SCORE/"responses"/f"{p}.validated.remote.json")["grades"]
        assert grades.keys()==row["ids"].keys()
        dest = votes[row["thread"], row["arm"]]
        assert not (dest.keys() & row["ids"].values())
        dest.update({row["ids"][k]:v for k,v in grades.items()})
    data = score.load(run.SOURCE/"plan.remote.json")["development"]
    starts, supported = measure.load_baseline(), measure.supported_targets()
    rows = score.load(measure.LINKS)
    for e, meta in zip(rows,data,strict=True):
        i = e["thread"]
        initial = starts[i,"initial"]
        end = {}
        for arm in ARMS:
            end[arm] = votes[i,arm] if e["arms"][arm]["answers"] else dict.fromkeys(initial,"A")
            assert end[arm].keys()==initial.keys()
        targets = {"all":list(initial),"supported":sorted(supported[meta["domain"],meta["id"]])}
        e["society_minus_solo_pp"] = {name:{metric:measure.contrast(refs,initial,end["society"],end["solo"],
           defaultdict(list),labels) for metric,labels in (("full",{"F"}),("full_or_partial",{"F","P"}))}
           for name,refs in targets.items()}
    aggregate = {name:{metric:[mean(e["society_minus_solo_pp"][name][metric][i] for e in rows)
                   for i in (0,1)] for metric in ("full","full_or_partial")} for name in ("all","supported")}
    print(json.dumps({"questions":len(rows),"mean_costs":{a:mean(e["arms"][a]["tokens"] for e in rows) for a in ARMS},
          "society_minus_solo_pp":aggregate,"by_thread":rows,"replication_opened":False}))


if __name__=="__main__":
    {"prepare":prepare,"aggregate":aggregate}[sys.argv[1]]()

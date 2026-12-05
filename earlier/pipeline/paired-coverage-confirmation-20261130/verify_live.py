"""Apply the frozen witness-margin rule to real study packets and report its sensitivity."""
from collections import Counter
from copy import deepcopy
import json
import sys

import score
import hybrid
import live

FROZEN = score.RUN.with_name("paired-coverage-gold-20261130-v1")/"hybrid-aggregate.json"
DECISIONS = score.SCORE/"verified-full.remote.json"


def collect(root, links_key):
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    location=root/"scoring"
    index=score.load(location/"manifest.json")
    result=[]
    lookup=None
    if links_key=="audit":
        audit=location/"audit.remote.json"
        assert score.sha(audit)==index["links_sha256"]
        lookup=score.load(audit)
    for k,item in index["packets"].items():
        src=location/"requests"/f"{k}.json"
        assert score.sha(src)==item["sha256"]
        resultdir=location/"responses"
        grades=score.load(resultdir/f"{k}.validated.remote.json")["grades"]
        if "F" not in grades.values():
            continue
        out=score.load(resultdir/f"{k}.first.remote.json")
        nominate={c["id"]:c.get("w") for c in rubric.obj(out["output"])["cases"]}
        for group in score.load(src)["groups"]:
            for c in group["cases"]:
                cid=c["id"]
                if grades[cid]!="F":
                    continue
                start,end=nominate[cid]
                own,=[a for a in group["source_answers"] if str(start) in a and str(end) in a]
                quote="".join(own[str(i)] for i in range(start,end+1)).strip()
                decoys=group["nearby_reference_positions"][cid]
                row=(lookup[cid] if lookup is not None else item["ids"][cid])
                assert quote
                result.append({"key":row[:3],"id":cid,
                    "witness_content":{"text":quote,"reference":c["reference"],"decoys":decoys}})
    assert len({r["id"] for r in result})==len(result)
    return result


def filter_votes(original, status, unresolved=False):
    votes=deepcopy(original)
    for row in status:
        i,arm,ref=row["key"]
        assert votes[i][arm][ref]=="F"
        if not row["confirmed"]:
            votes[i][arm][ref]="U" if unresolved or row["too_long"] else "P"
    return votes


def main():
    rule=score.load(FROZEN)
    assert rule["preliminary_screen_passed"] and rule["metric"]=="margin" and rule["cutoff"]==0
    rows=collect(score.RUN,"primary")
    hybrid.predict(rows,max_length_check=True)
    status=[{"id":r["id"],"key":r["key"],"confirmed":r["margin"]>=rule["cutoff"],
             "too_long":r.get("witness_too_long",False),"margin":r["margin"]} for r in rows]
    receipt={"rule_sha256":score.sha(FROZEN),"source_manifest_sha256":score.sha(score.SCORE/"manifest.json"),
             "decisions":status}
    score.save(DECISIONS,receipt)
    raw,spend=live.read()
    strict=live.summary(filter_votes(raw,status),spend)
    sensitivity=live.summary(filter_votes(raw,status,unresolved=True),spend)
    outcomes=Counter((r["key"][1],"long" if r["too_long"] else "confirmed" if r["confirmed"]
                      else "not_confirmed") for r in status)
    print(json.dumps({"strict":strict,"unconfirmed_as_unresolved":sensitivity["effects"],
                      "witness_counts":[[*k,v] for k,v in sorted(outcomes.items())]}))


if __name__=="__main__":
    main()

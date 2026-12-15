"""Step 4: one label per channel from everything its owner said.
   y = 1  lost monetization / refused for a policy reason        y = 0  says it got monetized (and never mentions losing it)
   regained (lost, then got it back) and conflicting channels are kept apart, not trained on.
    py -3.13 build_labels.py  -> data/labels_channels.json, data/label_channels.json (ids to collect, incl. own channels)"""
import json, os
from collections import Counter, defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
OWN = [c["id"] for c in json.load(open(os.path.join(HERE, "..", "risk_checker", "channels.json"), encoding="utf-8"))]

# two labelers: Haiku (careful, slow) and Qwen2.5-14B (fast, looser). Agreement sets the weight:
#   both agree 1.0 | Haiku only 0.7 | Qwen only, Haiku not run yet 0.4 | Qwen only, Haiku said none -> dropped
H, Q = {}, {}
for l in open(os.path.join(D, "labels_raw.jsonl"), encoding="utf-8"):
    x = json.loads(l); H[x["key"]] = x
qp = os.path.join(D, "labels_raw_qwen.jsonl")
if os.path.exists(qp):
    for l in open(qp, encoding="utf-8"):
        x = json.loads(l); Q[x["key"]] = x
by = defaultdict(list)
for k in set(H) | set(Q):
    h, q = H.get(k), Q.get(k)
    hl = h["label"] if h and not h.get("other_channel") else ("none" if h else None)
    ql = q["label"] if q and not q.get("other_channel") else ("none" if q else None)
    if hl and hl != "none":
        x, w = h, (1.0 if ql == hl else 0.7)
    elif hl is None and ql and ql != "none":
        x, w = q, 0.4
    else:
        continue
    by[x["author_id"]].append({**x, "w": w})

labels, stats = {}, Counter()
for cid, xs in by.items():
    c = Counter(x["label"] for x in xs)
    neg = c["lost"] + c["rejected"]
    reasons = Counter(x.get("reason") or "unknown" for x in xs if x["label"] in ("lost", "rejected", "regained"))
    reason = next((r for r, _ in reasons.most_common() if r != "unknown"), "unknown")
    content = "; ".join(sorted({x.get("content") for x in xs if x.get("content")}))[:200]
    if c["regained"]:
        lab, y = "regained", None
    elif neg and not c["got"]:
        lab, y = ("lost" if c["lost"] else "rejected"), 1
    elif c["got"] and not neg:
        lab, y = "got", 0
    else:  # said both: trust the latest dated statement
        dated = sorted((x for x in xs if x.get("ts")), key=lambda x: x["ts"])
        last = dated[-1]["label"] if dated else None
        lab, y = ("conflict", None) if last is None else ((last, 1) if last in ("lost", "rejected") else ("regained", None))
    # a copyright-only or invalid-traffic story is a different enforcement path from the content-quality rules
    path = ("content_policy" if reason in ("inauthentic", "repetitive", "reused", "ai", "related_channels", "unknown", "other", "guidelines")
            else reason)
    labels[cid] = {"label": lab, "y": y, "reason": reason, "path": path, "content": content, "n_items": len(xs),
                   "ts": max((x.get("ts") or 0) for x in xs) or None, "w": max(x["w"] for x in xs), "name": xs[0].get("author"), "kinds": sorted({x["kind"] for x in xs})}
    stats[lab] += 1
json.dump(labels, open(os.path.join(D, "labels_channels.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
ids = list(dict.fromkeys(OWN + list(labels)))
json.dump(ids, open(os.path.join(D, "label_channels.json"), "w"))
print(dict(stats), "| reasons (y=1):", Counter(v["reason"] for v in labels.values() if v["y"] == 1).most_common(), "|", len(ids), "ids to collect")

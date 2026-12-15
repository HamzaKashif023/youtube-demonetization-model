"""Step 2: choose whose comment sections to read: on-topic videos, most-viewed first, plus every small self-report video.
    py -3.13 select_videos.py [N]   -> data/comment_videos.json"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
TOPIC = re.compile(r"moneti[sz]|demonet|ypp|partner program|reused|inauthentic|repetiti|desmonet|monetiza|monetisasi|डिमोनेट|मोनेटाइज|"
                   r"الربح|démonét|faceless|mass.produced|ai slop|ai channel", re.I)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 450
vids = {}
for l in open(os.path.join(D, "search_hits.jsonl"), encoding="utf-8"):
    h = json.loads(l)
    if not TOPIC.search(h.get("title") or ""):
        continue
    if (h.get("duration") or 0) and h["duration"] < 60:
        continue  # Shorts have few comments worth reading
    v = vids.setdefault(h["id"], {**h, "hits": 0})
    v["hits"] += 1
ranked = sorted(vids.values(), key=lambda x: -(x.get("views") or 0))
top = [v["id"] for v in ranked if (v.get("views") or 0) >= 3000][:N]
selfrep = [v["id"] for v in ranked if re.search(r"\b(my|i|we|our)\b.*(demonet|reject|lost)|मेरा", v["title"] or "", re.I) and (v.get("views") or 0) >= 300]
sel = list(dict.fromkeys(top + selfrep))
json.dump(sel, open(os.path.join(D, "comment_videos.json"), "w"))
print(len(vids), "on-topic videos;", len(top), "top +", len(selfrep), "self-reports ->", len(sel), "selected;",
      "views covered", sum(vids[v].get("views") or 0 for v in sel))

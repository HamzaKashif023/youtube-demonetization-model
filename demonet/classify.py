"""Step 3: label who says what. Headless Claude (Haiku) on the VM reads comments and self-report video titles and decides whether
the AUTHOR's own channel lost monetization, was refused it, got it, or got it back, and the reason given.
    py -3.13 classify.py            -> data/labels_raw.jsonl (one line per item) + data/labels_channels.json (one label per channel)"""
import json, os, re, sys, time, concurrent.futures as cf
sys.path.insert(0, r"C:\Claude Code\yt-algo\trends")
import vmrun

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
OUT = os.path.join(D, "labels_raw.jsonl")

PROMPT = """You label YouTube comments and video titles for a dataset about YouTube monetization. Each item was written by I of a YouTube account (the AUTHOR).
For each item decide what it says about the AUTHOR'S OWN channel (first person: "my channel", "I got", "we were"):
- "lost": the author's channel was demonetized / removed from the YouTube Partner Program / lost monetization (including "again", or still waiting on an appeal).
- "rejected": the author applied for monetization and was refused (never had it).
- "got": the author's channel was accepted / got monetized (and says nothing about losing it).
- "regained": the author lost or was refused monetization and later got it (back).
- "none": anything else: questions, opinions, advice, other people's channels, fear it might happen, jokes, ads, unclear.
Also give:
- "reason": what the author says YouTube cited or what they believe caused it: one of inauthentic, repetitive, reused, ai, copyright, guidelines, invalid_traffic, related_channels, other, unknown. Use "unknown" if not stated. For got/none use "unknown".
- "other_channel": true if the channel they talk about is clearly a DIFFERENT channel from the account writing (e.g. "my second channel", "my main channel got..."), else false.
- "content": a few words on what kind of videos the author says the channel makes, or "" if not said (e.g. "ai history stories", "gaming clips", "relaxing music").
Answer ONLY a JSON array, one object per item, in order: [{{"i": 0, "label": "...", "reason": "...", "other_channel": false, "content": ""}}, ...]

Items:
{items}"""


def batches(items, n):
    for i in range(0, len(items), n):
        yield items[i:i + n]


def run_batch(b):
    lines = "\n".join(f'{k}. [{x["kind"]}] {x["text"][:600]!r}' for k, x in enumerate(b))
    for attempt in range(3):
        try:
            text, cost = vmrun.claude(PROMPT.format(items=lines), model="claude-haiku-5-5", timeout=900)
            arr = vmrun.parse_json(text)
            if isinstance(arr, list) and len(arr) >= len(b) * 0.9:
                res = []
                for a in arr:
                    k = a.get("i")
                    if isinstance(k, int) and 0 <= k < len(b):
                        res.append({**b[k], **{x: a.get(x) for x in ("label", "reason", "other_channel", "content")}})
                return res
        except Exception as e:
            print("batch error", str(e)[:200], flush=True)
            time.sleep(5)
    return []


def items():
    out = []
    # comments
    for l in open(os.path.join(D, "comments_raw.jsonl"), encoding="utf-8"):
        v, (st, r) = json.loads(l)
        if st != "ok":
            continue
        for c in r["kept"]:
            if c.get("author_id") and not c.get("is_uploader"):
                out.append({"kind": "comment", "author_id": c["author_id"], "author": c.get("author"), "text": c["text"], "ts": c.get("ts"),
                            "src": v, "key": "c:" + str(c.get("cid"))})
    # uploaders' own titles (self-reports)
    seen = set()
    for l in open(os.path.join(D, "search_hits.jsonl"), encoding="utf-8"):
        h = json.loads(l)
        if h["id"] in seen:
            continue
        seen.add(h["id"])
        t = h.get("title") or ""
        if re.search(r"\b(my|our|i|we|mera|meu|mi|mon|ma)\b|मेरा|मेरे", t, re.I):
            out.append({"kind": "video title", "author_id": h["channel_id"], "author": h.get("channel"), "text": t + " — " + (h.get("desc") or "")[:200],
                        "ts": None, "src": h["id"], "key": "v:" + h["id"]})
    # Reddit posts/comments that link exactly one YouTube channel (the author's channel when they say "my channel")
    rp = os.path.join(D, "reddit_items.json")
    if os.path.exists(rp):
        for it in json.load(open(rp, encoding="utf-8")):
            if len(it.get("channel_ids") or []) == 1:
                body = (("[post title] " + it["post_title"] + " | ") if it.get("post_title") else "") + it["body"]
                out.append({"kind": "reddit " + it["kind"] + " that links the author's YouTube channel", "author_id": it["channel_ids"][0],
                            "author": it.get("author"), "text": body[:900], "ts": it.get("created"), "src": "reddit", "key": "r:" + str(it["id"])})
    return out


if __name__ == "__main__":
    all_items = items()
    done = set()
    if os.path.exists(OUT):
        done = {json.loads(l)["key"] for l in open(OUT, encoding="utf-8")}
    todo = [x for x in all_items if x["key"] not in done]
    print(len(all_items), "items,", len(todo), "to label", flush=True)
    with cf.ThreadPoolExecutor(int(os.environ.get("PAR", "6"))) as ex, open(OUT, "a", encoding="utf-8") as f:
        for i, res in enumerate(ex.map(run_batch, list(batches(todo, 120))), 1):
            for r in res:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print("batch", i, "->", len(res), flush=True)

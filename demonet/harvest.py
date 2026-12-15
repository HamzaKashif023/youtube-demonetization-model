"""Step 1: find videos where creators talk about losing (or getting) monetization.
Searches YouTube (yt-dlp, no API quota) in several languages, both by relevance and by upload date.
Output: data/search_hits.jsonl  (one line per video: id, title, channel_id, channel, views, query, family)
   py -3.13 harvest.py"""
import json, os, subprocess, sys, concurrent.futures as cf

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "search_hits.jsonl")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

NEG = [  # lost / refused monetization
    "my channel got demonetized", "my channel was demonetized", "i got demonetized", "channel demonetized inauthentic content",
    "demonetized for inauthentic content", "demonetized for reused content", "demonetized for repetitious content",
    "demonetized repetitive content", "channel demonetized 2026", "youtube demonetized my channel", "removed from youtube partner program",
    "removed from YPP", "YPP rejected reused content", "monetization rejected reused content", "monetization rejected inauthentic content",
    "monetization rejected 2026", "rejected from youtube partner program", "ypp application rejected", "lost monetization youtube",
    "demonetized again appeal rejected", "faceless channel demonetized", "ai channel demonetized", "my ai channel got demonetized",
    "youtube demonetized all my channels", "related channels demonetized", "channel demonetized after review",
    "demonetized channel update", "demonetization appeal rejected", "inauthentic content appeal", "reused content appeal rejected",
    "shorts channel demonetized", "compilation channel demonetized", "music channel demonetized", "relaxing music channel demonetized",
    "kids channel demonetized", "gaming channel demonetized reused content", "reaction channel demonetized", "movie recap channel demonetized",
    "story channel demonetized", "reddit story channel demonetized", "history channel demonetized ai", "top 10 channel demonetized",
    "facts channel demonetized", "news channel demonetized", "meditation channel demonetized", "sleep music channel demonetized",
    "anime channel demonetized", "clips channel demonetized", "podcast clips demonetized", "ai voice channel demonetized",
    "text to speech channel demonetized", "slideshow channel demonetized", "lofi channel demonetized", "AdSense balance removed youtube",
    # other languages
    "चैनल डिमोनेटाइज हो गया", "मेरा चैनल डिमोनेटाइज", "reused content demonetized hindi", "inauthentic content channel demonetize hindi",
    "monetization reject ho gaya reused content", "canal desmonetizado", "mi canal fue desmonetizado", "contenido reutilizado desmonetizado",
    "canal desmonetizado conteúdo reutilizado", "meu canal foi desmonetizado", "conteúdo não autêntico desmonetizado",
    "channel saya didemonetisasi", "konten yang digunakan ulang demonetisasi", "تم إلغاء تحقيق الربح من قناتي", "قناتي تم إيقاف الربح",
    "chaîne démonétisée", "ma chaîne démonétisée contenu réutilisé", "kanal demonetized wiederverwendeter inhalt",
    "kanalım demonetize oldu", "kênh bị tắt kiếm tiền nội dung sử dụng lại", "channel demonetized urdu", "channel demonetized tagalog",
]
POS = [  # got (or got back) monetization
    "my channel got monetized", "i got monetized", "finally monetized", "channel monetized 2026", "monetization approved",
    "ypp approved", "youtube partner program approved", "got accepted into youtube partner program", "channel monetized faceless",
    "faceless channel monetized", "ai channel monetized", "my ai channel got monetized", "monetized in 30 days", "shorts channel monetized",
    "monetization approved 2026", "i got remonetized", "remonetized after inauthentic content", "remonetized after reused content",
    "channel got monetized after rejection", "ypp approved after reapply", "मेरा चैनल मोनेटाइज हो गया", "channel monetize ho gaya",
    "mi canal fue monetizado", "meu canal foi monetizado", "channel saya dimonetisasi", "قناتي تم تحقيق الربح",
]


def search(q, family, mode, n=100):
    prefix = "ytsearchdate" if mode == "date" else "ytsearch"
    try:
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "--flat-playlist", "-J", f"{prefix}{n}:{q}"],
                           capture_output=True, timeout=240, encoding="utf-8", errors="replace")
        d = json.loads(r.stdout or "null") or {}
    except Exception as e:
        print("FAIL", q, e, flush=True)
        return []
    out = []
    for e in d.get("entries") or []:
        if not e or not e.get("channel_id"):
            continue
        out.append({"id": e["id"], "title": e.get("title"), "channel_id": e["channel_id"], "channel": e.get("channel"),
                    "views": e.get("view_count"), "duration": e.get("duration"), "query": q, "family": family, "mode": mode,
                    "desc": (e.get("description") or "")[:500]})
    return out


if __name__ == "__main__":
    jobs = [(q, "lost", m) for q in NEG for m in ("rel", "date")] + [(q, "got", m) for q in POS for m in ("rel", "date")]
    done = set()
    if os.path.exists(OUT):
        for l in open(OUT, encoding="utf-8"):
            x = json.loads(l)
            done.add((x["query"], x["mode"]))
    jobs = [j for j in jobs if (j[0], j[2]) not in done]
    print(len(jobs), "searches to run", flush=True)
    with cf.ThreadPoolExecutor(8) as ex, open(OUT, "a", encoding="utf-8") as f:
        futs = {ex.submit(search, *j): j for j in jobs}
        for i, fu in enumerate(cf.as_completed(futs), 1):
            rows = fu.result()
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            if i % 10 == 0:
                print(i, "done", flush=True)
    print("finished")

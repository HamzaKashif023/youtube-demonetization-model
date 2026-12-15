"""Channel -> numeric features for the demonetization model. Pure Python (used locally and inside Modal).
Ads / Join-button facts are NOT features: they describe the outcome (current monetization), not its causes. They are returned
separately in `outcome_facts` for checking labels."""
import math, re, statistics, itertools, html
from collections import Counter
from xml.etree import ElementTree as ET

NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}

LEX = {  # niche / format words seen in titles (any language where it matters)
    "kw_compilation": r"compilation|compilación|compilação|best moments|highlights",
    "kw_top_n": r"\btop ?\d+|\b\d+ (best|things|facts|ways|reasons|signs|places|most)",
    "kw_best_review": r"\bbest\b|review|vs\.?\b|\bversus\b|unboxing",
    "kw_facts": r"facts?\b|did you know|explained|truth about",
    "kw_story": r"\bstor(y|ies)\b|kahani|कहानी|historia\b|tale",
    "kw_reddit": r"reddit|r/|aita|askreddit",
    "kw_ai": r"\bai\b|a\.i\.|artificial intelligence|chatgpt|midjourney|sora|veo",
    "kw_music": r"music|song|songs|playlist|mix\b|beats?|remix|lofi|lo-fi|instrumental|piano|guitar",
    "kw_sleep_relax": r"sleep|relax|calm|meditation|ambien|rain sounds|white noise|asmr|study|focus|healing|frequency|hz\b",
    "kw_kids": r"for kids|kids song|nursery|cartoons? for|toddlers?\b|cocomelon|baby shark|learn colou?rs|abc song|kids learning|for children",
    "kw_gaming": r"minecraft|roblox|fortnite|gta|gameplay|let'?s play|walkthrough|gaming|free fire|pubg|bgmi|valorant|cod\b",
    "kw_movie": r"movie|film|recap|ending explained|series|episode|season \d|anime|manga|drama",
    "kw_news": r"news|breaking|latest|update|खबर|samachar|noticias",
    "kw_motivation": r"motivat|quotes?|stoic|success|mindset|wisdom|lessons|life advice|self.improvement",
    "kw_religion": r"bible|prayer|jesus|god\b|allah|quran|islam|hindu|bhajan|psalm|sermon",
    "kw_horror": r"horror|creepy|scary|paranormal|ghost|haunted|true crime|mystery|unsolved",
    "kw_satisfying": r"satisfying|oddly|slime|cutting|restoration|cleaning|pressure washing",
    "kw_reaction": r"reaction|reacts?\b|reacting",
    "kw_clips": r"clips?\b|podcast|interview|shorts?\b|#shorts|viral|funny moments|memes?",
    "kw_history": r"history|historical|ancient|medieval|empire|war\b|wwii|ww2|civilization",
    "kw_finance": r"stock|crypto|bitcoin|invest|money|finance|economy|rich|wealth|trading",
    "kw_health": r"health|doctor|diet|weight loss|disease|symptoms|cure|remedy|medical",
    "kw_tutorial": r"how to|tutorial|guide|tips|step by step|beginners",
    "kw_vlog": r"\bvlog|my day|day in (my|the) life|\bmy\b.*(family|wife|husband|kids)",
    "kw_prank": r"prank|challenge|24 hours|last to",
    "kw_cars": r"\bcars?\b|truck|engine|bmw|tesla|motorcycle",
    "kw_sports": r"football|soccer|nba|nfl|cricket|ufc|wwe|goal|highlights",
}
LEX = {k: re.compile(v, re.I) for k, v in LEX.items()}
CATS = ["Music", "Entertainment", "Education", "Gaming", "People & Blogs", "Film & Animation", "Howto & Style", "Science & Technology",
        "News & Politics", "Comedy", "Sports", "Travel & Events", "Autos & Vehicles", "Pets & Animals", "Nonprofits & Activism"]


def norm(s):
    s = (s or "").lower()
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"\d+", "0", s)
    return re.sub(r"[^\w0 #\[\]()|]+", " ", s).split()


def parse_rss(xml):
    if not xml:
        return []
    try:
        root = ET.fromstring(xml)
    except Exception:
        return []
    out = []
    for e in root.findall("a:entry", NS):
        g = e.find("m:group", NS)
        st = g.find("m:community/m:statistics", NS) if g is not None else None
        out.append({"id": e.findtext("yt:videoId", default="", namespaces=NS), "title": e.findtext("a:title", default="", namespaces=NS),
                    "published": e.findtext("a:published", default="", namespaces=NS),
                    "desc": g.findtext("m:description", default="", namespaces=NS) if g is not None else "",
                    "views": int(st.get("views")) if st is not None and st.get("views", "").isdigit() else None})
    return out


def _ham(a, b):
    return sum(x != y for x, y in zip(a, b)) / max(1, len(a))


def _tsim(a, b):
    return 0.5 * (1 - _ham(a["dhash"], b["dhash"])) + 0.5 * (1 - sum(abs(x - y) for x, y in zip(a["color"], b["color"])) / len(a["color"]) / 255)


def _med(x):
    return statistics.median(x) if x else 0.0


def _l(x):
    return math.log10(1 + max(0, x or 0))


def features(rec):
    import datetime as dt
    f = {}
    vids = [v for v in rec.get("videos") or [] if v.get("title")]
    shorts = rec.get("shorts") or []
    rss = parse_rss(rec.get("rss"))
    short_ids = {s["id"] for s in shorts}
    titles = [v["title"] for v in vids] or [s["title"] for s in shorts if s.get("title")]
    n_long, n_short = len(vids), len(shorts)
    f["log_subs"] = _l(rec.get("subs"))
    f["n_long"] = n_long
    f["n_shorts"] = n_short
    f["shorts_share"] = n_short / max(1, n_long + n_short)
    lv = [v["views"] for v in vids if v.get("views") is not None]
    sv = [s["views"] for s in shorts if s.get("views") is not None]
    f["log_med_views_long"] = _l(_med(lv))
    f["log_med_views_short"] = _l(_med(sv))
    f["views_per_sub"] = (_med(lv) / rec["subs"]) if rec.get("subs") else 0
    f["views_cv"] = (statistics.pstdev(lv) / statistics.mean(lv)) if len(lv) > 2 and statistics.mean(lv) > 0 else 0
    f["top_video_share"] = max(lv) / sum(lv) if lv and sum(lv) > 0 else 0
    f["views_recent_vs_older"] = (_l(_med(lv[:15])) - _l(_med(lv[15:]))) if len(lv) >= 25 else 0
    # titles
    toks = [set(norm(t)) for t in titles]
    df = Counter(w for s in toks for w in s)
    boiler = {w for w, n in df.items() if n >= max(3, 0.3 * len(titles))}
    f["title_boiler"] = statistics.mean(len(s & boiler) / max(1, len(s)) for s in toks) if toks else 0
    skel = Counter(" ".join(w if w in boiler else "_" for w in norm(t)) for t in titles)
    sk = Counter(re.sub(r"(_ )+_?", "_ ", s).strip() for s in skel.elements())
    f["top_pattern_share"] = sk.most_common(1)[0][1] / len(titles) if titles else 0
    pairs = list(itertools.combinations(toks[:40], 2))
    f["title_jaccard"] = statistics.mean(len(a & b) / max(1, len(a | b)) for a, b in pairs) if pairs else 0
    lens = [len(t) for t in titles]
    f["title_len_mean"] = statistics.mean(lens) if lens else 0
    f["title_len_std"] = statistics.pstdev(lens) if len(lens) > 1 else 0
    f["title_caps"] = statistics.mean(sum(c.isupper() for c in t) / max(1, sum(c.isalpha() for c in t)) for t in titles) if titles else 0
    f["title_emoji"] = statistics.mean(bool(re.search(r"[\U0001F300-\U0001FAFF☀-➿]", t)) for t in titles) if titles else 0
    f["title_hashtag"] = statistics.mean("#" in t for t in titles) if titles else 0
    f["title_digit"] = statistics.mean(bool(re.search(r"\d", t)) for t in titles) if titles else 0
    f["title_bracket"] = statistics.mean(bool(re.search(r"[\[(]", t)) for t in titles) if titles else 0
    f["title_pipe"] = statistics.mean(("|" in t) for t in titles) if titles else 0
    f["title_nonascii"] = statistics.mean(sum(ord(c) > 127 for c in t) / max(1, len(t)) for t in titles) if titles else 0
    alltext = " \n ".join(titles)
    for k, rx in LEX.items():
        f[k] = statistics.mean(bool(rx.search(t)) for t in titles) if titles else 0
    # descriptions (RSS has the full text)
    descs = [r["desc"] for r in rss if r.get("desc")]
    line_sets = [set(" ".join(norm(l)) for l in d.split("\n") if len(norm(l)) >= 3) for d in descs]
    ldf = Counter(l for s in line_sets for l in s)
    bl = {l for l, n in ldf.items() if n >= max(2, 0.5 * len(line_sets))}
    ch = lambda s: sum(len(x) for x in s)
    f["desc_boiler"] = statistics.mean(ch(s & bl) / max(1, ch(s)) for s in line_sets) if line_sets else 0
    f["desc_len"] = _l(statistics.mean(len(d) for d in descs)) if descs else 0
    f["desc_empty"] = 1 - len(descs) / max(1, len(rss)) if rss else 1
    f["desc_links"] = statistics.mean(len(re.findall(r"https?://", d)) for d in descs) if descs else 0
    f["desc_affiliate"] = statistics.mean(bool(re.search(r"amzn\.to|amazon\.[a-z.]+/.*tag=|[?&]tag=|affiliate|commission", d, re.I)) for d in descs) if descs else 0
    f["desc_hashtags"] = statistics.mean(len(re.findall(r"#\w+", d)) for d in descs) if descs else 0
    f["desc_chapters"] = statistics.mean(bool(re.search(r"^\s*\d{1,2}:\d\d", d, re.M)) for d in descs) if descs else 0
    f["desc_ai_mention"] = statistics.mean(bool(re.search(r"\bai\b|artificial intelligence|ai.generated|elevenlabs|midjourney|text.to.speech|tts", d, re.I)) for d in descs) if descs else 0
    f["desc_credit"] = statistics.mean(bool(re.search(r"credit|source|footage|licensed|creative commons|copyright|fair use", d, re.I)) for d in descs) if descs else 0
    f["desc_social"] = statistics.mean(bool(re.search(r"instagram|tiktok|patreon|twitter|x\.com|facebook|discord", d, re.I)) for d in descs) if descs else 0
    f["chan_desc_len"] = _l(len(rec.get("desc") or ""))
    f["chan_desc_ai"] = float(bool(re.search(r"\bai\b|artificial intelligence|ai.generated", rec.get("desc") or "", re.I)))
    # durations
    durs = [v["dur"] for v in vids if v.get("dur")]
    f["dur_log_med"] = _l(_med(durs))
    f["dur_cv"] = statistics.pstdev(durs) / statistics.mean(durs) if len(durs) > 2 else 0
    f["dur_lt4"] = statistics.mean(d < 240 for d in durs) if durs else 0
    f["dur_gt20"] = statistics.mean(d > 1200 for d in durs) if durs else 0
    f["dur_gt60"] = statistics.mean(d > 3600 for d in durs) if durs else 0
    # pacing (RSS: last 15 uploads, long + shorts)
    times = sorted(dt.datetime.fromisoformat(r["published"]) for r in rss if r.get("published"))
    if len(times) >= 3:
        span = max(1e-6, (times[-1] - times[0]).total_seconds() / 86400)
        f["uploads_per_day"] = (len(times) - 1) / span
        gaps = [(b - a).total_seconds() / 3600 for a, b in zip(times, times[1:])]
        f["gap_cv"] = statistics.pstdev(gaps) / statistics.mean(gaps) if statistics.mean(gaps) > 0 else 0
        f["min_gap_h"] = _l(min(gaps))
        ang = [(t.hour + t.minute / 60) / 24 * 2 * math.pi for t in times]
        R = math.hypot(statistics.mean(math.cos(a) for a in ang), statistics.mean(math.sin(a) for a in ang))
        f["tod_spread_h"] = math.sqrt(-2 * math.log(max(R, 1e-9))) * 24 / (2 * math.pi)
        f["same_minute_share"] = Counter(t.strftime("%H:%M") for t in times).most_common(1)[0][1] / len(times)
        f["on_the_hour"] = statistics.mean(t.minute == 0 and t.second < 5 for t in times)
        f["rss_short_share"] = statistics.mean(r["id"] in short_ids for r in rss)
    else:
        for k in ("uploads_per_day", "gap_cv", "min_gap_h", "tod_spread_h", "same_minute_share", "on_the_hour", "rss_short_share"):
            f[k] = 0
    f["few_rss"] = float(len(times) < 3)
    # thumbnails
    th = rec.get("thumbs") or []
    sims = [_tsim(a, b) for a, b in itertools.combinations(th, 2)]
    f["thumb_sim_mean"] = statistics.mean(sims) if sims else 0
    f["thumb_sim_p90"] = sorted(sims)[int(0.9 * (len(sims) - 1))] if sims else 0
    # full video facts (yt-dlp player data for 1-2 videos)
    w = [x for x in rec.get("vfacts") or [] if isinstance(x, dict) and "err" not in x]
    f["has_vfacts"] = float(bool(w))
    f["age_restricted"] = float(any((x.get("age_limit") or 0) > 0 for x in w))
    f["chapters"] = statistics.mean(x.get("chapters", 0) > 0 for x in w) if w else 0
    f["manual_captions"] = statistics.mean(x.get("manual_captions", 0) > 0 for x in w) if w else 0
    f["n_tags"] = statistics.mean(len(x.get("tags") or []) for x in w) if w else 0
    f["cc_license"] = float(any(x.get("license") and "Creative" in x["license"] for x in w))
    f["like_rate"] = statistics.mean((x.get("likes") or 0) / max(1, x.get("views") or 0) for x in w) if w else 0
    f["comment_rate"] = statistics.mean((x.get("comments") or 0) / max(1, x.get("views") or 0) for x in w) if w else 0
    f["max_height"] = max((x.get("height") or 0) for x in w) / 1000 if w else 0
    f["music_track"] = float(any(x.get("music_tracks") for x in w))
    ww = [x for x in rec.get("watch") or [] if "err" not in x]
    f["synthetic_label"] = statistics.mean(bool(x.get("synthetic")) for x in ww) if ww else 0
    cats = Counter(x.get("category") for x in w)
    top = cats.most_common(1)[0][0] if cats else None
    for c in CATS:
        f["cat_" + re.sub(r"\W+", "_", c).strip("_").lower()] = float(top == c)
    langs = Counter((x.get("lang") or "")[:2] for x in w if x.get("lang"))
    lang = langs.most_common(1)[0][0] if langs else ""
    for lg in ("en", "hi", "es", "pt", "ar", "id", "fr", "de", "ur", "tr"):
        f["lang_" + lg] = float(lang == lg)
    return f


def outcome_facts(rec):
    w = [x for x in rec.get("watch") or [] if "err" not in x]
    return {"ads_share": statistics.mean(x.get("ads", 0) > 0 for x in w) if w else None,
            "join_button": any(x.get("sponsor") for x in w) if w else None, "n_watch": len(w)}


def text_for_embedding(rec):
    vids = [v for v in rec.get("videos") or [] if v.get("title")]
    t = [v["title"] for v in vids[:30]] or [s.get("title") or "" for s in (rec.get("shorts") or [])[:30]]
    return (rec.get("name") or "") + "\n" + "\n".join(t)

"""Demonetization predictor: data collection on Modal (plain yt-dlp + public pages, no cookies, no API quota).

    py -3.13 -m modal run demonet_modal.py::comments --src data/comment_videos.json      comments of the chosen videos
    py -3.13 -m modal run demonet_modal.py::channels --src data/label_channels.json      raw data per labeled channel

Raw results land on the Modal volume "demonet" and are also written locally under data/.
Each container makes at most ~28 YouTube requests with pauses and stops at the first bot check; unfinished work goes to a
fresh container (new IP), up to 4 rounds."""
import json, os, random, re, time
import modal

image = (modal.Image.debian_slim(python_version="3.12")
         .pip_install("yt-dlp[default]", "deno", "pillow", "numpy")
         .add_local_python_source("features"))
app = modal.App("demonet", image=image)
vol = modal.Volume.from_name("demonet", create_if_missing=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
KW = re.compile(r"moneti[sz]|demonet|ypp|partner program|reused|inauthentic|repetiti|adsense|approv|reject|desmonet|monetizad|"
                r"monetisasi|डिमोनेट|मोनेटाइज|मोनेटाइजेशन|الربح|démonét|appeal|reappl|faceless|mass.produced|terminated|ads? (are )?off",
                re.I)


def _yt(args, timeout=300):
    import subprocess, sys
    try:
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-warnings", "--socket-timeout", "30", *args],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "error", "timeout"
    low = (r.stderr or "").lower()
    if "not a bot" in low or "sign in to confirm" in low:
        return "blocked", r.stderr[-200:]
    if r.returncode:
        return "error", (r.stderr or "").strip()[-200:]
    return "ok", r.stdout


def _get(url, timeout=30):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9", "Cookie": "SOCS=CAI; CONSENT=YES+1"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def _pause():
    time.sleep(random.uniform(1.5, 3.5))


# ---------------------------------------------------------------- comments

@app.function(timeout=3600, max_containers=250)
def comments_batch(vids):
    import tempfile
    out, used = {}, 0
    for v in vids:
        if used >= 10:  # a comment pull is ~10-25 requests
            break
        d = tempfile.mkdtemp()
        st, so = _yt(["--skip-download", "--write-comments", "--no-write-thumbnail", "--extractor-args",
                      "youtube:max_comments=1500,all,300,10;comment_sort=top", "-o", f"{d}/%(id)s", f"https://www.youtube.com/watch?v={v}"],
                     timeout=900)
        used += 1
        if st == "blocked":
            break
        if st != "ok":
            out[v] = ("error", so)
            continue
        try:
            info = json.load(open(f"{d}/{v}.info.json", encoding="utf-8"))
        except Exception as e:
            out[v] = ("error", str(e))
            continue
        cs = info.get("comments") or []
        keep = [{"cid": c.get("id"), "parent": c.get("parent"), "text": c.get("text", "")[:1200], "likes": c.get("like_count"),
                 "author_id": c.get("author_id"), "author": c.get("author"), "ts": c.get("timestamp"),
                 "is_uploader": c.get("author_is_uploader")} for c in cs if KW.search(c.get("text") or "")]
        out[v] = ("ok", {"n_comments": len(cs), "kept": keep, "title": info.get("title"), "channel_id": info.get("channel_id"),
                         "upload_date": info.get("upload_date")})
        _pause()
    return out


# ---------------------------------------------------------------- channels

def _watch_facts(vid):
    h = _get(f"https://www.youtube.com/watch?v={vid}&hl=en&gl=US").decode("utf-8", "ignore")
    if "confirm you" in h and "not a bot" in h:
        return "blocked"
    m = re.search(r"ytInitialPlayerResponse\s*=\s*(\{.+?\});(?:var|</script>)", h)
    pr = json.loads(m.group(1)) if m else {}
    mf = (pr.get("microformat") or {}).get("playerMicroformatRenderer") or {}
    vd = pr.get("videoDetails") or {}
    return {"vid": vid, "ads": len(pr.get("adPlacements") or []), "player_ads": len(pr.get("playerAds") or []),
            "status": (pr.get("playabilityStatus") or {}).get("status"), "category": mf.get("category"),
            "family_safe": mf.get("isFamilySafe"), "publish": mf.get("publishDate"), "synthetic": bool(re.search(r"Altered or synthetic content", h)),
            "sponsor": '"sponsorButton"' in h, "keywords": (vd.get("keywords") or [])[:30], "length": vd.get("lengthSeconds"),
            "chapters": h.count('"chapterRenderer"'), "lang": (re.search(r'"defaultAudioLanguage":"([^"]+)"', h) or [None, None])[1],
            "asr_captions": '"kind":"asr"' in h, "manual_captions": bool(re.search(r'"vssId":"\.[a-z]', h))}


def _video_facts(vid):
    """One full yt-dlp lookup (player API: works from datacenter IPs when watch pages don't)."""
    st, so = _yt(["-J", "--skip-download", "--no-playlist", f"https://www.youtube.com/watch?v={vid}"], timeout=300)
    if st != "ok":
        return st if st == "blocked" else {"vid": vid, "err": so[-100:]}
    d = json.loads(so)
    subs = d.get("subtitles") or {}
    return {"vid": vid, "category": (d.get("categories") or [None])[0], "tags": (d.get("tags") or [])[:40], "age_limit": d.get("age_limit"),
            "chapters": len(d.get("chapters") or []), "manual_captions": len([k for k in subs if k != "live_chat"]),
            "auto_captions": bool(d.get("automatic_captions")), "lang": d.get("language"), "likes": d.get("like_count"),
            "comments": d.get("comment_count"), "views": d.get("view_count"), "dur": d.get("duration"), "upload_date": d.get("upload_date"),
            "license": d.get("license"), "availability": d.get("availability"), "playable_in_embed": d.get("playable_in_embed"),
            "fps": max([f.get("fps") or 0 for f in d.get("formats") or []] or [0]),
            "height": max([f.get("height") or 0 for f in d.get("formats") or []] or [0]),
            "music_tracks": len([x for x in (d.get("track"), d.get("artist")) if x])}


def _thumb_sig(vid):
    import io
    from PIL import Image
    b = _get(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg")
    im = Image.open(io.BytesIO(b)).convert("RGB")
    W, H = im.size
    im = im.crop((0, int(H * 0.125), W, int(H * 0.875)))
    g = im.convert("L").resize((9, 8))
    px = list(g.getdata())
    dh = "".join("1" if px[r * 9 + c] > px[r * 9 + c + 1] else "0" for r in range(8) for c in range(8))
    col = [v for p in im.resize((4, 3)).getdata() for v in p]
    return {"vid": vid, "dhash": dh, "color": col}, b


@app.function(timeout=3600, max_containers=250, volumes={"/data": vol})
def channels_batch(cids):
    out, used = {}, 0
    for cid in cids:
        if used >= 24:
            break
        rec = {"cid": cid, "t": time.time()}
        try:
            rec["rss"] = _get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}").decode("utf-8", "ignore")
        except Exception as e:
            rec["rss"] = None
            rec["rss_err"] = str(e)[:100]
        used += 1
        st, so = _yt(["--flat-playlist", "-J", "--playlist-end", "60", f"https://www.youtube.com/channel/{cid}/videos"], timeout=600)
        used += 2
        if st == "blocked":
            break
        if st == "ok":
            d = json.loads(so)
            rec["subs"] = d.get("channel_follower_count")
            rec["name"] = d.get("channel") or d.get("uploader")
            rec["desc"] = (d.get("description") or "")[:3000]
            rec["tags"] = d.get("tags")
            rec["videos"] = [{"id": e.get("id"), "title": e.get("title"), "dur": e.get("duration"), "views": e.get("view_count"),
                              "desc": (e.get("description") or "")[:400]} for e in d.get("entries") or [] if e]
        else:
            rec["videos_err"] = so
            rec["videos"] = []
        _pause()
        st, so = _yt(["--flat-playlist", "-J", "--playlist-end", "60", f"https://www.youtube.com/channel/{cid}/shorts"], timeout=600)
        used += 2
        if st == "blocked":
            break
        rec["shorts"] = [{"id": e.get("id"), "title": e.get("title"), "views": e.get("view_count")}
                         for e in (json.loads(so).get("entries") or []) if e] if st == "ok" else []
        _pause()
        # watch-page facts for up to 3 recent long videos (ads, AI label, category, Join button)
        rec["watch"] = []
        for v in [x["id"] for x in rec["videos"][:1] if x.get("id")]:
            try:
                f = _watch_facts(v)
            except Exception as e:
                f = {"vid": v, "err": str(e)[:100]}
            used += 1
            if f == "blocked":
                break
            rec["watch"].append(f)
            _pause()
        # full facts for 2 videos (category, captions, chapters, engagement)
        rec["vfacts"] = []
        for v in [x["id"] for x in rec["videos"][:2] if x.get("id")] or [x["id"] for x in rec["shorts"][:1] if x.get("id")]:
            f = _video_facts(v)
            used += 3
            if f == "blocked":
                break
            rec["vfacts"].append(f)
            _pause()
        # thumbnails (i.ytimg.com is a CDN, not rate-limited like the site)
        rec["thumbs"] = []
        os.makedirs(f"/data/thumbs/{cid}", exist_ok=True)
        for v in [x["id"] for x in rec["videos"][:15] if x.get("id")]:
            try:
                sig, b = _thumb_sig(v)
                rec["thumbs"].append(sig)
                open(f"/data/thumbs/{cid}/{v}.jpg", "wb").write(b)
            except Exception:
                pass
        out[cid] = rec
    vol.commit()
    return out


# ---------------------------------------------------------------- orchestration (local entrypoints)

def _run(fn, items, per, outpath, rounds=4):
    done = {}
    if os.path.exists(outpath):
        for l in open(outpath, encoding="utf-8"):
            k, v = json.loads(l)
            done[k] = v
    todo = [x for x in items if x not in done]
    print(len(todo), "to do,", len(done), "already done", flush=True)
    with open(outpath, "a", encoding="utf-8") as f:
        for rnd in range(rounds):
            if not todo:
                break
            batches = [todo[i:i + per] for i in range(0, len(todo), per)]
            got = 0
            for res in fn.map(batches, return_exceptions=True, order_outputs=False):
                if isinstance(res, Exception):
                    continue
                for k, v in res.items():
                    if k not in done:
                        done[k] = v
                        f.write(json.dumps([k, v], ensure_ascii=False) + "\n")
                        got += 1
                f.flush()
            todo = [x for x in todo if x not in done]
            print(f"round {rnd + 1}: +{got}, {len(todo)} left", flush=True)
    return done


@app.local_entrypoint()
def comments(src="data/comment_videos.json", per: int = 2, rounds: int = 6):
    vids = json.load(open(src, encoding="utf-8"))
    _run(comments_batch, vids, per, "data/comments_raw.jsonl", rounds)


@app.local_entrypoint()
def channels(src="data/label_channels.json", per: int = 8, rounds: int = 4):
    cids = json.load(open(src, encoding="utf-8"))
    _run(channels_batch, cids, per, "data/channels_raw.jsonl", rounds)


# ================================================================ model: embeddings, training, scoring

gpu_image = (modal.Image.debian_slim(python_version="3.12")
             .pip_install("numpy", "torch", "sentence-transformers", "pillow", "scikit-learn")
             .add_local_python_source("features"))
cpu_image = (modal.Image.debian_slim(python_version="3.12")
             .pip_install("numpy", "pandas", "scikit-learn", "lightgbm", "scipy", "yt-dlp[default]", "deno", "pillow")
             .add_local_python_source("features"))
ZS = {  # CLIP zero-shot probes on thumbnails
    "zs_face": "a photo of a real person's face looking at the camera",
    "zs_ai_art": "an AI generated digital painting",
    "zs_game": "a video game screenshot",
    "zs_text": "big bold text on a plain background",
    "zs_cartoon": "a cartoon or animation still",
    "zs_stock": "a stock photo of a landscape or city",
    "zs_product": "a product photo on a white background",
    "zs_movie": "a still frame from a movie or tv show",
    "zs_anime": "an anime illustration",
    "zs_screenshot": "a screenshot of a website or app",
}


@app.function(image=gpu_image, gpu="L4", volumes={"/data": vol}, timeout=3 * 3600, memory=32768)
def embed(items):
    """items = [{"cid", "text"}] -> {cid: {"text": [...1024], "clip": [...768], "zs": {...}, "n_thumbs": k}} (thumbs from /data/thumbs/cid)."""
    import glob, numpy as np
    from PIL import Image
    from sentence_transformers import SentenceTransformer
    vol.reload()
    te = SentenceTransformer("BAAI/bge-m3", device="cuda")
    T = te.encode([x["text"][:4000] for x in items], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    del te
    clip = SentenceTransformer("clip-ViT-L-14", device="cuda")
    P = clip.encode(list(ZS.values()), normalize_embeddings=True)
    out = {}
    for x, t in zip(items, T):
        files = sorted(glob.glob(f"/data/thumbs/{x['cid']}/*.jpg"))[:15]
        ims = []
        for p in files:
            try:
                ims.append(Image.open(p).convert("RGB"))
            except Exception:
                pass
        if ims:
            E = clip.encode(ims, batch_size=16, normalize_embeddings=True, show_progress_bar=False)
            logits = 100 * E @ P.T
            pr = np.exp(logits - logits.max(1, keepdims=True))
            pr /= pr.sum(1, keepdims=True)
            zs = dict(zip(ZS, pr.mean(0).round(4).tolist()))
            cm = E.mean(0)
            # how alike the thumbnails look to CLIP (semantic sameness, beyond pixel hashes)
            S = E @ E.T
            k = len(E)
            zs["clip_self_sim"] = float((S.sum() - k) / max(1, k * (k - 1)))
        else:
            zs, cm = {}, np.zeros(768)
        out[x["cid"]] = {"text": t.round(5).tolist(), "clip": np.asarray(cm).round(5).tolist(), "zs": zs, "n_thumbs": len(ims)}
    return out


@app.function(image=gpu_image, volumes={"/data": vol}, timeout=4 * 3600, memory=16384)
def emb_cached(items):
    """Embeddings for items, reusing /data/emb_cache.pkl (keyed by channel id + a hash of its text)."""
    import pickle, hashlib
    vol.reload()
    path = "/data/emb_cache.pkl"
    cache = pickle.load(open(path, "rb")) if os.path.exists(path) else {}
    key = lambda x: x["cid"] + ":" + hashlib.md5(x["text"].encode()).hexdigest()[:10]
    todo = [x for x in items if key(x) not in cache]
    for res in embed.map([todo[i:i + 400] for i in range(0, len(todo), 400)]):
        for x in todo:
            if x["cid"] in res:
                cache[key(x)] = res[x["cid"]]
    pickle.dump(cache, open(path, "wb"))
    vol.commit()
    return {x["cid"]: cache[key(x)] for x in items if key(x) in cache}


def _matrix(rows, emb, pca=None, k_text=24, k_clip=16):
    """rows: [{cid, f: {...}}] -> X (numpy), names, pca models."""
    import numpy as np
    from sklearn.decomposition import PCA
    names = sorted(rows[0]["f"])
    Xh = np.array([[r["f"].get(n, 0) or 0 for n in names] for r in rows], dtype=float)
    zsn = list(ZS) + ["clip_self_sim"]
    Z = np.array([[emb.get(r["cid"], {}).get("zs", {}).get(n, np.nan) for n in zsn] for r in rows], dtype=float)
    T = np.array([emb.get(r["cid"], {}).get("text") or [0] * 1024 for r in rows], dtype=float)
    C = np.array([emb.get(r["cid"], {}).get("clip") or [0] * 768 for r in rows], dtype=float)
    if pca is None:
        pca = {"text": PCA(k_text, random_state=0).fit(T), "clip": PCA(k_clip, random_state=0).fit(C)}
    X = np.hstack([Xh, Z, pca["text"].transform(T), pca["clip"].transform(C)])
    names = names + zsn + [f"text_pc{i}" for i in range(k_text)] + [f"clip_pc{i}" for i in range(k_clip)]
    return X, names, pca


@app.function(image=cpu_image, volumes={"/data": vol}, timeout=3 * 3600, cpu=8, memory=16384)
def train(rows, emb):
    """rows: [{cid, y (1 = lost/refused monetization, 0 = got it), f: features, w: weight}]. Cross-validated report + final model."""
    import numpy as np, lightgbm as lgb, pickle
    from sklearn.model_selection import StratifiedKFold
    from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    from sklearn.impute import SimpleImputer
    from sklearn.isotonic import IsotonicRegression
    y = np.array([r["y"] for r in rows])
    w = np.array([r.get("w", 1.0) for r in rows])
    P = dict(objective="binary", learning_rate=0.03, num_leaves=15, min_data_in_leaf=20, feature_fraction=0.6, bagging_fraction=0.8,
             bagging_freq=1, lambda_l2=5.0, verbose=-1, seed=0)
    hand = sorted(rows[0]["f"])
    size_cols = ["log_subs", "n_long", "n_shorts", "log_med_views_long", "log_med_views_short"]
    report, oof_all = {}, None
    for setup in ("size_only", "handcrafted", "hand+clip", "all"):
        oof = np.zeros(len(y))
        reps = 3
        for rep in range(reps):
            skf = StratifiedKFold(5, shuffle=True, random_state=rep)
            for tr, te in skf.split(np.zeros(len(y)), y):
                rtr = [rows[i] for i in tr]
                Xtr, names, pca = _matrix(rtr, emb)
                Xte, _, _ = _matrix([rows[i] for i in te], emb, pca)
                if setup == "size_only":
                    idx = [names.index(c) for c in size_cols if c in names]
                elif setup == "handcrafted":
                    idx = [i for i, n in enumerate(names) if n in hand]
                elif setup == "hand+clip":
                    idx = [i for i, n in enumerate(names) if not n.startswith("text_pc")]
                else:
                    idx = list(range(len(names)))
                m = lgb.train(P, lgb.Dataset(Xtr[:, idx], y[tr], weight=w[tr]), num_boost_round=400)
                oof[te] += m.predict(Xte[:, idx]) / reps
        report[setup] = {"auc": round(roc_auc_score(y, oof), 4), "pr_auc": round(average_precision_score(y, oof), 4),
                         "brier": round(brier_score_loss(y, oof), 4)}
        if setup == "all":
            oof_all = oof
    # logistic baseline on everything (scaled)
    X, names, pca = _matrix(rows, emb)
    lr = make_pipeline(SimpleImputer(), StandardScaler(), LogisticRegression(C=0.1, max_iter=3000))
    oof_lr = np.zeros(len(y))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=0).split(X, y):
        oof_lr[te] = lr.fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    report["logistic_all"] = {"auc": round(roc_auc_score(y, oof_lr), 4), "pr_auc": round(average_precision_score(y, oof_lr), 4)}
    # time blind test: train on older reports, score the newest quarter (reports without a date stay in training)
    ts = np.array([r.get("ts") or 0 for r in rows], dtype=float)
    dated = np.where(ts > 0)[0]
    if len(dated) >= 80:
        cut = np.quantile(ts[dated], 0.75)
        te = np.where(ts >= cut)[0]
        tr = np.setdiff1d(np.arange(len(y)), te)
        if 0 < y[te].sum() < len(te):
            Xtr, nm, pc = _matrix([rows[i] for i in tr], emb)
            Xte, _, _ = _matrix([rows[i] for i in te], emb, pc)
            m = lgb.train(P, lgb.Dataset(Xtr, y[tr], weight=w[tr]), num_boost_round=400)
            pt = m.predict(Xte)
            report["time_blind_test"] = {"auc": round(roc_auc_score(y[te], pt), 4), "n_test": int(len(te)), "pos_test": int(y[te].sum()),
                                         "test_from": time.strftime("%Y-%m-%d", time.gmtime(cut))}
    # final model on all rows, calibrated on the out-of-fold predictions
    final = lgb.train(P, lgb.Dataset(X, y, weight=w), num_boost_round=400)
    iso = IsotonicRegression(out_of_bounds="clip").fit(oof_all, y)
    contrib = final.predict(X, pred_contrib=True)
    imp = sorted(zip(names, np.abs(contrib[:, :-1]).mean(0)), key=lambda t: -t[1])
    # direction of each top feature: mean contribution among high vs low values
    direc = {}
    for n, _ in imp[:40]:
        j = names.index(n)
        hi = X[:, j] >= np.nanmedian(X[:, j])
        direc[n] = round(float(contrib[hi, j].mean() - contrib[~hi, j].mean()), 4)
    # calibration table and lift by decile
    order = np.argsort(-oof_all)
    dec = [{"decile": d + 1, "rate": round(float(y[order[int(d * len(y) / 10):int((d + 1) * len(y) / 10)]].mean()), 3)} for d in range(10)]
    bundle = {"model": final.model_to_string(), "pca": pca, "names": names, "iso": iso, "hand": hand, "report": report,
              "n": int(len(y)), "pos": int(y.sum()), "importance": [(n, round(float(v), 4)) for n, v in imp[:60]], "direction": direc,
              "deciles": dec, "trained": time.strftime("%Y-%m-%d %H:%M")}
    pickle.dump(bundle, open("/data/model.pkl", "wb"))
    vol.commit()
    oof_out = {r["cid"]: round(float(p), 4) for r, p in zip(rows, oof_all)}
    return {k: v for k, v in bundle.items() if k not in ("model", "pca", "iso")}, oof_out


@app.function(image=cpu_image, volumes={"/data": vol}, timeout=3600, cpu=4, memory=8192)
def predict(rows, emb):
    """rows: [{cid, f}] -> [{cid, p_raw, p_cal, drivers: [(feature, contribution, value)]}] using /data/model.pkl."""
    import numpy as np, lightgbm as lgb, pickle
    vol.reload()
    b = pickle.load(open("/data/model.pkl", "rb"))
    m = lgb.Booster(model_str=b["model"])
    for r in rows:
        r["f"] = {n: r["f"].get(n, 0) for n in b["hand"]}
    X, names, _ = _matrix(rows, emb, b["pca"])
    p = m.predict(X)
    C = m.predict(X, pred_contrib=True)
    out = []
    for r, pi, ci, xi in zip(rows, p, C, X):
        top = sorted(zip(names, ci[:-1], xi), key=lambda t: -t[1])
        out.append({"cid": r["cid"], "p_raw": round(float(pi), 4), "p_cal": round(float(b["iso"].predict([pi])[0]), 4),
                    "up": [(n, round(float(c), 4), round(float(v), 4)) for n, c, v in top[:8] if c > 0],
                    "down": [(n, round(float(c), 4), round(float(v), 4)) for n, c, v in top[::-1][:5] if c < 0]})
    return out


@app.function(image=cpu_image, volumes={"/data": vol}, timeout=3600)
def score_channels(cids):
    """End to end for any channel ids: collect -> features -> embeddings -> model. Callable from the PC:
    modal.Function.from_name("demonet", "score_channels").remote([...])"""
    import features as F
    raw = {}
    todo = list(cids)
    for _ in range(4):
        if not todo:
            break
        for res in channels_batch.map([todo[i:i + 8] for i in range(0, len(todo), 8)], return_exceptions=True):
            if not isinstance(res, Exception):
                raw.update(res)
        todo = [c for c in todo if c not in raw]
    rows = [{"cid": c, "f": F.features(r)} for c, r in raw.items()]
    emb = embed.remote([{"cid": c, "text": F.text_for_embedding(r)} for c, r in raw.items()])
    preds = predict.remote(rows, emb)
    for p in preds:
        p["name"] = raw[p["cid"]].get("name")
        p["outcome"] = F.outcome_facts(raw[p["cid"]])
        p["features"] = next(r["f"] for r in rows if r["cid"] == p["cid"])
    return preds


# Behaviour that changes AFTER a channel loses monetization (views collapse, uploads stall). The data has no dates for most
# videos, so these would teach the model the outcome, not its causes. Excluded unless --leaky.
LEAKY = {"log_med_views_long", "log_med_views_short", "views_per_sub", "views_cv", "top_video_share", "views_recent_vs_older",
         "gap_cv", "uploads_per_day", "min_gap_h", "tod_spread_h", "same_minute_share", "on_the_hour", "rss_short_share", "few_rss",
         "like_rate", "comment_rate"}


@app.local_entrypoint()
def fit(min_videos: int = 5, copyright_too: bool = False, leaky: bool = False):
    """Features + embeddings for every collected channel, train, then score the own channels. Writes data/model_report.json,
    data/oof.json, data/own_scores.json, data/train_table.json."""
    import features as F
    labels = json.load(open("data/labels_channels.json", encoding="utf-8"))
    own = [c["id"] for c in json.load(open("../risk_checker/channels.json", encoding="utf-8"))]
    raw = {}
    for l in open("data/channels_raw.jsonl", encoding="utf-8"):
        k, v = json.loads(l)
        if isinstance(v, dict):
            raw[k] = v
    feats, keep = {}, []
    for cid, r in raw.items():
        n = len(r.get("videos") or []) + len(r.get("shorts") or [])
        feats[cid] = {k: v for k, v in F.features(r).items() if leaky or k not in LEAKY}
        lab = labels.get(cid)
        if cid in own or not lab or lab["y"] is None or n < min_videos:
            continue
        if not copyright_too and lab["path"] not in ("content_policy",) and lab["y"] == 1:
            continue
        keep.append(cid)
    need = list(dict.fromkeys(keep + [c for c in own if c in raw]))
    print(len(raw), "collected;", len(keep), "trainable:", sum(labels[c]["y"] == 1 for c in keep), "positive /",
          sum(labels[c]["y"] == 0 for c in keep), "negative", flush=True)
    emb = emb_cached.remote([{"cid": c, "text": F.text_for_embedding(raw[c])} for c in need])
    rows = [{"cid": c, "y": labels[c]["y"], "f": feats[c], "ts": labels[c].get("ts"), "w": labels[c].get("w", 1.0)} for c in keep]
    rep, oof = train.remote(rows, emb)
    json.dump(rep, open("data/model_report.json", "w"), indent=1)
    json.dump(oof, open("data/oof.json", "w"))
    json.dump([{"cid": c, **labels[c], "f": feats[c], "outcome": F.outcome_facts(raw[c]), "zs": emb.get(c, {}).get("zs")} for c in keep],
              open("data/train_table.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps(rep["report"], indent=1), flush=True)
    ownrows = [{"cid": c, "f": feats[c]} for c in own if c in raw]
    preds = predict.remote(ownrows, emb)
    for p in preds:
        p["name"] = raw[p["cid"]].get("name")
        p["outcome"] = F.outcome_facts(raw[p["cid"]])
        p["f"] = feats[p["cid"]]
        p["zs"] = emb.get(p["cid"], {}).get("zs")
    json.dump(preds, open("data/own_scores.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for p in sorted(preds, key=lambda x: -x["p_cal"]):
        print(f'{p["p_cal"]:.2f} {p["name"]}', [u[0] for u in p["up"][:4]])


# ================================================================ Reddit: creators who link their own channel

SUBS = ["PartneredYoutube", "NewTubers", "youtubers", "YouTubeCreators", "youtube", "SmallYTChannel", "facelessyoutube",
        "NewTubersCommunity", "YoutubeSelfPromo", "letsplay", "AiChannels", "youtubeautomation", "Youtube_Automation"]
RQ = ["demonetized", "inauthentic content", "reused content", "repetitious content", "ypp rejected", "monetization rejected",
      "removed from ypp", "lost monetization", "got monetized", "monetization approved", "ypp approved", "remonetized"]
YT_LINK = re.compile(r"youtube\.com/(?:channel/(UC[\w-]{22})|(@[\w.\-]+)|c/([\w.\-]+)|user/([\w.\-]+))", re.I)


@app.function(timeout=3 * 3600, secrets=[modal.Secret.from_name("reddit-api")])
def reddit_harvest():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "python:demonet-research:v1 (research script)"
    cid, sec = os.environ.get("REDDIT_CLIENT_ID", "").strip(), os.environ.get("REDDIT_CLIENT_SECRET", "").strip()
    r = s.post("https://www.reddit.com/api/v1/access_token", auth=(cid, sec), data={"grant_type": "client_credentials"}, timeout=30)
    s.headers["Authorization"] = "bearer " + r.json()["access_token"]
    base = "https://oauth.reddit.com"
    posts = {}
    for sub in SUBS:
        for q in RQ:
            for sort in ("new", "relevance"):
                try:
                    j = s.get(f"{base}/r/{sub}/search", params={"q": q, "restrict_sr": 1, "sort": sort, "t": "year", "limit": 100}, timeout=30).json()
                except Exception:
                    continue
                for c in (j.get("data") or {}).get("children") or []:
                    d = c["data"]
                    posts[d["id"]] = {"id": d["id"], "sub": sub, "title": d.get("title"), "text": (d.get("selftext") or "")[:3000],
                                      "url": d.get("url"), "created": d.get("created_utc"), "author": d.get("author"), "score": d.get("score"),
                                      "n_comments": d.get("num_comments")}
                time.sleep(0.7)
    # comments of on-topic posts: creators often answer with "same, here is my channel"
    out = []
    for p in posts.values():
        blob = f'{p["title"]}\n{p["text"]}\n{p["url"]}'
        if YT_LINK.search(blob):
            out.append({**p, "kind": "post", "body": blob})
        if (p["n_comments"] or 0) >= 3 and re.search(r"demonet|monetiz|ypp|inauthentic|reused|repetiti", p["title"] or "", re.I):
            try:
                j = s.get(f"{base}/comments/{p['id']}", params={"limit": 300, "depth": 3}, timeout=30).json()
            except Exception:
                continue
            stack = list((j[1].get("data") or {}).get("children") or []) if isinstance(j, list) and len(j) > 1 else []
            while stack:
                c = stack.pop()
                d = c.get("data") or {}
                if d.get("body") and YT_LINK.search(d["body"]):
                    out.append({"id": d.get("id"), "kind": "comment", "body": d["body"][:2000], "author": d.get("author"), "created": d.get("created_utc"),
                                "post_title": p["title"], "sub": p["sub"]})
                rep = d.get("replies")
                if isinstance(rep, dict):
                    stack.extend((rep.get("data") or {}).get("children") or [])
            time.sleep(0.7)
    return {"n_posts": len(posts), "with_links": out}


@app.function(timeout=3600, max_containers=50)
def resolve_handles(refs):
    """['@handle' | 'c/name' | 'user/name'] -> {ref: channel_id}"""
    out = {}
    for ref in refs:
        url = f"https://www.youtube.com/{ref}" if ref.startswith("@") else f"https://www.youtube.com/{ref}"
        try:
            h = _get(url + "/about").decode("utf-8", "ignore")
            m = re.search(r'"externalId":"(UC[\w-]{22})"', h) or re.search(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})', h)
            out[ref] = m.group(1) if m else None
        except Exception:
            out[ref] = None
        time.sleep(random.uniform(0.8, 1.6))
    return out


@app.local_entrypoint()
def reddit_resolve():
    res = json.load(open("data/reddit_raw.json", encoding="utf-8"))
    items = res["items"]
    refs = sorted({r for it in items for r in it["refs"] if not r.startswith("UC")})
    rmap = {}
    for r in resolve_handles.map([refs[i:i + 25] for i in range(0, len(refs), 25)]):
        rmap.update(r)
    for it in items:
        it["channel_ids"] = sorted({x if x.startswith("UC") else rmap.get(x) for x in it.get("refs", [])} - {None})
    json.dump(items, open("data/reddit_items.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(res["n_posts"], "posts searched;", len(items), "posts/comments link a channel;",
          sum(len(i["channel_ids"]) == 1 for i in items), "link exactly one channel")

"""Model results -> dashboard files (each {rows, meta} JSON):
  dash_model_channels.json  your channels: model percentile, calibrated score, plain-language drivers
  dash_model_factors.json   niches / thumbnail styles: share that lost monetization vs the whole training set
  dash_model_card.json      how good the model is
    py -3.13 export_model.py"""
import json, os, statistics, bisect
from collections import defaultdict
import explain

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
rep = json.load(open(os.path.join(D, "model_report.json")))
oof = json.load(open(os.path.join(D, "oof.json")))
own = json.load(open(os.path.join(D, "own_scores.json"), encoding="utf-8"))
tt = json.load(open(os.path.join(D, "train_table.json"), encoding="utf-8"))
code = [{"label": f, "value": open(os.path.join(HERE, f), encoding="utf-8").read(), "type": "code", "lang": "python"}
        for f in ("features.py", "build_labels.py", "export_model.py")]
meta = [{"label": "Trained", "value": rep["trained"]}, {"label": "Training channels", "value": f'{rep["n"]} ({rep["pos"]} lost or refused monetization)'},
        {"label": "Labels", "value": "Creators' own statements in YouTube comments and self-report videos, read by Claude Haiku and Qwen2.5-14B"}] + code

ref = sorted(oof.values())
base = rep["pos"] / rep["n"]


NOT_ACTIONABLE = {"n_long", "n_shorts", "log_subs", "chan_desc_len", "has_vfacts", "max_height", "n_tags", "few_rss"}


def drivers(items, k=4):
    out, seen = [], set()
    for n, c, v in items:
        if n in NOT_ACTIONABLE or n.startswith(("cat_", "lang_")):
            continue
        # a niche / style / flag only counts when the channel actually has it
        if n.startswith(("kw_", "desc_", "title_emoji", "title_hashtag", "title_pipe", "title_bracket", "dur_gt60", "dur_lt4", "chan_desc_ai",
                         "synthetic", "music_track", "cc_license", "age_restricted", "shorts_share", "rss_short_share")) and v < 0.2:
            continue
        if n.startswith("zs_") and v < 0.25:
            continue
        what, fix = explain.describe(n)
        if what in seen:
            continue
        seen.add(what)
        out.append({"what": what, "fix": fix, "weight": round(c, 3)})
        if len(out) == k:
            break
    return out


rows = []
for p in sorted(own, key=lambda x: -x["p_raw"]):
    pct = bisect.bisect_left(ref, p["p_raw"]) / len(ref)
    up = drivers(p["up"])
    dn = drivers(p["down"], 3)
    rows.append({"channel": p["name"], "model_percentile": round(100 * pct), "lost_rate_similar": round(100 * p["p_cal"]),
                 "base_rate": round(100 * base), "risk_1": up[0]["what"] if up else "", "fix_1": up[0]["fix"] if up else "",
                 "risk_2": up[1]["what"] if len(up) > 1 else "", "fix_2": up[1]["fix"] if len(up) > 1 else "",
                 "risk_3": up[2]["what"] if len(up) > 2 else "", "fix_3": up[2]["fix"] if len(up) > 2 else "",
                 "protective_1": dn[0]["what"] if dn else "", "protective_2": dn[1]["what"] if len(dn) > 1 else ""})
json.dump({"rows": rows, "meta": meta}, open(os.path.join(HERE, "dash_model_channels.json"), "w", encoding="utf-8"), ensure_ascii=False)

# factors: niche words in titles and dominant thumbnail style
groups = defaultdict(list)
for r in tt:
    f = r["f"]
    for k, v in f.items():
        if k.startswith("kw_") and v >= 0.3:
            groups[("Niche", k[3:].replace("_", " "))].append(r["y"])
    zs = {k: v for k, v in (r.get("zs") or {}).items() if k.startswith("zs_")}
    if zs:
        top = max(zs, key=zs.get)
        groups[("Thumbnail style", top[3:].replace("_", " "))].append(r["y"])
    groups[("Format", "mostly Shorts" if f.get("shorts_share", 0) >= 0.6 else "mostly long-form")].append(r["y"])
    groups[("Format", "uses AI words in descriptions" if f.get("desc_ai_mention", 0) >= 0.3 else "no AI words in descriptions")].append(r["y"])
    groups[("Format", "videos over 1 hour common" if f.get("dur_gt60", 0) >= 0.3 else "videos mostly under 1 hour")].append(r["y"])
fac = []
for (g, name), ys in groups.items():
    if len(ys) >= 40:
        fac.append({"group": g, "factor": name, "channels": len(ys), "lost_pct": round(100 * statistics.mean(ys)),
                    "vs_all_pts": round(100 * (statistics.mean(ys) - base))})
fac.sort(key=lambda x: (x["group"], -x["lost_pct"]))
json.dump({"rows": fac, "meta": meta}, open(os.path.join(HERE, "dash_model_factors.json"), "w", encoding="utf-8"), ensure_ascii=False)

R = rep["report"]
card = [{"metric": "Training channels", "value": rep["n"], "note": f'{rep["pos"]} lost or were refused monetization, {rep["n"] - rep["pos"]} got it'},
        {"metric": "Cross-validated AUC", "value": R["all"]["auc"], "note": "0.5 = coin flip, 1.0 = perfect; ranks a lost channel above a monetized one this often"},
        {"metric": "AUC from channel size alone", "value": R["size_only"]["auc"], "note": "what subscriber/video counts give by themselves"},
        {"metric": "Blind test AUC (newer reports)", "value": (R.get("time_blind_test") or {}).get("auc"),
         "note": f'trained on reports before {(R.get("time_blind_test") or {}).get("test_from")}, tested on the newer ones'},
        {"metric": "Lost rate, riskiest tenth", "value": rep["deciles"][0]["rate"], "note": "share of training channels in the top score decile that lost monetization"},
        {"metric": "Lost rate, safest tenth", "value": rep["deciles"][-1]["rate"], "note": "same, bottom decile"}]
json.dump({"rows": card, "meta": meta}, open(os.path.join(HERE, "dash_model_card.json"), "w", encoding="utf-8"), ensure_ascii=False)
print(len(rows), "own channels,", len(fac), "factors")
for r in rows:
    print(f'{r["model_percentile"]:3d}th pct  {r["lost_rate_similar"]:3d}%  {r["channel"]:20s} {r["risk_1"]} | {r["risk_2"]}')

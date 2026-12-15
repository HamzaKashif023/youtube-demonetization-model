"""Score any channels with the deployed model (Modal app "demonet"): collects their public data, then predicts.
    py -3.13 score.py UCxxxxxxxxxxxxxxxxxxxxxx [@handle ...]"""
import bisect, json, os, re, sys, urllib.request
import modal
import explain

HERE = os.path.dirname(os.path.abspath(__file__))


def resolve(x):
    if re.fullmatch(r"UC[\w-]{22}", x):
        return x
    url = x if x.startswith("http") else "https://www.youtube.com/" + (x if x.startswith("@") else "@" + x)
    h = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cookie": "SOCS=CAI; CONSENT=YES+1"}), timeout=30).read().decode("utf-8", "ignore")
    return re.search(r'"externalId":"(UC[\w-]{22})"', h).group(1)


if __name__ == "__main__":
    ids = [resolve(a) for a in sys.argv[1:]]
    ref = sorted(json.load(open(os.path.join(HERE, "data", "oof.json"))).values())
    res = modal.Function.from_name("demonet", "score_channels").remote(ids)
    for p in res:
        pct = round(100 * bisect.bisect_left(ref, p["p_raw"]) / len(ref))
        print(f'\n{p["name"]} ({p["cid"]}): {pct}th percentile of risk among {len(ref)} training channels; '
              f'{round(100 * p["p_cal"])}% of similar channels in the data lost monetization')
        seen = set()
        for n, c, v in p["up"]:
            what, fix = explain.describe(n)
            if what in seen:
                continue
            seen.add(what)
            print(f"  + {what}" + (f"  -> {fix}" if fix != "-" else ""))

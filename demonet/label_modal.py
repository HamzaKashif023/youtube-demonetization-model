"""Fast bulk labeling on Modal: Qwen2.5-14B-Instruct (vLLM, H100) reads every comment / title / Reddit item with the same
instructions Haiku gets in classify.py. Agreement with the Haiku labels is measured on the overlap.
    py -3.13 -m modal run label_modal.py   -> data/labels_raw_qwen.jsonl"""
import json, os
import modal

image = (modal.Image.debian_slim(python_version="3.12").pip_install("vllm==0.8.5", "transformers<4.52"))
app = modal.App("demonet-llm", image=image)
cache = modal.Volume.from_name("hf-cache-demonet", create_if_missing=True)
MODEL = "Qwen/Qwen2.5-14B-Instruct"

SYSTEM = """You label one item for a dataset about YouTube monetization. The item was written by I of a YouTube account (the AUTHOR).
Decide what it says about the AUTHOR'S OWN channel (first person: "my channel", "I got", "we were"):
- "lost": the author's channel was demonetized / removed from the YouTube Partner Program / lost monetization (including "again", or still waiting on an appeal).
- "rejected": the author applied for monetization and was refused (never had it).
- "got": the author's channel was accepted / got monetized (and says nothing about losing it).
- "regained": the author lost or was refused monetization and later got it (back).
- "none": anything else: questions, opinions, advice, other people's channels, fear it might happen, jokes, ads, unclear.
Also give "reason": what the author says YouTube cited or what they believe caused it: one of inauthentic, repetitive, reused, ai, copyright, guidelines, invalid_traffic, related_channels, other, unknown ("unknown" if not stated; for got/none use "unknown");
"other_channel": true if the channel discussed is clearly a DIFFERENT channel from the account writing (e.g. "my second channel"), else false;
"content": a few words on what kind of videos the author says the channel makes, or "".
Answer with ONLY one JSON object: {"label": "...", "reason": "...", "other_channel": false, "content": ""}"""


@app.function(gpu="H100", timeout=3 * 3600, volumes={"/root/.cache/huggingface": cache}, memory=65536)
def label(items):
    from vllm import LLM, SamplingParams
    llm = LLM(MODEL, max_model_len=4096, gpu_memory_utilization=0.9, enable_prefix_caching=True)
    tok = llm.get_tokenizer()
    prompts = [tok.apply_chat_template([{"role": "system", "content": SYSTEM},
                                        {"role": "user", "content": f"[{x['kind']}] {x['text'][:1500]}"}], tokenize=False, add_generation_prompt=True)
               for x in items]
    outs = llm.generate(prompts, SamplingParams(temperature=0, max_tokens=80))
    cache.commit()
    res = []
    for x, o in zip(items, outs):
        t = o.outputs[0].text
        try:
            j = json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception:
            j = {"label": None}
        res.append({**x, **{k: j.get(k) for k in ("label", "reason", "other_channel", "content")}, "labeler": "qwen2.5-14b"})
    return res


@app.local_entrypoint()
def main():
    import sys
    sys.path.insert(0, ".")
    import classify
    items = classify.items()
    print(len(items), "items", flush=True)
    res = label.remote(items)
    with open("data/labels_raw_qwen.jsonl", "w", encoding="utf-8") as f:
        for r in res:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # agreement with Haiku where both labeled
    h = {}
    if os.path.exists("data/labels_raw.jsonl"):
        for l in open("data/labels_raw.jsonl", encoding="utf-8"):
            x = json.loads(l)
            h[x["key"]] = x["label"]
    both = [(h[r["key"]], r["label"]) for r in res if r["key"] in h]
    if both:
        same = sum(a == b for a, b in both) / len(both)
        pos = [(a, b) for a, b in both if a != "none" or b != "none"]
        print(f"agreement with Haiku on {len(both)} items: {same:.1%} overall; on items either calls non-none: "
              f"{sum(a == b for a, b in pos) / max(1, len(pos)):.1%} (n={len(pos)})")
        from collections import Counter
        print(Counter(both).most_common(14))

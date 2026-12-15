# `demonet/`: the demonetization model's code

The scripts run in order, from finding creators who talk about their monetization to scoring any channel. The heavy steps run on **Modal** GPUs; the rest run locally and write to a `data/` folder. For the method and results, see the [main README](../README.md).

## Run order

| # | File | Run it with | Output |
|---|---|---|---|
| 1 | `harvest.py` | `python harvest.py` | `data/search_hits.jsonl`: videos where creators discuss losing or getting monetization |
| 2 | `select_videos.py` | `python select_videos.py [N]` | `data/comment_videos.json`: whose comment sections to read |
| 3 | `demonet_modal.py` | `modal run demonet_modal.py::comments` | ~300,000 comments, collected in parallel |
| 4 | `classify.py` | `python classify.py` | `data/labels_raw.jsonl`: one LLM label per comment (Claude Haiku) |
| 4b | `label_modal.py` | `modal run label_modal.py` | Same labels from Qwen2.5-14B on an H100 (vLLM), used to cross-check Haiku |
| 5 | `build_labels.py` | `python build_labels.py` | `data/labels_channels.json`: one label per channel |
| 6 | `demonet_modal.py` | `modal run demonet_modal.py::channels` | Each labelled channel's public uploads, titles, durations and thumbnails |
| 7 | `features.py` | (imported by step 8) | Hand-made channel features; ad facts kept out because they describe the outcome |
| 8 | `demonet_modal.py` | `modal run demonet_modal.py::fit` | LightGBM + bge-m3 + CLIP model, out-of-fold scores |
| 9 | `export_model.py` | `python export_model.py` | Dashboard JSON files |

## Using the trained model

| File | What it does |
|---|---|
| `score.py` | `python score.py <channel id or @handle> ...`: collects a channel's public data and returns its risk score |
| `explain.py` | Turns the model's top risk drivers into plain-language fixes |

## What you need to run it

A Modal account, and a Modal secret named `reddit-api` for the optional Reddit harvest (`demonet_modal.py::reddit_harvest`). YouTube data comes from yt-dlp and public pages, so no YouTube API key is needed. `classify.py` imports a small helper that runs Claude on my server. That helper isn't included, so to run step 4 yourself, swap in a direct API call. The data and trained model are not included.

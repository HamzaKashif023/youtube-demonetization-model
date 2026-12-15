# Predicting YouTube demonetization from public data

Can you tell, from a channel's public footprint alone, whether YouTube is likely to refuse or remove its monetization, and what would lower that risk?

There's no public dataset of demonetized channels, so I built one. Creators often say in their own videos and comments that they lost (or got) monetization. I used those statements as labels and trained a model on public channel features. I built it in December 2026.

## Pipeline

| Step | File | What happens |
|---|---|---|
| 1 | `demonet/harvest.py` | 200+ YouTube searches in 15 languages for creators talking about losing, being refused or getting monetization |
| 2 | `demonet/select_videos.py` | Picks the videos whose comment sections are worth reading |
| 3 | `demonet/demonet_modal.py::comments` | Collects about **300,000 comments** from 540 videos, in parallel on Modal |
| 4 | `demonet/classify.py`, `demonet/label_modal.py` | Two LLMs read each comment and decide what it says about *the author's own* channel: Claude Haiku for the main labels, Qwen2.5-14B (vLLM on an H100) as an independent cross-check |
| 5 | `demonet/build_labels.py` | One label per channel from everything its owner said: **7,154 channels** labelled (lost/refused, got, regained) |
| 6 | `demonet/demonet_modal.py::channels` | Collects each labelled channel's public data: uploads, titles, descriptions, durations, thumbnails |
| 7 | `demonet/features.py` | Hand-made features (format keywords in 15+ languages, upload pacing, Shorts share, durations, AI/stock wording, affiliate-link density…). Ad-related facts are kept *out* of the features, because they describe the outcome, not its causes |
| 8 | `demonet_modal.py::fit` | LightGBM on hand features + **bge-m3** title embeddings + **CLIP** thumbnail embeddings, with out-of-fold evaluation |
| 9 | `demonet/explain.py`, `demonet/score.py`, `demonet/export_model.py` | Scores any channel; turns the top risk drivers into plain-language fixes; exports dashboard files |

## Results (5,295 channels with full data, out-of-fold)

| Model | ROC AUC | PR AUC |
|---|---|---|
| Channel size only (baseline) | 0.58 | 0.77 |
| Hand-made features | 0.66 | 0.81 |
| + thumbnail embeddings (CLIP) | 0.69 | 0.82 |
| **All features** | **0.69** | **0.83** |

The model separates risk clearly. Channels in the **highest-risk tenth** lost or were refused monetization **87%** of the time. In the **lowest-risk tenth** the figure was **39%**.

## Limits

- The labels are self-reported. People who complain about demonetization post more than people who don't, so the base rate is high (72% positive).
- The model finds *patterns that go with* demonetization, not YouTube's actual rules. It's useful for prioritising fixes, not as a verdict.

## Stack

Python · Modal (H100 / L4 GPUs, parallel containers) · vLLM · Qwen2.5-14B · Claude Haiku · LightGBM · bge-m3 · OpenCLIP · yt-dlp · Reddit API

## Notes

- **Not included:** the data, the trained model and the credentials.
- **`classify.py`:** it calls a small helper that runs Claude headless on my server. That helper isn't included because it holds server details.
- **How it was built:** I designed the study and the labelling method and checked the results. Much of the code was written with Claude Code (an AI coding agent) as my pair programmer.

**Contact:** [LinkedIn](https://www.linkedin.com/in/hamza-kashif) · [Portfolio](https://hamzakashif023.github.io)

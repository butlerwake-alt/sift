# Box paper engines (version-controlled copies)

Paper only. These engines run on the box from their own folders, not from this repo:

| Copy here | Live file on the box | Strategies |
|---|---|---|
| `regime_paper/engine.py` | `/workspace/regime_paper/engine.py` | #11–#26 |
| `paper_data/close_fill.py` | `/workspace/paper_data/close_fill.py` | official-close fill used by regime_paper |
| `dipbuy_sp500/engine.py` | `/workspace/dipbuy_sp500/engine.py` | #8 |

The copies are byte-identical snapshots, so tracking them changes nothing about how the engines run.
`tools/check_engine_drift.py` compares each live file with its copy on every publish and records
`engine_drift` in `data/pipeline_status.json` when they differ. After an intended engine change, run
`python3 tools/check_engine_drift.py --sync` and commit the updated copy.

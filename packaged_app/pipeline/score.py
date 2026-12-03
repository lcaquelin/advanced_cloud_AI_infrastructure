"""Step 4 of the night (02:00): score every customer with the churn model, from tonight's features.

    python score.py --today 2026-11-07    reads lake/features/date=2026-11-07/, writes lake/scores/date=2026-11-07/

The model is the one churn serves live (world/churn/model.json, XGBoost), loaded the same way, fed the
same columns in the same order (world/features.py). Here it scores 2,000 customers in one call: a
batch, at night, instead of one customer at a time while she waits.
"""
import argparse
import importlib.util
import time
from datetime import datetime

import numpy as np
import pyarrow as pa
import xgboost as xgb

import lake
from db import MODEL_VERSION, WORLD, WORLD_TODAY, day

# world/features.py: the columns the model was trained on, in order. Loaded by its path: this folder
# has its own features.py (the step that computes them).
_spec = importlib.util.spec_from_file_location("world_features", WORLD / "features.py")
_world = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_world)
FEATURES = _world.FEATURES


def run(today=None):
    start = time.perf_counter()
    today = today or WORLD_TODAY
    fs = lake.bucket()
    features = lake.read_day(fs, "features", str(today))
    if features.num_rows == 0:
        raise RuntimeError(f"no features for {today}: run features.py --today {today} first")
    booster = xgb.Booster()
    booster.load_model(WORLD / "churn" / "model.json")
    booster.set_param({"nthread": 1})
    matrix = np.column_stack([features.column(f).to_numpy().astype(float) for f in FEATURES])
    scores = booster.inplace_predict(matrix)
    scored_at = datetime.now().astimezone()
    table = pa.table({"customer_id": features.column("customer_id"), "name": features.column("name"),
                      "score": pa.array(np.round(scores, 3), pa.float64()),
                      "scored_at": pa.array([scored_at] * features.num_rows, pa.timestamp("us", tz="UTC")),
                      "model_version": pa.array([MODEL_VERSION] * features.num_rows)})
    lake.write_day(fs, "scores", today, table)
    print(f"score: {table.num_rows:,} customers scored with {MODEL_VERSION} in {time.perf_counter() - start:.1f} s, "
          f"mean score {float(np.mean(scores)):.2f} -> lake/scores/date={today}/")
    return table


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", type=day)
    run(ap.parse_args().today)

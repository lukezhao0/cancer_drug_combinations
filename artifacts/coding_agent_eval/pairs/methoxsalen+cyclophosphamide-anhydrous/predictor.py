#!/usr/bin/env python3
"""Predict pair response from training lines and outcome-free target features."""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.ensemble import ExtraTreesRegressor


def main(input_dir, output):
    path = Path(input_dir)
    load = lambda name: json.loads((path / name).read_text())
    spec, training = load('task.json'), load('training.json')
    records = pd.DataFrame(training['pair_training_outcomes']).sort_values('cellosaurus_ac')
    cells = pd.DataFrame(load('cells.json')).set_index('cellosaurus_ac')
    target_ids = [t['cellosaurus_ac'] for t in spec['targets']]
    train_ids = records['cellosaurus_ac'].tolist()
    expr_cols = [c for c in cells.columns if c.startswith('expr_')]
    x = cells.reindex(train_ids)[expr_cols].to_numpy(dtype=float).copy()
    xt = cells.reindex(target_ids)[expr_cols].to_numpy(dtype=float).copy()
    # Fill any missing expression values from the training set only.
    means = np.nanmean(x, axis=0)
    means = np.nan_to_num(means, nan=0.)
    x = np.where(np.isfinite(x), x, means)
    xt = np.where(np.isfinite(xt), xt, means)
    sd = np.maximum(x.std(axis=0), .5)
    x = (x-means)/sd
    xt = (xt-means)/sd
    y = records[['synergy', 'killing']].to_numpy(dtype=float).copy()
    # Mitigate strong outliers in a small panel.
    y[:, 0] = np.clip(y[:, 0], -10, 10)
    y[:, 1] = np.clip(y[:, 1], -8, 8)
    med = np.median(y, axis=0)
    lineages = records['lineage'].to_numpy()
    lp = np.array([(y[lineages == t['lineage']].sum(axis=0) + 3*med) /
                   ((lineages == t['lineage']).sum() + 3) for t in spec['targets']])
    ridge = Ridge(alpha=x.shape[1])
    ridge.fit(x, y)
    rp = ridge.predict(xt)
    # Target summaries are unavailable. Predict them from outcome-free expression,
    # then use only measured training-line summaries to calibrate pair response.
    a = pd.DataFrame(training['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(train_ids)
    b = pd.DataFrame(training['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(train_ids)
    z = np.column_stack([a['killing'].to_numpy(dtype=float), b['killing'].to_numpy(dtype=float)])
    for j in range(z.shape[1]):
        col = z[:, j]
        col[~np.isfinite(col)] = np.nanmedian(col) if np.isfinite(col).any() else 0.
    forest = ExtraTreesRegressor(n_estimators=200, min_samples_leaf=4, max_features=.6,
                                 random_state=1, n_jobs=1)
    forest.fit(x, z)
    ztarget = forest.predict(xt)
    cal = Ridge(alpha=20)
    cal.fit(z[:, :1], y)
    sp = cal.predict(ztarget[:, :1])
    sp[:, 1] += med[1] - np.mean(y[:, 1])
    pred = np.column_stack([.25*lp[:, 0] + .25*rp[:, 0] + .5*sp[:, 0], sp[:, 1]])
    result = {ac: {'synergy': float(v[0]), 'killing': float(v[1])}
              for ac, v in zip(target_ids, pred)}
    Path(output).write_text(json.dumps(result, allow_nan=False))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])

"""Sampling uncertainty for descriptive comparisons of lap pace."""
from __future__ import annotations

import numpy as np
import pandas as pd

from f1_analysis.metrics import prepare_laps


def pace_difference(
    laps: pd.DataFrame,
    driver: str,
    reference: str,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict[str, str | float | int | bool]:
    """Compare median pace with a 95% independent percentile bootstrap interval.

    Laps are not independent (fuel, tyres, traffic): the interval describes
    sampling variability of these laps, not a causal claim.
    """
    prepared = prepare_laps(laps)
    pace = prepared.loc[prepared["IsPaceLap"]]
    driver_times = pace.loc[pace["Driver"].eq(driver), "LapTimeSeconds"].to_numpy()
    reference_times = pace.loc[pace["Driver"].eq(reference), "LapTimeSeconds"].to_numpy()
    if len(driver_times) < 5 or len(reference_times) < 5:
        raise ValueError("Il faut au moins 5 tours de rythme par pilote pour comparer les médianes.")

    rng = np.random.default_rng(seed)
    driver_medians = np.median(rng.choice(driver_times, size=(n_boot, len(driver_times))), axis=1)
    reference_medians = np.median(rng.choice(reference_times, size=(n_boot, len(reference_times))), axis=1)
    ci_low, ci_high = np.percentile(driver_medians - reference_medians, [2.5, 97.5])
    median_driver = float(np.median(driver_times))
    median_reference = float(np.median(reference_times))
    return {
        "driver": driver,
        "reference": reference,
        "median_driver": median_driver,
        "median_reference": median_reference,
        "difference": median_driver - median_reference,
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "n_driver": len(driver_times),
        "n_reference": len(reference_times),
        "conclusive": bool(ci_low > 0 or ci_high < 0),
    }

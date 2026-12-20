import numpy as np
import pandas as pd
import pytest

from f1_analysis.comparison import gain_zones


@pytest.mark.parametrize("count", [1, 3, 10, 20])
def test_gain_zones_share_boundaries_and_conserve_unrounded_delta(count):
    delta = pd.DataFrame({"Distance": [10, 17, 40, 100], "DeltaSeconds": [0.1234, -0.5, 2.7, 2.23456]})
    result = gain_zones(delta, count=count)
    assert result.columns.tolist() == ["Début (m)", "Fin (m)", "Variation écart (s)"]
    assert len(result) == count
    assert result["Début (m)"].iloc[0] == 10
    assert result["Fin (m)"].iloc[-1] == 100
    np.testing.assert_array_equal(result["Fin (m)"].iloc[:-1], result["Début (m)"].iloc[1:])
    assert np.isclose(result["Variation écart (s)"].sum(), 2.11116)


def test_gain_zones_interpolate_at_shared_distance_edges():
    delta = pd.DataFrame({"Distance": [10, 20, 50], "DeltaSeconds": [1, 3, 0]})
    result = gain_zones(delta, count=2)
    assert result["Début (m)"].tolist() == [10, 30]
    assert result["Fin (m)"].tolist() == [30, 50]
    assert result["Variation écart (s)"].tolist() == [1, -2]


def test_gain_zones_linear_delta_accounts_for_every_interval():
    delta = pd.DataFrame({"Distance": np.linspace(0, 5000, 500), "DeltaSeconds": np.linspace(0, 2, 500)})
    result = gain_zones(delta)
    np.testing.assert_allclose(result["Variation écart (s)"], [0.2] * 10)
    assert np.isclose(result["Variation écart (s)"].sum(), 2)


def test_gain_zones_empty_input_returns_empty_table():
    result = gain_zones(pd.DataFrame(columns=["Distance", "DeltaSeconds"]))
    assert result.empty
    assert result.columns.tolist() == ["Début (m)", "Fin (m)", "Variation écart (s)"]


@pytest.mark.parametrize("count", [0, -1])
def test_gain_zones_rejects_nonpositive_zone_counts(count):
    delta = pd.DataFrame({"Distance": [0, 100], "DeltaSeconds": [0, 1]})
    with pytest.raises(ValueError):
        gain_zones(delta, count=count)

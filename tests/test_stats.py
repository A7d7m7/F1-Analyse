import numpy as np
import pandas as pd
import pytest


def pace_laps(driver_times, reference_times):
    return pd.DataFrame({
        "Driver": ["AAA"] * len(driver_times) + ["BBB"] * len(reference_times),
        "LapNumber": list(range(1, len(driver_times) + 1)) + list(range(1, len(reference_times) + 1)),
        "LapTimeSeconds": list(driver_times) + list(reference_times),
        "IsAccurate": True,
        "TrackStatus": "1",
    })


def test_identical_drivers_have_zero_difference_and_inconclusive_interval():
    from f1_analysis.stats import pace_difference

    result = pace_difference(pace_laps([80] * 6, [80] * 6), "AAA", "BBB")
    assert result == {
        "driver": "AAA", "reference": "BBB", "median_driver": 80.0, "median_reference": 80.0,
        "difference": 0.0, "ci_low": 0.0, "ci_high": 0.0,
        "n_driver": 6, "n_reference": 6, "conclusive": False,
    }


@pytest.mark.parametrize("driver, reference, expected", [("AAA", "BBB", -1), ("BBB", "AAA", 1)])
def test_separated_drivers_are_conclusive_with_correct_difference_sign(driver, reference, expected):
    from f1_analysis.stats import pace_difference

    noise = np.linspace(-0.02, 0.02, 21)
    result = pace_difference(pace_laps(80 + noise, 81 + noise), driver, reference)
    assert result["difference"] == pytest.approx(expected)
    assert expected - 0.04 < result["ci_low"] < expected < result["ci_high"] < expected + 0.04
    assert result["conclusive"] is True


@pytest.mark.parametrize("driver_count, reference_count", [(4, 5), (5, 4), (0, 5), (5, 0)])
def test_fewer_than_five_pace_laps_raises_french_error(driver_count, reference_count):
    from f1_analysis.stats import pace_difference

    with pytest.raises(ValueError, match=r"(?i)(au moins|minimum).*5.*tours"):
        pace_difference(pace_laps([80] * driver_count, [81] * reference_count), "AAA", "BBB")


def test_bootstrap_seed_is_deterministic_without_using_global_rng():
    from f1_analysis.stats import pace_difference

    laps = pace_laps([79, 80, 81, 82, 83, 84], [80, 82, 84, 86, 88, 90, 92])
    state_before = np.random.get_state()
    first = pace_difference(laps, "AAA", "BBB", n_boot=123, seed=42)
    second = pace_difference(laps, "AAA", "BBB", n_boot=123, seed=42)
    state_after = np.random.get_state()
    assert state_before[0] == state_after[0]
    np.testing.assert_array_equal(state_before[1], state_after[1])
    assert state_before[2:] == state_after[2:]
    assert first == second
    assert first["n_driver"] == 6
    assert first["n_reference"] == 7
    assert first["median_driver"] == 81.5
    assert first["median_reference"] == 86.0
    assert first["difference"] == -4.5


def test_bootstrap_uses_independent_resampling_for_identical_nonconstant_samples():
    from f1_analysis.stats import pace_difference

    result = pace_difference(pace_laps([78, 79, 80, 81, 82], [78, 79, 80, 81, 82]), "AAA", "BBB")
    assert result["difference"] == 0
    assert result["ci_low"] < 0 < result["ci_high"]
    assert result["conclusive"] is False


def test_stats_use_pace_flags_and_reject_invalid_times():
    from f1_analysis.stats import pace_difference

    laps = pace_laps([80] * 5 + [10, -1, np.inf], [81] * 5)
    laps["PaceMode"] = "unverified"
    laps["IsAccurate"] = False
    laps["IsPitLap"] = False
    laps.loc[5, "IsPitLap"] = True
    result = pace_difference(laps, "AAA", "BBB")
    assert result["n_driver"] == 5
    assert result["n_reference"] == 5
    assert result["difference"] == -1
    assert result["ci_low"] == result["ci_high"] == -1


def test_filtered_laps_do_not_satisfy_minimum_sample_size():
    from f1_analysis.stats import pace_difference

    laps = pace_laps([80] * 5, [81] * 5)
    laps.loc[0, "Deleted"] = True
    with pytest.raises(ValueError, match=r"(?i)(au moins|minimum).*5.*tours"):
        pace_difference(laps, "AAA", "BBB")

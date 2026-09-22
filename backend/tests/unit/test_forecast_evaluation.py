from app.services.forecasting.evaluation import (
    directional_accuracy,
    interval_coverage,
    mae,
    rmse,
    walk_forward_slices,
)


def test_forecast_metrics() -> None:
    actual = [10.0, 12.0, 11.0]
    predicted = [11.0, 11.0, 12.0]
    assert mae(actual, predicted) == 1.0
    assert rmse(actual, predicted) == 1.0
    assert directional_accuracy(actual, predicted, [9.0, 10.0, 12.0]) == 2 / 3
    assert interval_coverage(actual, [9.0, 10.0, 10.0], [11.0, 13.0, 12.0]) == 1.0


def test_walk_forward_slices_do_not_use_future_context() -> None:
    windows = walk_forward_slices(list(range(20)), context_size=5, horizon=3)
    assert windows[0] == (list(range(0, 5)), list(range(5, 8)))
    assert windows[1] == (list(range(3, 8)), list(range(8, 11)))

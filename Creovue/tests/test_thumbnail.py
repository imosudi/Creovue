"""Tests for ML predictor and plot generation."""

from Creovue.ml.predictor import generate_plot, sudden_spike


def test_sudden_spike_detection():
    assert sudden_spike([100, 110, 105, 500]) is True
    assert sudden_spike([100, 110, 105, 115]) is False
    assert sudden_spike([100, 500]) is False


def test_generate_plot_returns_base64_png():
    uri = generate_plot([1, 2, 3], [10, 20, 30])
    assert uri.startswith("data:image/png;base64,")

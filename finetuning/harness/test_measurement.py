"""Tests for Stage B cost measurement (no GPU, no torch needed)."""

from __future__ import annotations

import pytest

from finetuning.harness import measurement


class FakeClock:
    """Clock that advances by preset steps on each read."""

    def __init__(self, steps: list[float]) -> None:
        self.now = 0.0
        self.steps = iter(steps)

    def __call__(self) -> float:
        self.now += next(self.steps)
        return self.now


def test_timed_batches_keeps_order_and_times_each_query() -> None:
    syncs: list[int] = []
    # begin/end reads per batch: each batch takes 0.1 s, 0.2 s, 0.3 s
    clock = FakeClock([0.0, 0.1, 1.0, 0.2, 1.0, 0.3])
    outputs, latencies = measurement.timed_batches(
        ["a", "b", "c"], 1, lambda batch: [p.upper() for p in batch], clock=clock, sync=lambda: syncs.append(1)
    )
    assert outputs == ["A", "B", "C"]
    assert latencies == pytest.approx([100.0, 200.0, 300.0])
    assert len(syncs) == 6


def test_timed_batches_uses_generate_sql_slices_and_splits_batch_time() -> None:
    seen: list[list[str]] = []

    def generate(batch: list[str]) -> list[str]:
        seen.append(batch)
        return batch

    clock = FakeClock([0.0, 0.4, 1.0, 0.1])
    outputs, latencies = measurement.timed_batches(["a", "b", "c"], 2, generate, clock=clock, sync=lambda: None)
    assert seen == [["a", "b"], ["c"]]
    assert outputs == ["a", "b", "c"]
    assert latencies == pytest.approx([200.0, 200.0, 100.0])


def test_timed_batches_rejects_wrong_output_count() -> None:
    with pytest.raises(ValueError, match="2 outputs for 1 prompts"):
        measurement.timed_batches(["a"], 1, lambda batch: ["x", "y"], clock=FakeClock([0, 1]), sync=lambda: None)


def test_latency_stats_excludes_warmup_and_uses_nearest_rank_p95() -> None:
    latencies = [1000.0] * 5 + [float(v) for v in range(1, 21)]  # 5 slow warm-up queries, then 1..20
    stats = measurement.latency_stats(latencies, warmup=5)
    assert stats == {"n": 20, "warmup_excluded": 5, "median": 10.5, "p95": 19.0}


def test_latency_stats_with_too_few_queries() -> None:
    assert measurement.latency_stats([1.0, 2.0], warmup=5) == {
        "n": 0, "warmup_excluded": 2, "median": None, "p95": None
    }


def test_cpu_environment_reports_no_gpu() -> None:
    measurement.reset_peak_gpu_memory()
    measurement.synchronize()
    if measurement._cuda() is None:
        assert measurement.gpu_info() is None
        assert measurement.peak_gpu_memory_mb() is None


def test_library_versions_lists_python_and_libraries() -> None:
    versions = measurement.library_versions()
    assert versions["python"]
    assert set(measurement.LIBRARIES) <= set(versions)

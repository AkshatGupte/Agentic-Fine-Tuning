"""Cost measurement for Stage B runs: hardware, library versions, latency, GPU memory.

Used by run_ehrsql_baseline.py (evaluation) and train_ehrsql_qlora.py (training);
see docs/STAGE_B3_SPEC.md section 4. Nothing here changes what a model generates.
Every function works without torch (CPU tests): GPU fields are then ``None``.
"""

from __future__ import annotations

from importlib import metadata
import math
import platform
from statistics import median
import time
from typing import Any, Callable, Sequence

WARMUP_QUERIES = 5
LIBRARIES = ("torch", "transformers", "peft", "bitsandbytes", "accelerate")


def _cuda() -> Any | None:
    """Return the torch module when CUDA is available, else ``None``."""
    try:
        import torch
    except ModuleNotFoundError:
        return None
    return torch if torch.cuda.is_available() else None


def gpu_info() -> dict[str, Any] | None:
    """Return the GPU name and count, or ``None`` without CUDA."""
    torch = _cuda()
    if torch is None:
        return None
    return {"name": torch.cuda.get_device_name(0), "count": torch.cuda.device_count()}


def library_versions() -> dict[str, str | None]:
    """Return Python and ML library versions (``None`` for a library that is not installed)."""
    versions: dict[str, str | None] = {"python": platform.python_version()}
    for name in LIBRARIES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def reset_peak_gpu_memory() -> None:
    """Reset CUDA peak-memory counters (no-op without CUDA)."""
    torch = _cuda()
    if torch is not None:
        torch.cuda.reset_peak_memory_stats()


def peak_gpu_memory_mb() -> dict[str, float] | None:
    """Return peak allocated and reserved CUDA memory in MiB since the last reset."""
    torch = _cuda()
    if torch is None:
        return None
    return {
        "allocated": round(torch.cuda.max_memory_allocated() / 2**20, 1),
        "reserved": round(torch.cuda.max_memory_reserved() / 2**20, 1),
    }


def synchronize() -> None:
    """Wait for queued CUDA work so a clock read covers it (no-op without CUDA)."""
    torch = _cuda()
    if torch is not None:
        torch.cuda.synchronize()


def timed_batches(
    prompts: Sequence[str],
    batch_size: int,
    generate: Callable[[list[str]], list[str]],
    clock: Callable[[], float] = time.perf_counter,
    sync: Callable[[], None] = synchronize,
) -> tuple[list[str], list[float]]:
    """Call ``generate`` once per batch, in order; return outputs and per-query milliseconds.

    Batches are the same slices ``generate_sql`` makes internally, so outputs are
    unchanged. A batch's time is split evenly over its queries (batch size 1 in
    Stage B, so this is the query's own time).
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")
    outputs: list[str] = []
    latencies: list[float] = []
    for start in range(0, len(prompts), batch_size):
        batch = list(prompts[start : start + batch_size])
        sync()
        began = clock()
        result = generate(batch)
        sync()
        elapsed_ms = (clock() - began) * 1000.0
        if len(result) != len(batch):
            raise ValueError(f"Generator returned {len(result)} outputs for {len(batch)} prompts.")
        outputs.extend(result)
        latencies.extend([elapsed_ms / len(batch)] * len(batch))
    return outputs, latencies


def latency_stats(latencies_ms: Sequence[float], warmup: int = WARMUP_QUERIES) -> dict[str, Any]:
    """Median and nearest-rank p95 latency after leaving out the first ``warmup`` queries."""
    kept = sorted(latencies_ms[warmup:])
    if not kept:
        return {"n": 0, "warmup_excluded": min(warmup, len(latencies_ms)), "median": None, "p95": None}
    rank = math.ceil(0.95 * len(kept))
    return {
        "n": len(kept),
        "warmup_excluded": warmup,
        "median": round(median(kept), 1),
        "p95": round(kept[rank - 1], 1),
    }

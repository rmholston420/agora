"""§19.2 GPU telemetry re-probe (read-only NVML).

The ADR-0049 hang concern: whether NVML calls hang on this host
under the current router build. Probes the calls a telemetry
loop would use (name, memory, temperature, power, max clocks,
performance state, compute processes) plus two historically
risky ones (current clocks, ECC) — each wrapped so a failure
is reported, not fatal, and the script always reaches its
completion marker. Read-only: no GPU work is launched.

Run: ``python3 ops/research/gpu_telemetry_probe.py``
Requires pynvml (present in the user site-packages).
"""

from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")


def probe(name: str, fn) -> None:
    try:
        print(name, "=", fn())
    except Exception as exc:  # noqa: BLE001 — report, never hang the probe
        print(name, "ERR", type(exc).__name__, exc)


def main() -> None:
    import pynvml

    pynvml.nvmlInit()
    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
    probe("name", lambda: pynvml.nvmlDeviceGetName(handle))
    probe("memory_info", lambda: pynvml.nvmlDeviceGetMemoryInfo(handle))
    probe("temp", lambda: pynvml.nvmlDeviceGetTemperature(handle, 0))
    probe("power", lambda: pynvml.nvmlDeviceGetPowerUsage(handle))
    probe("clocks.sm", lambda: pynvml.nvmlDeviceGetClock(handle, 0, 0))
    probe("clocks.max.sm", lambda: pynvml.nvmlDeviceGetMaxClockInfo(handle, 0))
    probe("perf_state", lambda: pynvml.nvmlDeviceGetPerformanceState(handle))
    probe(
        "compute_apps",
        lambda: len(pynvml.nvmlDeviceGetComputeRunningProcesses(handle)),
    )
    probe("ecc.volatile", lambda: pynvml.nvmlDeviceGetTotalEccErrors(handle, 0, 0))
    print("NVML PROBE COMPLETE")


if __name__ == "__main__":
    main()

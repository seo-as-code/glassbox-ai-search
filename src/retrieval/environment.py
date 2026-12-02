"""Environment policy ENV-1 and the environment snapshot of a run (Controlled Retrieval Specification 10.1, 16).

ENV-1 is an **experimental condition of reproducibility and comparability, not a performance optimisation**:

* CPU only, no GPU; local inference; no external API and no hosted model;
* offline after the one-time download of the model at the pinned revision;
* every weight and tokenizer file verified by SHA-256 against the pre-registered value;
* float32 model inference, batch size 1;
* a fixed number of threads, **at most 8**, identical in the two runs of the determinism check, and recorded;
* target of 8 GB of RAM.

If the implementation shows that a model cannot run reasonably under this budget, **the budget is not changed
silently**: that opens a new methodological decision (and a new pre-registration). Nothing in this module relaxes it.
"""
from __future__ import annotations

import datetime as _dt
import importlib.metadata
import os
import platform
import sys
import unicodedata

MAX_THREADS = 8
RAM_TARGET_BYTES = 8 * 1024**3
DTYPE = "float32"
BATCH_SIZE = 1

#: Environment variables that keep the dense stack offline once the artefacts are on disk.
OFFLINE_ENV = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1"}


class Env1Violation(ValueError):
    """A configuration that ENV-1 does not allow."""


def check_threads(threads: int) -> int:
    """The thread count must be a fixed integer in ``1..8`` (never silently raised)."""
    if not isinstance(threads, int) or isinstance(threads, bool) or not 1 <= threads <= MAX_THREADS:
        raise Env1Violation(f"ENV-1 allows a fixed number of threads between 1 and {MAX_THREADS}, got {threads!r}")
    return threads


def apply_offline_environment() -> None:
    """Set the offline variables for this process (call before importing the dense stack)."""
    os.environ.update(OFFLINE_ENV)


def _cpu_model() -> str:
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "not_available"


def _total_ram_bytes() -> int | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class _MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MemoryStatus()
            status.dwLength = ctypes.sizeof(_MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
            return int(status.ullTotalPhys)
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
    except (OSError, AttributeError):
        pass
    return None  # not available: recorded as such, never inferred


def peak_rss_bytes() -> int | None:
    """Peak resident memory of **this process**, in bytes, as the operating system reports it; ``None`` when it cannot be read
    (never estimated). It is the measurement behind ``M5Evidence``: an unmeasured peak is not a pass."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class _Counters(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = _Counters()
            counters.cb = ctypes.sizeof(_Counters)
            kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
            psapi = ctypes.windll.psapi  # type: ignore[attr-defined]
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Counters), wintypes.DWORD]
            if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                return None
            return int(counters.PeakWorkingSetSize)
        with open("/proc/self/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
    except (OSError, AttributeError, ValueError):
        pass
    return None


#: Distributions whose versions are recorded explicitly (owner decision C-9), ``not_installed`` when absent.
RELEVANT_PACKAGES = ("pydantic", "torch", "transformers", "tokenizers", "sentencepiece", "numpy", "safetensors")


def relevant_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for name in RELEVANT_PACKAGES:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "not_installed"
    return versions


def utc_now() -> str:
    """UTC timestamp, to the second, ISO 8601 (the Run Record stores a start and an end)."""
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def snapshot(threads: int) -> dict:
    """The environment fields of the Run Record (specification 16), taken at the **start** of a run (the end timestamp,
    ``timestamp_utc_end``, is added when the run finishes). Values that cannot be read are recorded as ``not_available``;
    nothing is inferred. ``network`` distinguishes ``declared`` from ``verified`` (C-12): ENV-1 requires an offline run and the
    run is *declared* offline; the code performs no network access but never claims to have proved its absence."""
    check_threads(threads)
    packages = sorted(
        (d.metadata["Name"], d.version) for d in importlib.metadata.distributions() if d.metadata["Name"]
    )
    ram = _total_ram_bytes()
    return {
        "python": sys.version,
        "python_implementation": platform.python_implementation(),
        "os": platform.platform(),
        "architecture": platform.machine() or "not_available",
        "relevant_versions": relevant_versions(),
        "unicodedata_version": unicodedata.unidata_version,
        "packages": [{"name": name, "version": version} for name, version in packages],
        "threads": threads,
        "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(),
        "ram_total_bytes": ram if ram is not None else "not_available",
        "gpu": "none",
        # C-12: a CONFIGURATION declaration, not a measurement. ``verified`` is False because nothing in this code proves the
        # absence of network access; it would be True only if an independent check were added and its evidence recorded.
        "network": {"declared": "disabled", "verified": False},
        "dtype": DTYPE,
        "batch_size": BATCH_SIZE,
        "timestamp_utc_start": utc_now(),
    }

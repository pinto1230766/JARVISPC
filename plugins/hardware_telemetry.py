"""Plugin Jarvis : télémétrie matérielle temps réel (GPU/VRAM AMD, NVIDIA, Windows DXGI + Ollama + RAM)."""

import ctypes
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

try:
    import winreg
except ImportError:  # pragma: no cover - plateformes non Windows
    winreg = None  # type: ignore[assignment]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DISPLAY_CLASS_PATHS = (
    r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}",
    r"SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}",
)
_ONE_GB = 1024**3
_CACHE_TTL_SECONDS = 3.0
_CACHE_LOCK = threading.Lock()
_GPU_CACHE: dict[str, Any] = {"ts": 0.0, "value": None, "valid": False}
_TELEMETRY_CACHE: dict[str, Any] = {"ts": 0.0, "value": None, "valid": False}

ROUTING_KEYWORDS = [
    "gpu",
    "vram",
    "ram",
    "mémoire vive",
    "memoire vive",
    "température",
    "temperature",
    "carte graphique",
    "télémétrie",
    "telemetrie",
    "hardware",
    "matériel",
    "materiel",
]


def clear_telemetry_cache() -> None:
    """Vide le cache TTL de télémétrie matérielle."""
    with _CACHE_LOCK:
        _GPU_CACHE["valid"] = False
        _GPU_CACHE["value"] = None
        _TELEMETRY_CACHE["valid"] = False
        _TELEMETRY_CACHE["value"] = None


def _get_ollama_ps_url() -> str:
    """Lit l'URL Ollama depuis config.json et retourne l'endpoint /api/ps."""
    base_url = "http://127.0.0.1:11434"
    cfg_path = PROJECT_ROOT / "config.json"
    try:
        if cfg_path.is_file():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
            if isinstance(cfg, dict):
                for prov in cfg.get("local_providers") or []:
                    if isinstance(prov, dict) and str(prov.get("name", "")).strip().lower() == "ollama":
                        cand = str(prov.get("base_url") or "").strip()
                        if cand:
                            base_url = cand
                            break
                else:
                    normal_cfg = (cfg.get("brains") or {}).get("normal") or {}
                    cand = str(normal_cfg.get("base_url") or "").strip()
                    if cand and ("ollama" in str(normal_cfg.get("source", "")).lower() or ":11434" in cand):
                        base_url = cand
                    else:
                        vis_cand = str((cfg.get("vision") or {}).get("base_url") or "").strip()
                        if vis_cand and ":11434" in vis_cand:
                            base_url = vis_cand
    except Exception:
        pass
    base_url = base_url.rstrip("/")
    if base_url.endswith("/v1"):
        base_url = base_url[:-3].rstrip("/")
    if not base_url:
        base_url = "http://127.0.0.1:11434"
    return f"{base_url}/api/ps"


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def get_ram_stats() -> dict[str, Any]:
    if sys.platform != "win32":
        return {"used_gb": 0, "total_gb": 0, "percent": 0}
    stat = _MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
        total_gb = round(stat.ullTotalPhys / (1024**3), 1)
        used_gb = round((stat.ullTotalPhys - stat.ullAvailPhys) / (1024**3), 1)
        return {"used_gb": used_gb, "total_gb": total_gb, "percent": int(stat.dwMemoryLoad)}
    return {"used_gb": 0, "total_gb": 0, "percent": 0}


def _get_ollama_vram_gb() -> float:
    """Interroge Ollama /api/ps pour connaître la VRAM actuellement allouée aux modèles."""
    try:
        with urllib.request.urlopen(_get_ollama_ps_url(), timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        total_bytes = sum(int(m.get("size_vram") or 0) for m in data.get("models", []) if isinstance(m, dict))
        return round(total_bytes / _ONE_GB, 2)
    except Exception:
        return 0.0


def _get_nvidia_gpu_stats(ollama_vram_gb: float) -> dict[str, Any] | None:
    """Détection rapide NVIDIA via nvidia-smi si disponible."""
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return None
    try:
        proc = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2.5,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        line = proc.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 5:
            return {
                "name": parts[0],
                "vendor": "NVIDIA",
                "util_percent": int(float(parts[1])),
                "vram_used_gb": round(float(parts[2]) / 1024.0, 2),
                "vram_total_gb": round(float(parts[3]) / 1024.0, 2),
                "temp_c": int(float(parts[4])),
                "ollama_vram_gb": ollama_vram_gb,
            }
    except Exception:
        return None
    return None


def _decode_reg_string(value: Any) -> str:
    if isinstance(value, str):
        return value.strip().rstrip("\x00")
    if isinstance(value, (bytes, bytearray)):
        try:
            return value.decode("utf-16-le", errors="ignore").split("\x00", 1)[0].strip()
        except Exception:
            return value.decode("utf-8", errors="ignore").split("\x00", 1)[0].strip()
    return ""


def _parse_reg_bytes_size(value: Any) -> int:
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, (bytes, bytearray)) and len(value) >= 4:
        return int.from_bytes(value[:8], "little", signed=False)
    return 0


def _infer_vendor(name: str, provider: str) -> str:
    combined = f"{name} {provider}".lower()
    if any(tok in combined for tok in ("amd", "radeon", "advanced micro devices", "ati ")):
        return "AMD"
    if any(tok in combined for tok in ("nvidia", "geforce", "quadro", "tesla")):
        return "NVIDIA"
    return "Windows"


def _get_windows_gpu_from_registry() -> dict[str, Any] | None:
    """Lit le GPU discret et sa VRAM 64-bit exacte depuis le registre Windows via winreg."""
    if winreg is None:
        return None

    candidates: list[tuple[int, str, str]] = []
    for reg_path in _DISPLAY_CLASS_PATHS:
        try:
            class_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path)
        except OSError:
            continue
        try:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(class_key, idx)
                    idx += 1
                except OSError:
                    break
                if not (sub_name.startswith("00") and sub_name.isdigit()):
                    continue
                try:
                    sub_key = winreg.OpenKey(class_key, sub_name)
                except OSError:
                    continue
                try:
                    name = ""
                    for field in ("DriverDesc", "HardwareInformation.AdapterString"):
                        try:
                            raw_name, _ = winreg.QueryValueEx(sub_key, field)
                            name = _decode_reg_string(raw_name)
                            if name:
                                break
                        except OSError:
                            pass
                    if not name:
                        continue

                    provider = ""
                    try:
                        raw_prov, _ = winreg.QueryValueEx(sub_key, "ProviderName")
                        provider = _decode_reg_string(raw_prov)
                    except OSError:
                        pass

                    mem_bytes = 0
                    for mem_field in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                        try:
                            raw_mem, _ = winreg.QueryValueEx(sub_key, mem_field)
                            mem_bytes = _parse_reg_bytes_size(raw_mem)
                            if mem_bytes > 0:
                                break
                        except OSError:
                            pass

                    if mem_bytes > 0:
                        candidates.append((mem_bytes, name, provider))
                finally:
                    winreg.CloseKey(sub_key)
        finally:
            winreg.CloseKey(class_key)
        if candidates:
            break

    if not candidates:
        return None

    # Privilégier le GPU discret (> 1 Go de VRAM, ex. RX 7900 XTX 24 Go face à l'iGPU 512 Mo)
    discrete = [c for c in candidates if c[0] > _ONE_GB]
    chosen = max(discrete, key=lambda c: c[0]) if discrete else max(candidates, key=lambda c: c[0])
    mem_bytes, name, provider = chosen
    return {
        "name": name,
        "vendor": _infer_vendor(name, provider),
        "vram_total_gb": round(mem_bytes / _ONE_GB, 2),
    }


def _parse_gpu_counter_lines(stdout: str) -> tuple[float | None, int | None]:
    """Parse les lignes MEM|... et ENG|... (indépendant de la source Get-Counter ou WMI/CIM)."""
    mem_by_luid: dict[str, float] = {}
    mem_all: list[float] = []
    eng_by_luid_type: dict[tuple[str, str], float] = {}
    has_engine_samples = False

    luid_re = re.compile(r"(luid_0x[0-9a-f]+_0x[0-9a-f]+)", re.IGNORECASE)
    engtype_re = re.compile(r"engtype_([^)\s]+)", re.IGNORECASE)

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line == "ENG_OK":
            has_engine_samples = True
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        kind, path, val_str = parts
        try:
            val = float(val_str.replace(",", "."))
        except ValueError:
            continue
        luid_match = luid_re.search(path)
        luid = luid_match.group(1).lower() if luid_match else "default"

        if kind == "MEM":
            mem_all.append(val)
            mem_by_luid[luid] = max(mem_by_luid.get(luid, 0.0), val)
        elif kind == "ENG":
            has_engine_samples = True
            et_match = engtype_re.search(path)
            engtype = et_match.group(1).lower() if et_match else "other"
            key = (luid, engtype)
            eng_by_luid_type[key] = eng_by_luid_type.get(key, 0.0) + val

    vram_used_gb: float | None = None
    best_luid: str | None = None
    if mem_by_luid:
        best_luid, best_bytes = max(mem_by_luid.items(), key=lambda item: item[1])
        vram_used_gb = round(best_bytes / _ONE_GB, 2)
    elif mem_all:
        vram_used_gb = round(max(mem_all) / _ONE_GB, 2)

    util_percent: int | None = None
    if has_engine_samples:
        if best_luid is not None:
            luid_totals = [v for (lu, _), v in eng_by_luid_type.items() if lu == best_luid]
            peak = max(luid_totals) if luid_totals else max(eng_by_luid_type.values(), default=0.0)
        else:
            peak = max(eng_by_luid_type.values(), default=0.0)
        util_percent = min(100, max(0, int(round(peak))))

    return vram_used_gb, util_percent


def _get_windows_gpu_counters() -> tuple[float | None, int | None]:
    """Lit VRAM dédiée (Go) et charge GPU (%) via Get-Counter avec fallback WMI/CIM indépendant de la langue."""
    if sys.platform != "win32":
        return None, None
    ps_script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "$inv=[System.Globalization.CultureInfo]::InvariantCulture; "
        "$c=Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage','\\GPU Engine(*)\\Utilization Percentage' -MaxSamples 1; "
        "$hasMem=$false; $hasEng=$false; "
        "if($c){ "
        "foreach($s in $c.CounterSamples){ "
        "$p=$s.Path; $v=[double]$s.CookedValue; "
        "if($p -like '*gpu adapter memory*'){ $hasMem=$true; Write-Output ('MEM|' + $p + '|' + $v.ToString($inv)) } "
        "elseif($p -like '*gpu engine*'){ $hasEng=$true; if($v -gt 0){ Write-Output ('ENG|' + $p + '|' + $v.ToString($inv)) } } "
        "} "
        "} "
        "if(-not $hasMem){ "
        "$cimMem=Get-CimInstance -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory; "
        "if(-not $cimMem){ $cimMem=Get-WmiObject -Class Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory } "
        "foreach($m in $cimMem){ $v=[double]$m.DedicatedUsage; Write-Output ('MEM|' + $m.Name + '|' + $v.ToString($inv)) } "
        "} "
        "if(-not $hasEng){ "
        "$cimEng=Get-CimInstance -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine; "
        "if(-not $cimEng){ $cimEng=Get-WmiObject -Class Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine } "
        "foreach($e in $cimEng){ $hasEng=$true; $v=[double]$e.UtilizationPercentage; if($v -gt 0){ Write-Output ('ENG|' + $e.Name + '|' + $v.ToString($inv)) } } "
        "} "
        "if($hasEng){ Write-Output 'ENG_OK' }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=4.0,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception:
        return None, None

    if proc.returncode != 0 or not proc.stdout.strip():
        return None, None

    return _parse_gpu_counter_lines(proc.stdout)


def get_gpu_stats(use_cache: bool = True) -> dict[str, Any] | None:
    now = time.monotonic()
    if use_cache:
        with _CACHE_LOCK:
            if _GPU_CACHE["valid"] and (now - float(_GPU_CACHE["ts"])) < _CACHE_TTL_SECONDS:
                cached = _GPU_CACHE["value"]
                return dict(cached) if isinstance(cached, dict) else None

    ollama_vram_gb = _get_ollama_vram_gb()
    result: dict[str, Any] | None = None

    # 1. Vérification rapide NVIDIA si présent
    nvidia = _get_nvidia_gpu_stats(ollama_vram_gb)
    if nvidia is not None:
        result = nvidia
    else:
        # 2. Détection native Windows AMD / DXGI (registre winreg + compteurs performance / CIM)
        reg_gpu = _get_windows_gpu_from_registry()
        if reg_gpu is not None:
            vram_used_gb, util_percent = _get_windows_gpu_counters()
            result = {
                "name": reg_gpu["name"],
                "vendor": reg_gpu["vendor"],
                "util_percent": util_percent,
                "vram_used_gb": vram_used_gb,
                "vram_total_gb": reg_gpu["vram_total_gb"],
                "temp_c": None,
                "ollama_vram_gb": ollama_vram_gb,
            }

    with _CACHE_LOCK:
        _GPU_CACHE["ts"] = time.monotonic()
        _GPU_CACHE["value"] = dict(result) if isinstance(result, dict) else None
        _GPU_CACHE["valid"] = True
    return result


def collect_telemetry(use_cache: bool = True) -> dict[str, Any]:
    now = time.monotonic()
    if use_cache:
        with _CACHE_LOCK:
            if _TELEMETRY_CACHE["valid"] and (now - float(_TELEMETRY_CACHE["ts"])) < _CACHE_TTL_SECONDS:
                cached = _TELEMETRY_CACHE["value"]
                if isinstance(cached, dict):
                    return {
                        "ok": cached.get("ok", True),
                        "ram": dict(cached["ram"]) if isinstance(cached.get("ram"), dict) else cached.get("ram"),
                        "gpu": dict(cached["gpu"]) if isinstance(cached.get("gpu"), dict) else cached.get("gpu"),
                    }

    payload = {"ok": True, "ram": get_ram_stats(), "gpu": get_gpu_stats(use_cache=use_cache)}
    with _CACHE_LOCK:
        _TELEMETRY_CACHE["ts"] = time.monotonic()
        _TELEMETRY_CACHE["value"] = {
            "ok": True,
            "ram": dict(payload["ram"]) if isinstance(payload["ram"], dict) else payload["ram"],
            "gpu": dict(payload["gpu"]) if isinstance(payload["gpu"], dict) else payload["gpu"],
        }
        _TELEMETRY_CACHE["valid"] = True
    return payload


def _hardware_telemetry(_args: dict[str, Any]) -> dict[str, Any]:
    return collect_telemetry()


TOOLS = [
    {
        "name": "hardware_telemetry",
        "description": "Retourne en temps réel l'utilisation RAM, GPU/VRAM (AMD, NVIDIA ou Windows DXGI) et VRAM Ollama du PC.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _hardware_telemetry,
    }
]

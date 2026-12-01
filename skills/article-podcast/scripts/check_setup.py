#!/usr/bin/env python3
"""Check that this machine can render podcasts, and say exactly what is missing and how to fix it.

Usage:
  python3 check_setup.py             # report only, changes nothing
  python3 check_setup.py --download  # additionally download missing models (about 4.3 GB each)

Exit code 0 = ready, 1 = something is missing. Each missing item is tagged with who can fix it:
  [pip]      the agent can install it itself
  [download] the agent can fetch it with --download (large, tell the user the size first)
  [sudo]     needs administrator rights: give the user the command, do not try it without their password
  [user]     needs a decision or action of the user (driver, hardware, disk space)
"""
import importlib, os, platform, shutil, subprocess, sys

MODELS = {"Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign": 4.3, "Qwen/Qwen3-TTS-12Hz-1.7B-Base": 4.3}  # GB
PY_MODULES = {  # import name -> pip name
    "qwen_tts": "qwen-tts", "torch": "torch", "torchaudio": "torchaudio", "transformers": "transformers",
    "accelerate": "accelerate", "soundfile": "soundfile", "numpy": "numpy", "librosa": "librosa",
    "einops": "einops", "sox": "sox",
}
MIN_VRAM_GB = 6  # assumption: bf16 weights ~4.3 GB plus activations, not measured as a hard minimum

ok_lines, missing = [], []


def ok(msg):
    ok_lines.append(msg)


def miss(tag, msg, fix=""):
    missing.append((tag, msg, fix))


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return ""


# --- Python
if sys.version_info < (3, 10):
    miss("user", f"Python {platform.python_version()} is too old (need 3.10 or newer)")
else:
    ok(f"Python {platform.python_version()}")

# --- Python packages
absent = []
for mod, pip_name in PY_MODULES.items():
    try:
        m = importlib.import_module(mod)
        ok(f"{pip_name} {getattr(m, '__version__', '')}".strip())
    except Exception as e:
        absent.append(pip_name)
        if "libsox" in str(e).lower():
            miss("sudo", f"python package 'sox' needs the sox program: {e}", "sudo apt install sox")
if absent:
    core = [p for p in absent if p in ("torch", "torchaudio")]
    rest = [p for p in absent if p not in core]
    if rest:
        miss("pip", f"missing Python packages: {', '.join(rest)}", f"pip install {' '.join(rest)}")
    if core:
        cuda = ""
        for line in run(["nvidia-smi"]).splitlines():
            if "CUDA Version" in line:
                cuda = line.split("CUDA Version:")[1].split()[0]
        hint = (f"pip install torch torchaudio  (nvidia-smi reports CUDA {cuda}: use the matching index URL from "
                f"https://pytorch.org/get-started/locally/ if the default wheel does not see the GPU)") if cuda \
            else "pip install torch torchaudio  (no NVIDIA GPU found: CPU build, rendering will be very slow)"
        miss("pip", f"missing Python packages: {', '.join(core)}", hint)

# --- GPU
torch = sys.modules.get("torch")
if torch is not None:
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        gb = p.total_memory / 1024 ** 3
        ok(f"GPU {p.name}, {gb:.0f} GB, CUDA {torch.version.cuda}")
        if gb < MIN_VRAM_GB:
            miss("user", f"GPU has only {gb:.0f} GB, expected at least about {MIN_VRAM_GB} GB (assumption)")
    else:
        smi = run(["nvidia-smi", "-L"]).strip()
        if smi:
            miss("user", "an NVIDIA GPU exists but torch cannot use it (CPU-only wheel or driver too old)",
                 "reinstall torch with the CUDA wheel that matches the driver, or update the driver")
        else:
            miss("user", "no usable GPU: rendering would run on the CPU and be very slow (not measured)")

# --- programs
if shutil.which("ffmpeg"):
    flt = run(["ffmpeg", "-hide_banner", "-filters"])
    need = [f for f in ("atempo", "loudnorm") if f not in flt]
    (miss("sudo", f"ffmpeg lacks filters {need}", "install a full ffmpeg build") if need else ok("ffmpeg with atempo and loudnorm"))
else:
    miss("sudo", "ffmpeg not found", "sudo apt install ffmpeg")
ok("sox program") if shutil.which("sox") else miss("sudo", "sox program not found", "sudo apt install sox")

# --- models in the Hugging Face cache
try:
    from huggingface_hub import constants
    hub = constants.HF_HUB_CACHE
except Exception:
    hub = os.path.join(os.environ.get("HF_HOME", os.path.expanduser("~/.cache/huggingface")), "hub")
absent_models = []
for name, gb in MODELS.items():
    d = os.path.join(hub, "models--" + name.replace("/", "--"), "snapshots")
    if os.path.isdir(d) and any(os.listdir(d)):
        ok(f"model {name}")
    else:
        absent_models.append((name, gb))
if absent_models:
    need_gb = sum(g for _, g in absent_models)
    free_gb = shutil.disk_usage(os.path.dirname(hub) if os.path.isdir(os.path.dirname(hub)) else os.path.expanduser("~")).free / 1024 ** 3
    names = ", ".join(n for n, _ in absent_models)
    miss("download", f"models missing: {names} (about {need_gb:.1f} GB, network needed, {free_gb:.0f} GB free)",
         "python3 check_setup.py --download")
    if free_gb < need_gb + 2:
        miss("user", f"not enough disk space for the models: {free_gb:.0f} GB free, about {need_gb + 2:.0f} GB needed")

# --- optional download
if "--download" in sys.argv and absent_models:
    from huggingface_hub import snapshot_download
    for name, _ in absent_models:
        print(f"Downloading {name} ...", file=sys.stderr)
        snapshot_download(name)
    missing[:] = [m for m in missing if m[0] != "download"]
    print("Download finished.")

for line in ok_lines:
    print(f"  ok       {line}")
for tag, msg, fix in missing:
    print(f"  MISSING  [{tag}] {msg}" + (f"\n             fix: {fix}" if fix else ""))
print("\nReady to render." if not missing else f"\n{len(missing)} problem(s). Fix them, then run this check again.")
sys.exit(0 if not missing else 1)

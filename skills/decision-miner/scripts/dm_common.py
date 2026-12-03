"""Shared helpers for the decision-miner scripts: config, git access, JSON lines."""
import json
import os
import re
import subprocess
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML is missing. Run with: uv run --no-project --with pyyaml python -I <script> ...")

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG = os.path.join(SKILL_DIR, "signals.yaml")
CATEGORIES_FALLBACK = ["technology", "structure", "data", "quality", "operations", "build"]
CHANGES = ["introduced", "changed", "reverted"]
RELEVANCE = ["yes", "maybe", "no"]
REVERSIBILITY = ["cheap", "expensive"]

# Never take a lock or refresh the index of the analysed repository.
GIT_ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C", GIT_PAGER="cat")


def load_config(path=None):
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    cfg["_exclude"] = [re.compile(p) for p in cfg.get("scope", {}).get("exclude", [])]
    for rule in cfg.get("files", {}).values():
        rule["_path"] = re.compile(rule["path"])
    for rule in cfg.get("content", {}).values():
        rule["_files"] = re.compile(rule["files"])
        rule["_pattern"] = re.compile(rule["pattern"])
    for rule in cfg.get("dependencies", {}).get("rules", []):
        rule["_match"] = re.compile(rule["match"])
    conf = cfg.get("config", {})
    conf["_files"] = re.compile(conf.get("files", r"(?!)"))
    for rule in conf.get("rules", []):
        rule["_match"] = re.compile(rule["match"])
    return cfg


def categories(cfg):
    return list((cfg.get("categories") or {}).keys()) or CATEGORIES_FALLBACK


def excluded(cfg, path):
    return any(p.search(path) for p in cfg["_exclude"])


def git(repo, *args, check=True, binary=False):
    res = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", *args],
                         capture_output=True, env=GIT_ENV)
    if check and res.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), res.stderr.decode("utf-8", "replace").strip()))
    return res.stdout if binary else res.stdout.decode("utf-8", "replace")


class CatFile:
    """One long-running `git cat-file --batch` for reading many blobs fast."""

    def __init__(self, repo):
        self.proc = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, env=GIT_ENV)

    def read(self, obj):
        if not obj or set(obj) == {"0"}:
            return None
        self.proc.stdin.write((obj + "\n").encode())
        self.proc.stdin.flush()
        header = self.proc.stdout.readline().decode().split()
        if len(header) < 3 or header[1] == "missing":
            return None
        size = int(header[2])
        data = self.proc.stdout.read(size)
        self.proc.stdout.read(1)
        return data.decode("utf-8", "replace")

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def norm_ws(text):
    return re.sub(r"\s+", " ", text or "").strip()


def github_base(remote):
    """https://github.com/owner/repo for a GitHub remote, else None."""
    if not remote:
        return None
    m = re.match(r"(?:git@github\.com:|https?://(?:[^@/]+@)?github\.com/)([^/]+/[^/]+?)(?:\.git)?/?$", remote.strip())
    return "https://github.com/" + m.group(1) if m else None


def check_out_dir(repo, out):
    """The miner is read-only: refuse an output folder inside the analysed work tree."""
    repo_real = os.path.realpath(repo)
    out_real = os.path.realpath(out)
    if out_real == repo_real or out_real.startswith(repo_real + os.sep):
        sys.exit("--out %s lies inside the analysed repository %s. The miner never writes into the repository: "
                 "choose a folder outside it." % (out, repo))

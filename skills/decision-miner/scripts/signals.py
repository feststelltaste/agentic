#!/usr/bin/env python3
"""decision-miner step 1: signals per commit, deterministic, no LLM.

history mode:  walks the first-parent history (oldest first) and writes one line per commit and signal.
worktree mode: treats everything between a base and the current working tree (commits, staged, unstaged
               and untracked files) as one pseudo-commit WORKTREE.

Reads the repository only: no checkout, no index refresh (GIT_OPTIONAL_LOCKS=0), nothing written into it.

Writes into --out: signals.jsonl, commits.jsonl, excerpts.jsonl, run.json
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dm_common import CatFile, check_out_dir, excluded, git, load_config, write_jsonl, yaml  # noqa: E402

BUILD_FILE = re.compile(r"(^|/)(pom\.xml|build\.gradle(\.kts)?|package\.json|bower\.json)$")
MAX_LINES_PER_SIGNAL = 6
MAX_FILES_PER_SIGNAL = 12
EXCERPT_LINES_PER_FILE = 40
MAX_UNTRACKED_BYTES = 1_000_000


# ---------------------------------------------------------------------------------------------- parsing

def parse_diff(text):
    """Parse `git diff -U0 -M --full-index` output into file changes."""
    changes = []
    cur = None
    in_hunk = False
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            m = re.match(r"diff --git a/(.*) b/(.*)$", line)
            a = b = None
            if m:
                a, b = m.group(1), m.group(2)
            cur = {"old": a, "new": b, "status": "M", "old_blob": None, "new_blob": None, "plus": [], "minus": []}
            changes.append(cur)
            in_hunk = False
            continue
        if cur is None:
            continue
        if not in_hunk:
            if line.startswith("new file mode"):
                cur["status"] = "A"
            elif line.startswith("deleted file mode"):
                cur["status"] = "D"
            elif line.startswith("rename from "):
                cur["status"] = "R"
                cur["old"] = line[len("rename from "):]
            elif line.startswith("rename to "):
                cur["new"] = line[len("rename to "):]
            elif line.startswith("index "):
                m = re.match(r"index ([0-9a-f]+)\.\.([0-9a-f]+)", line)
                if m:
                    cur["old_blob"], cur["new_blob"] = m.group(1), m.group(2)
            elif line.startswith("--- "):
                if line[4:] != "/dev/null" and line.startswith("--- a/"):
                    cur["old"] = line[6:]
            elif line.startswith("+++ "):
                if line[4:] != "/dev/null" and line.startswith("+++ b/"):
                    cur["new"] = line[6:]
            elif line.startswith("@@"):
                in_hunk = True
            continue
        if line.startswith("@@"):
            continue
        if line.startswith("+"):
            cur["plus"].append(line[1:])
        elif line.startswith("-"):
            cur["minus"].append(line[1:])
        elif line.startswith("diff --git"):
            in_hunk = False
    for c in changes:
        if c["status"] == "A":
            c["old"] = None
        if c["status"] == "D":
            c["new"] = None
    return changes


def stream_history(repo, rev, since, until, paths):
    fmt = "%x1eC%H%x1f%P%x1f%an%x1f%aI%x1f%cI%x1f%B%x1d"
    args = ["log", "--reverse", "--first-parent", "--diff-merges=first-parent", "-p", "-U0", "-M", "--full-index",
            "--no-color", "--no-ext-diff", "--format=" + fmt]
    if since:
        args.append("--since=" + since)
    if until:
        args.append("--until=" + until)
    args.append(rev)
    if paths:
        args += ["--"] + paths
    out = git(repo, *args)
    for chunk in out.split("\x1eC")[1:]:
        head, _, diff = chunk.partition("\x1d")
        sha, parents, author, adate, cdate, body = head.split("\x1f", 5)
        yield {"hash": sha, "parents": parents.split(), "author": author, "date": adate, "committer_date": cdate,
               "message": body.strip()}, parse_diff(diff)


# ---------------------------------------------------------------------------------------- build files

def _strip_ns(root):
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def parse_pom(text):
    try:
        root = _strip_ns(ET.fromstring(text.encode("utf-8")))
    except ET.ParseError:
        return None
    props = {}
    for p in root.findall("properties/*"):
        props[p.tag] = (p.text or "").strip()
    props["project.version"] = (root.findtext("version") or root.findtext("parent/version") or "").strip()

    def res(v):
        v = (v or "").strip()
        for _ in range(3):
            v = re.sub(r"\$\{([^}]+)\}", lambda m: props.get(m.group(1), m.group(0)), v)
        return v or None

    deps = {}
    parent = root.find("parent")
    if parent is not None and parent.findtext("artifactId"):
        deps["%s:%s" % (parent.findtext("groupId", "").strip(), parent.findtext("artifactId").strip())] = {
            "version": res(parent.findtext("version")), "scope": "parent"}
    for path in ("dependencies/dependency", "profiles/profile/dependencies/dependency",
                 "dependencyManagement/dependencies/dependency"):
        for d in root.findall(path):
            scope = (d.findtext("scope") or "compile").strip()
            if path.startswith("dependencyManagement") and scope != "import":
                continue
            key = "%s:%s" % ((d.findtext("groupId") or "").strip(), (d.findtext("artifactId") or "").strip())
            deps.setdefault(key, {"version": res(d.findtext("version")), "scope": scope})
    for path in ("build/plugins/plugin", "profiles/profile/build/plugins/plugin"):
        for p in root.findall(path):
            key = "plugin:%s:%s" % ((p.findtext("groupId") or "org.apache.maven.plugins").strip(),
                                    (p.findtext("artifactId") or "").strip())
            deps.setdefault(key, {"version": res(p.findtext("version")), "scope": "plugin"})
    packaging = (root.findtext("packaging") or "jar").strip()
    deps["packaging:" + packaging] = {"version": None, "scope": "packaging"}
    return deps


GRADLE_DEP = re.compile(r"""\b(implementation|api|compile|runtime|runtimeOnly|compileOnly|testImplementation|"""
                        r"""testCompile|testRuntimeOnly|developmentOnly|annotationProcessor|providedRuntime|"""
                        r"""providedCompile)\s*\(?\s*['"]([^:'"\s]+):([^:'"\s]+)(?::([^'"\s]+))?['"]""")
GRADLE_PLUGIN = re.compile(r"""\bid\s*\(?\s*['"]([^'"]+)['"]\s*\)?(?:\s*version\s*\(?\s*['"]([^'"]+)['"])?""")


def parse_gradle(text):
    deps = {}
    for m in GRADLE_DEP.finditer(text):
        scope = "test" if m.group(1).startswith("test") else m.group(1)
        deps.setdefault("%s:%s" % (m.group(2), m.group(3)), {"version": m.group(4), "scope": scope})
    for m in GRADLE_PLUGIN.finditer(text):
        deps.setdefault("plugin:" + m.group(1), {"version": m.group(2), "scope": "plugin"})
    if re.search(r"""\bid\s*\(?\s*['"]war['"]|apply\s+plugin:\s*['"]war['"]""", text):
        deps["packaging:war"] = {"version": None, "scope": "packaging"}
    return deps


def parse_package_json(text, prefix="npm"):
    try:
        data = json.loads(text)
    except ValueError:
        return None
    deps = {}
    for section, scope in (("dependencies", "compile"), ("devDependencies", "test")):
        for name, ver in (data.get(section) or {}).items():
            deps["%s:%s" % (prefix, name)] = {"version": str(ver), "scope": scope}
    return deps


def parse_build_file(path, text):
    if text is None:
        return {}
    if path.endswith("pom.xml"):
        return parse_pom(text)
    if ".gradle" in path:
        return parse_gradle(text)
    return parse_package_json(text, "bower" if path.endswith("bower.json") else "npm")


def major(version):
    if not version or "${" in version:
        return None
    m = re.match(r"\D*(\d+)(?:\.(\d+))?", version)
    if not m:
        return None
    return m.group(1) if m.group(1) != "0" or not m.group(2) else "0.%s" % m.group(2)


# ------------------------------------------------------------------------------------------ config keys

def parse_config(path, text):
    keys = set()
    if text is None:
        return keys
    if path.endswith((".yml", ".yaml")):
        try:
            docs = list(yaml.safe_load_all(text))
        except yaml.YAMLError:
            return keys

        def walk(node, prefix):
            if isinstance(node, dict):
                for k, v in node.items():
                    walk(v, "%s.%s" % (prefix, k) if prefix else str(k))
            elif prefix:
                keys.add(prefix)
        for d in docs:
            walk(d, "")
        return keys
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#!":
            continue
        m = re.match(r"([^=:\s]+)\s*[=:]", line)
        if m:
            keys.add(m.group(1))
    return keys


# ------------------------------------------------------------------------------------------------ miner

class Miner:
    def __init__(self, repo, cfg):
        self.repo = repo
        self.cfg = cfg
        self.files = set()
        self.file_counts = defaultdict(lambda: defaultdict(int))   # rule -> key -> count
        self.content_counts = defaultdict(int)
        self.deps_by_file = {}
        self.config_by_file = {}
        self.minor_bumps = 0
        self.signals = []
        self.index = 0
        self.max_len = cfg.get("scope", {}).get("max_line_length", 400)
        self.jump = cfg.get("jump", {"min_abs": 4, "rel": 0.5})
        self.worktree = False

    # -- state from a tree (start of a --since walk, base of worktree mode)
    def init_from_tree(self, rev, cat):
        out = git(self.repo, "ls-tree", "-r", "--full-tree", rev)
        for line in out.splitlines():
            meta, _, path = line.partition("\t")
            parts = meta.split()
            if len(parts) < 3 or parts[1] != "blob":
                continue
            blob = parts[2]
            self._add_file(path)
            if excluded(self.cfg, path):
                continue
            rules = [r for r in self.cfg.get("content", {}).values() if r["_files"].search(path)]
            needs_build = BUILD_FILE.search(path)
            needs_conf = self.cfg["config"]["_files"].search(path)
            if not (rules or needs_build or needs_conf):
                continue
            text = cat.read(blob) or ""
            for name, rule in self.cfg.get("content", {}).items():
                if rule["_files"].search(path):
                    self.content_counts[name] += sum(1 for ln in text.splitlines()
                                                     if len(ln) <= self.max_len and rule["_pattern"].search(ln))
            if needs_build:
                self.deps_by_file[path] = parse_build_file(path, text) or {}
            if needs_conf:
                self.config_by_file[path] = parse_config(path, text)

    def _file_keys(self, path):
        if excluded(self.cfg, path):
            return []
        keys = []
        for name, rule in self.cfg.get("files", {}).items():
            m = rule["_path"].search(path)
            if m:
                key = m.groupdict().get("key") if "key" in rule["_path"].groupindex else None
                keys.append((name, key or ""))
        return keys

    def _add_file(self, path):
        self.files.add(path)
        for name, key in self._file_keys(path):
            self.file_counts[name][key] += 1

    def _remove_file(self, path):
        if path not in self.files:
            return
        self.files.discard(path)
        for name, key in self._file_keys(path):
            self.file_counts[name][key] -= 1

    def _signal(self, commit, **kw):
        sig = {"id": "%s:%d" % (commit["short"], len(commit["_signals"]) + 1), "commit": commit["hash"],
               "short": commit["short"], "index": commit["index"], "date": commit["date"],
               "author": commit["author"]}
        sig.update(kw)
        sig["files"] = sorted(set(sig.get("files", [])))[:MAX_FILES_PER_SIGNAL]
        sig["lines"] = list(dict.fromkeys(sig.get("lines", [])))[:MAX_LINES_PER_SIGNAL]
        commit["_signals"].append(sig)
        self.signals.append(sig)

    # -- one commit (or the pseudo-commit WORKTREE)
    def process(self, commit, changes, read_new, read_old):
        commit["index"] = self.index
        self.index += 1
        commit["_signals"] = []
        cfg = self.cfg

        # files: snapshot counts of the rules touched, apply changes, compare
        before = {name: dict(keys) for name, keys in self.file_counts.items()}
        touched = defaultdict(lambda: defaultdict(list))   # rule -> key -> paths
        for ch in changes:
            for p in (ch["old"], ch["new"]):
                if p:
                    for name, key in self._file_keys(p):
                        touched[name][key].append(p)
            if ch["status"] in ("D", "R") and ch["old"]:
                self._remove_file(ch["old"])
            if ch["status"] in ("A", "R") and ch["new"]:
                self._add_file(ch["new"])
            if ch["status"] == "M" and ch["new"] and ch["new"] not in self.files:
                self._add_file(ch["new"])
        for name, keys in touched.items():
            rule = cfg["files"][name]
            events = []
            for key, paths in keys.items():
                b = before.get(name, {}).get(key, 0)
                a = self.file_counts[name][key]
                if b == 0 and a > 0:
                    events.append((key, "introduced", b, a, paths))
                elif b > 0 and a == 0:
                    events.append((key, "removed", b, a, paths))
            if rule.get("collapse_nested"):
                for change in ("introduced", "removed"):
                    ks = [e[0] for e in events if e[1] == change]
                    events = [e for e in events if e[1] != change or
                              not any(o != e[0] and e[0].startswith(o + "/") for o in ks)]
            for key, change, b, a, paths in events:
                label = rule.get("label", name) + (" `%s`" % key.replace("/", ".") if key else "")
                self._signal(commit, kind="files", rule=name, subject="files:%s%s" % (name, ":" + key if key else ""),
                             category=rule["category"], weight=rule["weight"], change=change, before=b, after=a,
                             detail="%s %s (%d -> %d files)" % (label, change, b, a), files=paths,
                             lines=["%s %s" % ("+" if change == "introduced" else "-", p) for p in paths])

        # content: count matching added and removed lines
        for name, rule in cfg.get("content", {}).items():
            plus, minus, files, lines = 0, 0, [], []
            for ch in changes:
                path = ch["new"] or ch["old"]
                if not path or excluded(cfg, path) or not rule["_files"].search(path):
                    continue
                hit = False
                for sign, src in (("+", ch["plus"]), ("-", ch["minus"])):
                    for ln in src:
                        if len(ln) <= self.max_len and rule["_pattern"].search(ln):
                            hit = True
                            if sign == "+":
                                plus += 1
                            else:
                                minus += 1
                            if len(lines) < MAX_LINES_PER_SIGNAL * 2:
                                lines.append("%s %s: %s" % (sign, path, ln.strip()[:200]))
                if hit:
                    files.append(path)
            if not files:
                continue
            b = self.content_counts[name]
            a = max(0, b + plus - minus)
            self.content_counts[name] = a
            delta = a - b
            change = None
            if b == 0 and a > 0:
                change = "introduced"
            elif b > 0 and a == 0:
                change = "removed"
            elif abs(delta) >= max(self.jump["min_abs"], self.jump["rel"] * max(a, b)):
                change = "changed"
            elif rule.get("track") == "any" and (plus or minus) and (self.worktree or rule.get("history")):
                change = "changed"
            if change:
                lines.sort(key=lambda s: (s[0] != ("-" if delta < 0 else "+")))
                self._signal(commit, kind="content", rule=name, subject="content:" + name, category=rule["category"],
                             weight=rule["weight"], change=change, before=b, after=a,
                             detail="%s %s (%d -> %d lines, +%d -%d)" % (rule.get("label", name), change, b, a, plus, minus),
                             files=files, lines=lines)

        # dependencies and packaging
        build_changes = [ch for ch in changes if any(p and BUILD_FILE.search(p) and not excluded(cfg, p)
                                                     for p in (ch["old"], ch["new"]))]
        if build_changes:
            old_union = self._dep_union()
            build_lines = defaultdict(list)
            for ch in build_changes:
                if ch["old"] and ch["old"] in self.deps_by_file and ch["status"] in ("D", "R"):
                    del self.deps_by_file[ch["old"]]
                if ch["new"]:
                    parsed = parse_build_file(ch["new"], read_new(ch))
                    if parsed is not None:
                        self.deps_by_file[ch["new"]] = parsed
                for p in (ch["old"], ch["new"]):
                    if p:
                        build_lines[p] += [("+", ln) for ln in ch["plus"]] + [("-", ln) for ln in ch["minus"]]
            new_union = self._dep_union()
            for dep in sorted(set(old_union) | set(new_union)):
                o, n = old_union.get(dep), new_union.get(dep)
                if o and n:
                    mo, mn = major(o["version"]), major(n["version"])
                    if o["version"] != n["version"]:
                        pre = re.compile(cfg.get("dependencies", {}).get("prerelease", r"(?!)"))
                        if mo and mn and mo != mn:
                            change = "changed"
                        elif mo and mo == mn and pre.search(o["version"]) and not pre.search(n["version"]):
                            change = "released"
                        else:
                            self.minor_bumps += 1
                            continue
                    else:
                        continue
                else:
                    change = "introduced" if n else "removed"
                self._dep_signal(commit, dep, change, o, n, build_lines)

        # configuration keys by prefix
        conf = cfg["config"]
        conf_changes = [ch for ch in changes if any(p and conf["_files"].search(p) for p in (ch["old"], ch["new"]))]
        if conf_changes:
            old_prefixes = self._prefixes()
            conf_lines = []
            for ch in conf_changes:
                if ch["old"] and ch["status"] in ("D", "R"):
                    self.config_by_file.pop(ch["old"], None)
                if ch["new"]:
                    self.config_by_file[ch["new"]] = parse_config(ch["new"], read_new(ch))
                conf_lines += [("+", ch["new"] or ch["old"], ln) for ln in ch["plus"]]
                conf_lines += [("-", ch["new"] or ch["old"], ln) for ln in ch["minus"]]
            new_prefixes = self._prefixes()
            changed = [p for p in sorted(set(old_prefixes) | set(new_prefixes))
                       if (p in old_prefixes) != (p in new_prefixes)]
            limit = conf.get("max_signals_per_commit", 6)
            if len(changed) > limit:
                # many prefixes at once: a reorganisation or rename, one signal instead of dozens
                intro = [p for p in changed if p in new_prefixes]
                gone = [p for p in changed if p not in new_prefixes]
                files = sorted({f for p in changed for f in (new_prefixes.get(p) or old_prefixes.get(p))})
                lines = ["+ %s.*" % p for p in intro[:3]] + ["- %s.*" % p for p in gone[:3]]
                self._signal(commit, kind="config", rule="config_reorganised", subject="config:*reorganised*",
                             category=conf["default"]["category"], weight=conf.get("reorganised_weight", 2),
                             change="changed", detail="configuration reorganised: %d key prefixes introduced, %d "
                             "removed" % (len(intro), len(gone)), files=files, lines=lines)
                changed = []
            for prefix in changed:
                change = "introduced" if prefix in new_prefixes else "removed"
                files = sorted(new_prefixes.get(prefix) or old_prefixes.get(prefix))
                rule = next((r for r in conf.get("rules", []) if r["_match"].search(prefix)), conf["default"])
                sign = "+" if change == "introduced" else "-"
                lines = ["%s %s: %s" % (s, p, ln.strip()) for s, p, ln in conf_lines
                         if s == sign and ln.strip().startswith(prefix)]
                self._signal(commit, kind="config", rule="config_prefix", subject="config:" + prefix,
                             category=rule["category"], weight=rule["weight"], change=change,
                             detail="configuration keys `%s.*` %s" % (prefix, change), files=files, lines=lines)
        return commit["_signals"]

    def _dep_union(self):
        union = {}
        for path in sorted(self.deps_by_file):
            for dep, info in (self.deps_by_file[path] or {}).items():
                union.setdefault(dep, info)
        return union

    def _prefixes(self):
        depth = self.cfg["config"].get("prefix_depth", 2)
        out = defaultdict(set)
        for path, keys in self.config_by_file.items():
            for k in keys:
                out[".".join(k.split(".")[:depth])].add(path)
        return out

    def _dep_signal(self, commit, dep, change, o, n, build_lines):
        dcfg = self.cfg.get("dependencies", {})
        if dep.startswith("packaging:"):
            category, weight = "build", 5
            detail = "packaging `%s` %s" % (dep.split(":", 1)[1], change)
        else:
            rule = next((r for r in dcfg.get("rules", []) if r["_match"].search(dep)), dcfg.get("default"))
            category, weight = rule["category"], rule["weight"]
            if change == "changed":
                weight = weight * dcfg.get("major_change_weight_factor", 1.0)
                detail = "dependency `%s` major version %s -> %s" % (dep, o["version"], n["version"])
            elif change == "released":
                change = "changed"
                weight = weight * dcfg.get("release_weight_factor", 0.5)
                detail = "dependency `%s` pre-release to release %s -> %s" % (dep, o["version"], n["version"])
            else:
                info = n or o
                detail = "dependency `%s` %s (%s%s)" % (dep, change, info.get("scope"),
                                                       ", " + info["version"] if info.get("version") else "")
        needle = dep.split(":")[-1]
        if dep.startswith("packaging:"):
            needle = "packaging" if any("<packaging>" in ln for lines in build_lines.values() for _, ln in lines) \
                else "war"
        files, lines = [], []
        needle_re = re.compile(r"(?<![\w.-])%s(?![\w.-])" % re.escape(needle)) if needle else None
        for path, pl in build_lines.items():
            for sign, ln in pl:
                if needle_re and needle_re.search(ln) and len(ln) <= self.max_len:
                    lines.append("%s %s: %s" % (sign, path, ln.strip()[:200]))
                    files.append(path)
            if not files:
                files.append(path)
        if o and n and n.get("version"):
            owners = [p for p, d in self.deps_by_file.items() if dep in (d or {})] or list(build_lines)
            ver_lines = ["%s %s: %s" % (sign, p, ln.strip()[:200]) for p in owners for sign, ln in build_lines.get(p, [])
                         if n["version"] in ln or (o.get("version") and o["version"] in ln)]
            lines = ver_lines[:3] + lines
            files = sorted(set(owners) & set(build_lines)) or files
        self._signal(commit, kind="dependency", rule="dependency", subject="dep:" + dep, category=category,
                     weight=weight, change=change, detail=detail, files=files, lines=lines,
                     before=o and o.get("version"), after=n and n.get("version"))


# --------------------------------------------------------------------------------------------- excerpts

def make_excerpt(changes, signals, cfg):
    paths = {f for s in signals for f in s["files"]}
    out = {}
    for ch in changes:
        path = ch["new"] or ch["old"]
        if path not in paths and ch["old"] not in paths:
            continue
        lines = []
        if ch["status"] == "R":
            lines.append("# renamed from %s" % ch["old"])
        for sign, src in (("-", ch["minus"]), ("+", ch["plus"])):
            for ln in src:
                if len(ln) <= cfg.get("scope", {}).get("max_line_length", 400):
                    lines.append(sign + ln)
        if len(lines) > EXCERPT_LINES_PER_FILE:
            lines = lines[:EXCERPT_LINES_PER_FILE] + ["... %d more lines" % (len(lines) - EXCERPT_LINES_PER_FILE)]
        out[path] = {"status": ch["status"], "lines": lines}
    return out


# ------------------------------------------------------------------------------------------------- main

def default_base(repo):
    for ref in ("main", "master", "origin/main", "origin/master"):
        res = git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}", check=False).strip()
        if res:
            return git(repo, "merge-base", "HEAD", ref).strip()
    sys.exit("No main or master branch found: pass --base.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["history", "worktree"])
    ap.add_argument("--repo", default=".", help="repository or worktree to analyse (default: current folder)")
    ap.add_argument("--out", required=True, help="output folder, outside the analysed repository")
    ap.add_argument("--config", help="signals.yaml (default: the one next to the skill)")
    ap.add_argument("--rev", default="HEAD", help="history mode: last commit of the walk")
    ap.add_argument("--since", help="history mode: only commits since this date (git --since)")
    ap.add_argument("--until", help="history mode: only commits until this date")
    ap.add_argument("--paths", nargs="*", help="history mode: only commits touching these paths")
    ap.add_argument("--base", help="worktree mode: base commit (default: merge base of HEAD with main/master)")
    args = ap.parse_args()

    repo = git(args.repo, "rev-parse", "--show-toplevel").strip()
    check_out_dir(repo, args.out)
    os.makedirs(args.out, exist_ok=True)
    cfg = load_config(args.config)
    miner = Miner(repo, cfg)
    cat = CatFile(repo)
    started = time.time()
    commits_out, excerpts_out = [], []
    run = {"mode": args.mode, "repo": repo, "head": git(repo, "rev-parse", "HEAD").strip(),
           "config": os.path.abspath(args.config) if args.config else "signals.yaml (skill default)",
           "remote": git(repo, "remote", "get-url", "origin", check=False).strip() or None,
           "started": dt.datetime.now().isoformat(timespec="seconds")}

    def emit(commit, changes, read_new, read_old):
        sigs = miner.process(commit, changes, read_new, read_old)
        commit.pop("_signals", None)
        commit["files"] = sorted({p for ch in changes for p in (ch["old"], ch["new"]) if p})
        commit["file_count"] = len(commit["files"])
        commit["signal_count"] = len(sigs)
        if len(commit["files"]) > 300:
            commit["files"] = commit["files"][:300]
            commit["files_truncated"] = True
        commits_out.append(commit)
        if sigs:
            excerpts_out.append({"commit": commit["hash"], "files": make_excerpt(changes, sigs, cfg)})

    if args.mode == "history":
        run.update(rev=args.rev, since=args.since, until=args.until, paths=args.paths, walk="first-parent")
        first = True
        merges = 0
        for commit, changes in stream_history(repo, args.rev, args.since, args.until, args.paths):
            if first:
                first = False
                if commit["parents"]:
                    miner.init_from_tree(commit["parents"][0], cat)
                    run["start_state"] = commit["parents"][0]
            commit["short"] = commit["hash"][:7]
            if len(commit["parents"]) > 1:
                merges += 1
                merged = git(repo, "log", "--no-merges", "--format=%h %B%x1d",
                             "%s..%s" % (commit["parents"][0], commit["hash"]), check=False)
                commit["merged_messages"] = [m.strip() for m in merged.split("\x1d") if m.strip()][:50]
            emit(commit, changes, lambda ch: cat.read(ch["new_blob"]), lambda ch: cat.read(ch["old_blob"]))
        run["merges"] = merges
    else:
        base = git(repo, "rev-parse", args.base).strip() if args.base else default_base(repo)
        run["base"] = base
        miner.worktree = True
        miner.init_from_tree(base, cat)
        diff = git(repo, "diff", "-U0", "-M", "--full-index", "--no-color", "--no-ext-diff", base)
        changes = parse_diff(diff)
        untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z").split("\0")
        for path in [p for p in untracked if p]:
            full = os.path.join(repo, path)
            try:
                if os.path.getsize(full) > MAX_UNTRACKED_BYTES:
                    continue
                with open(full, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            if b"\0" in data[:8000]:
                text_lines = []
            else:
                text_lines = data.decode("utf-8", "replace").split("\n")
            changes.append({"old": None, "new": path, "status": "A", "old_blob": None, "new_blob": None,
                            "plus": text_lines, "minus": [], "untracked": True})
        run["untracked_files"] = sum(1 for c in changes if c.get("untracked"))
        run["changed_files"] = len(changes)
        msgs = git(repo, "log", "--format=%h %B%x1d", "%s..HEAD" % base, check=False)
        committed = [m.strip() for m in msgs.split("\x1d") if m.strip()]
        run["commits_since_base"] = len(committed)

        def read_disk(ch):
            try:
                with open(os.path.join(repo, ch["new"]), encoding="utf-8", errors="replace") as fh:
                    return fh.read()
            except OSError:
                return None
        commit = {"hash": "WORKTREE", "short": "worktree", "parents": [base], "author": "working tree",
                  "date": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                  "committer_date": None,
                  "message": "Pseudo-commit: all changes between %s and the working tree (committed, staged, "
                             "unstaged, untracked)." % base[:7],
                  "merged_messages": committed}
        emit(commit, changes, read_disk, lambda ch: cat.read(ch["old_blob"]))
    cat.close()

    write_jsonl(os.path.join(args.out, "signals.jsonl"), miner.signals)
    write_jsonl(os.path.join(args.out, "commits.jsonl"), commits_out)
    write_jsonl(os.path.join(args.out, "excerpts.jsonl"), excerpts_out)
    run.update(commits=len(commits_out), commits_with_signals=sum(1 for c in commits_out if c["signal_count"]),
               signals=len(miner.signals), minor_version_bumps_ignored=miner.minor_bumps,
               seconds=round(time.time() - started, 2))
    with open(os.path.join(args.out, "run.json"), "w", encoding="utf-8") as fh:
        json.dump(run, fh, indent=2)
    print("%s: %d commits, %d with signals, %d signals, %d minor version bumps ignored, %.1fs -> %s" % (
        args.mode, run["commits"], run["commits_with_signals"], run["signals"], miner.minor_bumps, run["seconds"],
        os.path.join(args.out, "signals.jsonl")))


if __name__ == "__main__":
    main()

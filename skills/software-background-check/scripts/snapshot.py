#!/usr/bin/env python3
"""Save a public web source as a snapshot so that quotes can be checked later.

Usage:
    snapshot.py URL --out SNAPSHOT_DIR [--note TEXT]
    snapshot.py URL --out SNAPSHOT_DIR --text-from FILE|- [--by agent-tool|user|search-result|archive]

The second form stores text that was obtained another way (the agent's own web
fetch or search tool, a page the user saved, a web archive copy) under the same
layout, so quotes can still be checked. Use it whenever the direct fetch fails.

Writes, named by a short hash of the URL and the access time:
    <id>.html or <id>.<ext>   the response body as received
    <id>.txt                  plain text (HTML stripped, whitespace normalised); for PDFs
                              the text from `pdftotext` if it is installed
    <id>.json                 metadata: url, final url, status, content type, accessed (UTC)

Prints the path of the .txt file, which goes into the ledger as "snapshot".
Standard library only. Respects robots.txt; stops when the site disallows the fetch.
"""
import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path

USER_AGENT = "software-background-check-snapshot/1.0"


def allowed_by_robots(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    robots = urllib.parse.urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots)
    try:
        rp.read()
    except Exception:
        return True  # no robots.txt reachable: no rule to follow
    return rp.can_fetch(USER_AGENT, url)


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|article)>", "\n", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    text = html.unescape(raw)
    lines = [re.sub(r"[ \t ]+", " ", l).strip() for l in text.splitlines()]
    return "\n".join(l for l in lines if l)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--out", required=True, help="snapshot directory")
    ap.add_argument("--note", default="", help="free text stored in the metadata")
    ap.add_argument("--text-from", help="store this text (file path or - for stdin) instead of fetching")
    ap.add_argument("--by", default="script", choices=["script", "agent-tool", "user", "search-result", "archive"],
                    help="how the text was obtained (with --text-from)")
    args = ap.parse_args()

    if args.text_from:
        accessed = datetime.now(timezone.utc).replace(microsecond=0)
        sid = hashlib.sha256(f"{args.url}|{accessed.isoformat()}".encode()).hexdigest()[:10]
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        text = sys.stdin.read() if args.text_from == "-" else Path(args.text_from).read_text(encoding="utf-8", errors="replace")
        if "<html" in text[:500].lower():
            text = html_to_text(text)
        by = args.by if args.by != "script" else "agent-tool"
        txt_path = out / f"{sid}.txt"
        txt_path.write_text(f"URL: {args.url}\nACCESSED: {accessed.isoformat()}\nBY: {by}\n\n{text}", encoding="utf-8")
        (out / f"{sid}.json").write_text(json.dumps({"url": args.url, "accessed": accessed.isoformat(), "text": txt_path.name,
                                                     "by": by, "note": args.note}, indent=2), encoding="utf-8")
        print(txt_path)
        return 0

    if not allowed_by_robots(args.url):
        print(f"robots.txt disallows automated fetching of {args.url}. Fetch the single page with your own web tool and store it with --text-from.", file=sys.stderr)
        return 3

    accessed = datetime.now(timezone.utc).replace(microsecond=0)
    sid = hashlib.sha256(f"{args.url}|{accessed.isoformat()}".encode()).hexdigest()[:10]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(args.url, headers={"User-Agent": USER_AGENT, "Accept-Language": "de,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read()
            status = resp.status
            final_url = resp.geturl()
            ctype = resp.headers.get("Content-Type", "")
    except Exception as e:
        print(f"fetch failed: {e}. Fetch it with your own web tool, or take the web archive copy, and store it with --text-from.", file=sys.stderr)
        return 2

    if "pdf" in ctype.lower() or args.url.lower().endswith(".pdf"):
        raw_path = out / f"{sid}.pdf"
        raw_path.write_bytes(body)
        text = ""
        if shutil.which("pdftotext"):
            text = subprocess.run(["pdftotext", "-layout", str(raw_path), "-"],
                                  capture_output=True, text=True).stdout
        else:
            print("pdftotext not installed: the .txt is empty, quotes cannot be checked", file=sys.stderr)
    else:
        charset = "utf-8"
        m = re.search(r"charset=([\w-]+)", ctype)
        if m:
            charset = m.group(1)
        decoded = body.decode(charset, errors="replace")
        raw_path = out / f"{sid}.html"
        raw_path.write_text(decoded, encoding="utf-8")
        text = html_to_text(decoded) if "html" in ctype.lower() or "<html" in decoded[:500].lower() else decoded

    txt_path = out / f"{sid}.txt"
    txt_path.write_text(f"URL: {args.url}\nACCESSED: {accessed.isoformat()}\n\n{text}", encoding="utf-8")
    (out / f"{sid}.json").write_text(json.dumps({
        "url": args.url, "final_url": final_url, "status": status, "content_type": ctype,
        "accessed": accessed.isoformat(), "raw": raw_path.name, "text": txt_path.name,
        "by": "script", "note": args.note,
    }, indent=2), encoding="utf-8")
    print(txt_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

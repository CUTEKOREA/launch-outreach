#!/usr/bin/env python3
"""Local record of channels you have already contacted, so a draft is not
made twice for the same community.

The file stores no names, handles or URLs: each line is a SHA-256 hash of
the normalized channel plus the date you recorded. Nothing is sent anywhere;
you run `add` yourself after you have sent a message by hand.

Usage:
  python3 outreach_history.py add  CHANNEL_URL [--file PATH] [--date YYYY-MM-DD]
  python3 outreach_history.py check CHANNEL_URL [--file PATH]
Standard library only, Python 3.8+.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.parse

DEFAULT_FILE = "outreach_history.jsonl"
TRACKING_PARAMS = re.compile(r"^(utm_|ref$|ref_src$|fbclid$|gclid$)", re.I)
BARE_DOMAIN = re.compile(r"^(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#]|$)", re.I)


def normalize_channel(value):
    """Canonical key for a channel: lowercased host without www, no scheme,
    no trailing slash, no fragment, no tracking parameters. Non-URLs are
    case-folded and whitespace-collapsed."""
    value = (value or "").strip()
    if "://" not in value and BARE_DOMAIN.match(value):
        value = "https://" + value  # "disquiet.io/" is the same channel as "https://disquiet.io"
    parts = urllib.parse.urlsplit(value if "://" in value else "")
    if not parts.netloc:
        return "name:" + re.sub(r"\s+", " ", value).casefold()
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    try:
        host = host.encode("idna").decode("ascii")  # 한글 도메인 == punycode
    except UnicodeError:
        pass
    default_port = {"http": 80, "https": 443}.get(parts.scheme.lower())
    try:
        port = parts.port
    except ValueError:
        port = None
    if port and port != default_port:
        host += ":%d" % port
    path = urllib.parse.unquote(parts.path).rstrip("/")
    query = urllib.parse.urlencode(sorted(
        (k, v) for k, v in urllib.parse.parse_qsl(parts.query) if not TRACKING_PARAMS.match(k)))
    return host + path + ("?" + query if query else "")


def channel_key(value):
    return hashlib.sha256(normalize_channel(value).encode("utf-8")).hexdigest()


def load(path):
    """Return {key: date}. A missing file is an empty history."""
    seen = {}
    if not path or not os.path.exists(path):
        return seen
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                seen[row["key"]] = row.get("date")
            except (ValueError, KeyError, TypeError):
                raise ValueError("%s:%d: 이력 줄을 읽지 못함" % (path, n))
    return seen


def add(path, channel, date=None):
    date = date or datetime.date.today().isoformat()
    datetime.date.fromisoformat(date)  # reject typos before writing
    key = channel_key(channel)
    if key in load(path):
        return False, key
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"key": key, "date": date}) + "\n")
    return True, key


def main(argv=None):
    ap = argparse.ArgumentParser(description="연락한 채널을 해시로만 기록합니다 (발송 기능 없음).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("add", "check"):
        sp = sub.add_parser(name)
        sp.add_argument("channel")
        sp.add_argument("--file", default=DEFAULT_FILE)
        if name == "add":
            sp.add_argument("--date", help="YYYY-MM-DD (기본: 오늘)")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "add":
            added, _ = add(args.file, args.channel, args.date)
            print("기록함" if added else "이미 기록돼 있음")
            return 0
        date = load(args.file).get(channel_key(args.channel))
        print("연락 기록 있음: %s" % date if date else "기록 없음")
        return 0
    except ValueError as e:
        print("오류: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

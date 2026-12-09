#!/usr/bin/env python3
"""Read a service page and print what it says about itself as JSON.

Collects the title, meta/Open Graph/Twitter descriptions, JSON-LD
name/description, headings and the start of the visible body text. Pages
rendered by JavaScript often have an empty body; the metadata usually
survives, and with --sitemap (automatic when the body is nearly empty) the
page paths listed in /sitemap.xml are added as further clues.

Nothing is invented: a field the page does not provide is null, and a page
that cannot be read gives "ok": false with a reason starting "확인 못 함".

Standard library only, Python 3.8+.
Usage: python3 read_page.py URL [--sitemap] [--timeout SECONDS] [--browser-ua-retry]
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import html as html_lib
from html.parser import HTMLParser

__version__ = "0.2.0"

BOT_UA = "launch-outreach/%s (+https://github.com/CUTEKOREA/launch-outreach)" % __version__
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
MAX_BYTES = 2000000
BODY_LIMIT = 1500
THIN_BODY = 200          # fewer visible characters than this: treat as a JS-rendered page
MAX_HEADINGS = 12
MAX_SITEMAP_URLS = 30
UNVERIFIED = "확인 못 함"

SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}
LD_TYPES_WANTED = ("name", "headline", "description", "keywords", "applicationCategory", "@type")


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_tag = None
        self.meta = {}
        self.ld_blocks = []
        self.headings = []
        self.body_parts = []
        self.lang = None
        self._title_done = False
        self._in_title = False
        self._skip = 0
        self._in_ld = False
        self._ld_buf = []
        self._heading = None
        self._heading_buf = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html" and a.get("lang"):
            self.lang = a["lang"]
        elif tag == "title" and not self._title_done and not self._skip:
            self._in_title = True
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in_ld = True
            self._ld_buf = []
            self._skip += 1
        elif tag in SKIP_TAGS:
            self._skip += 1
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").strip().lower()
            content = a.get("content", "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = content
        elif tag in ("h1", "h2") and not self._skip:
            self._heading = tag
            self._heading_buf = []

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title = False
            self._title_done = True
        elif tag == "script" and self._in_ld:
            self._in_ld = False
            self.ld_blocks.append("".join(self._ld_buf))
            self._skip -= 1
        elif tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag == self._heading:
            text = clean(" ".join(self._heading_buf))
            if text and len(self.headings) < MAX_HEADINGS:
                self.headings.append({"level": tag, "text": text[:200]})
            self._heading = None

    def handle_data(self, data):
        if self._in_ld:
            self._ld_buf.append(data)
        elif self._in_title:
            self.title_tag = (self.title_tag or "") + data
        elif not self._skip:
            self.body_parts.append(data)
            if self._heading:
                self._heading_buf.append(data)


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def first(*values):
    for v in values:
        v = clean(v) if isinstance(v, str) else v
        if v:
            return v
    return None


def ld_objects(raw_blocks):
    """Flatten JSON-LD blocks (objects, lists, @graph) into a list of dicts."""
    out = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            out.append(node)
            if "@graph" in node:
                walk(node["@graph"])

    for raw in raw_blocks:
        try:
            walk(json.loads(raw))
        except (ValueError, RecursionError):
            continue  # broken or absurdly nested JSON-LD is common; skip it rather than guess
    return out


def summarize_ld(objects):
    rows = []
    for obj in objects:
        row = {}
        for key in LD_TYPES_WANTED:
            value = obj.get(key)
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value if isinstance(v, (str, int, float)))
            if isinstance(value, (str, int, float)) and clean(str(value)):
                row[key.lstrip("@")] = clean(str(value))[:300]
        if len(row) > 1 or (row and "type" not in row):
            rows.append(row)
    return rows[:5]


def parse_html(html, url=None):
    """Turn an HTML string into the output fields. No network access."""
    p = PageParser()
    p.feed(html)
    p.close()
    m = p.meta
    ld = summarize_ld(ld_objects(p.ld_blocks))
    ld_name = next((r.get("name") or r.get("headline") for r in ld if r.get("name") or r.get("headline")), None)
    ld_desc = next((r["description"] for r in ld if r.get("description")), None)
    body = clean(" ".join(p.body_parts))
    title_tag = first(p.title_tag)
    if title_tag and (not p._title_done or "<" in title_tag):
        # unclosed <title>: the parser kept the rest of the page as title text
        body = body or clean(html_lib.unescape(re.sub(r"<[^>]*>", " ", title_tag)))
        title_tag = None
    return {
        "url": url,
        "title": first(m.get("og:title"), m.get("twitter:title"), title_tag, ld_name),
        "title_tag": title_tag,
        "site_name": first(m.get("og:site_name"), m.get("application-name")),
        "description": first(m.get("description"), m.get("og:description"),
                             m.get("twitter:description"), ld_desc),
        "meta": {k: m[k] for k in ("description", "og:title", "og:description", "og:site_name",
                                   "twitter:title", "twitter:description", "keywords") if k in m},
        "json_ld": ld,
        "lang": p.lang,
        "headings": p.headings,
        "body_head": body[:BODY_LIMIT] or None,
        "body_chars": len(body),
    }


def check_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("http(s) 주소만 읽습니다: %r" % url)


class HttpOnlyRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(urllib.parse.urljoin(req.full_url, newurl))  # stop before following, e.g. to ftp://
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(HttpOnlyRedirects)


def fetch(url, ua, timeout):
    """Return (final_url, content_type, text). Raises on HTTP and network errors."""
    req = urllib.request.Request(url, headers={
        "User-Agent": ua,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",
        "Accept-Language": "ko,en;q=0.8",
    })
    with OPENER.open(req, timeout=timeout) as res:
        check_url(res.geturl())  # a redirect must not leave http(s)
        raw = res.read(MAX_BYTES)
        ctype = res.headers.get_content_type()
        charset = res.headers.get_content_charset() or sniff_charset(raw) or "utf-8"
        try:
            text = raw.decode(charset, errors="replace")
        except LookupError:  # unknown charset name in the header
            text = raw.decode("utf-8", errors="replace")
        return res.geturl(), ctype, text


def sniff_charset(raw):
    """<meta charset> or http-equiv charset in the first 4 KB (EUC-KR boards often omit the header)."""
    m = re.search(rb"<meta[^>]+charset\s*=\s*[\"']?([\w-]+)", raw[:4096], flags=re.I)
    return m.group(1).decode("ascii") if m else None


def fetch_with_retry(url, timeout, fetcher=fetch, browser_ua_retry=False):
    try:
        return fetcher(url, BOT_UA, timeout)
    except urllib.error.HTTPError as e:
        if e.code != 403 or not browser_ua_retry:
            raise
        e.close()
        # Opt-in, one retry, meant for your own service page behind a CDN that
        # blocks unknown agents. Do not use it to get past a community's bot block.
        return fetcher(url, BROWSER_UA, timeout)


def describe_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        exc.close()  # an HTTPError holds the open response
        hint = " (봇 차단일 수 있음: 브라우저로 직접 열어 확인)" if exc.code in (401, 403, 429) else ""
        return "HTTP %s%s" % (exc.code, hint)
    if isinstance(exc, urllib.error.URLError):
        return "연결 실패: %s" % exc.reason
    return "%s: %s" % (type(exc).__name__, exc)


def parse_sitemap(xml_text, limit=MAX_SITEMAP_URLS):
    """Return <loc> URLs from a sitemap or sitemap index, in document order."""
    locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml_text, flags=re.I)
    seen, out = set(), []
    for loc in locs:
        loc = loc.replace("&amp;", "&")
        if loc not in seen:
            seen.add(loc)
            out.append(loc)
        if len(out) >= limit:
            break
    return out


def read_sitemap(page_url, timeout, fetcher=fetch, browser_ua_retry=False):
    parts = urllib.parse.urlsplit(page_url)
    sitemap_url = "%s://%s/sitemap.xml" % (parts.scheme, parts.netloc)
    result = {"url": sitemap_url, "ok": False, "urls": [], "reason": None}
    try:
        _, _, text = fetch_with_retry(sitemap_url, timeout, fetcher, browser_ua_retry)
    except Exception as e:  # report every failure the same way: unverified, with the reason
        result["reason"] = "%s: %s" % (UNVERIFIED, describe_error(e))
        return result
    urls = parse_sitemap(text)
    if urls:
        result.update(ok=True, urls=urls)
    else:
        result["reason"] = "%s: sitemap.xml에서 <loc> 항목을 찾지 못함" % UNVERIFIED
    return result


def read(url, timeout=15, sitemap=False, fetcher=fetch, browser_ua_retry=False):
    result = {"url": url, "final_url": None, "ok": False, "reason": None}
    try:
        check_url(url)
        final_url, ctype, html = fetch_with_retry(url, timeout, fetcher, browser_ua_retry)
    except Exception as e:
        result["reason"] = "%s: %s" % (UNVERIFIED, describe_error(e))
        return result
    result["final_url"] = final_url
    if ctype not in ("text/html", "application/xhtml+xml", "text/plain", ""):
        result["reason"] = "%s: HTML이 아님 (%s)" % (UNVERIFIED, ctype)
        return result
    try:
        page = parse_html(html, url)
    except Exception as e:
        result["reason"] = "%s: HTML 파싱 실패: %s" % (UNVERIFIED, e)
        return result
    page.pop("url")
    result.update(page)
    result["ok"] = True
    thin = page["body_chars"] < THIN_BODY
    if thin:
        result["reason"] = ("본문 텍스트가 %d자뿐임: 자바스크립트로 그리는 페이지일 수 있음. "
                            "title·description·json_ld·sitemap만 근거로 쓰고, 본문 내용은 %s."
                            % (page["body_chars"], UNVERIFIED))
    if sitemap or thin:
        result["sitemap"] = read_sitemap(url, timeout, fetcher, browser_ua_retry)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description="서비스 페이지를 읽어 JSON으로 출력합니다 (발송·로그인 없음).")
    ap.add_argument("url")
    ap.add_argument("--sitemap", action="store_true", help="/sitemap.xml의 페이지 주소도 읽기 (본문이 비면 자동)")
    ap.add_argument("--timeout", type=float, default=15)
    ap.add_argument("--browser-ua-retry", action="store_true",
                    help="403이면 브라우저 User-Agent로 1회 재시도 (내 서비스 페이지용)")
    ap.add_argument("--version", action="version", version="read_page %s" % __version__)
    args = ap.parse_args(argv)
    result = read(args.url, timeout=args.timeout, sitemap=args.sitemap,
                  browser_ua_retry=args.browser_ua_retry)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

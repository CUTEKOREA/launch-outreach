"""Offline tests. Run: python3 -m unittest discover -s tests"""
import copy
import io
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import outreach_history  # noqa: E402
import read_page  # noqa: E402
import render_drafts  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures")
EXAMPLE = os.path.join(ROOT, "examples", "candidates.json")


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def fake_fetcher(pages):
    """pages: {url: text or Exception}. Records (url, ua) calls."""
    calls = []

    def fetch(url, ua, timeout):
        calls.append((url, ua))
        page = pages.get(url)
        if page is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO())
        if isinstance(page, Exception):
            raise page
        ctype = "application/xml" if url.endswith(".xml") else "text/html"
        return url, ctype, page

    fetch.calls = calls
    return fetch


def forbidden(url):
    return urllib.error.HTTPError(url, 403, "Forbidden", {}, io.BytesIO())


class ParseHtmlTest(unittest.TestCase):
    def test_static_page(self):
        r = read_page.parse_html(fixture("static.html"), "https://x.example")
        self.assertEqual(r["title"], "포켓메모")                     # og:title wins
        self.assertEqual(r["title_tag"], "포켓메모 · 회의 메모 요약")  # whitespace collapsed
        self.assertEqual(r["description"], "말로 남긴 회의 메모를 할 일로 요약합니다")
        self.assertEqual(r["meta"]["keywords"], "회의록, 음성 메모")
        self.assertEqual(r["lang"], "ko")
        self.assertEqual([h["text"] for h in r["headings"]], ["회의가 끝나면 할 일이 남습니다", "요금"])
        self.assertIn("& 결정 사항", r["body_head"])                 # entities decoded

    def test_svg_title_script_and_style_are_not_text(self):
        r = read_page.parse_html(fixture("static.html"))
        self.assertNotIn("menu icon", r["title_tag"])
        self.assertNotIn("menu icon", r["body_head"])
        self.assertNotIn("스크립트", r["body_head"])
        self.assertNotIn("color:red", r["body_head"])

    def test_js_rendered_page_keeps_metadata_and_json_ld(self):
        r = read_page.parse_html(fixture("spa.html"))
        self.assertEqual(r["title"], "PocketMemo - meeting notes to to-dos")
        self.assertEqual(r["description"], "Turn voice memos into decisions and to-dos.")
        self.assertLess(r["body_chars"], read_page.THIN_BODY)
        app = [x for x in r["json_ld"] if x.get("type") == "SoftwareApplication"][0]
        self.assertEqual(app["keywords"], "meeting notes, voice memo")
        self.assertEqual(app["applicationCategory"], "BusinessApplication")
        self.assertNotIn("enable JavaScript", r["body_head"] or "")  # noscript is skipped

    def test_json_ld_description_used_when_meta_missing(self):
        html = ('<html><head><script type="application/ld+json">'
                '{"@type":"Product","name":"Only LD","description":"from ld"}</script></head></html>')
        r = read_page.parse_html(html)
        self.assertEqual(r["title"], "Only LD")
        self.assertEqual(r["description"], "from ld")

    def test_unclosed_title_is_not_used_as_title(self):
        r = read_page.parse_html("<title>Hello</head><body><h1>Head</h1><p>" + "word " * 60)
        self.assertIsNone(r["title_tag"])
        self.assertIn("word word", r["body_head"])

    def test_deeply_nested_json_ld_is_skipped(self):
        r = read_page.parse_html('<script type="application/ld+json">' + "[" * 100000 + "</script><p>hi")
        self.assertEqual(r["json_ld"], [])
        self.assertEqual(r["body_head"], "hi")

    def test_meta_charset_sniffing(self):
        self.assertEqual(read_page.sniff_charset(b'<meta charset="EUC-KR">'), "EUC-KR")
        self.assertEqual(read_page.sniff_charset(
            b'<meta http-equiv="Content-Type" content="text/html; charset=euc-kr">'), "euc-kr")
        self.assertIsNone(read_page.sniff_charset(b"<html>"))

    def test_empty_page_gives_nulls_not_guesses(self):
        r = read_page.parse_html("<html><body></body></html>")
        for key in ("title", "title_tag", "description", "site_name", "body_head", "lang"):
            self.assertIsNone(r[key], key)
        self.assertEqual(r["json_ld"], [])


class SitemapTest(unittest.TestCase):
    def test_parse_dedupes_and_unescapes(self):
        urls = read_page.parse_sitemap(fixture("sitemap.xml"))
        self.assertEqual(urls, ["https://pocketmemo.example/", "https://pocketmemo.example/pricing",
                                "https://pocketmemo.example/blog?a=1&b=2"])

    def test_limit(self):
        xml = "".join("<loc>https://e.example/%d</loc>" % i for i in range(100))
        self.assertEqual(len(read_page.parse_sitemap(xml)), read_page.MAX_SITEMAP_URLS)


class ReadTest(unittest.TestCase):
    URL = "https://pocketmemo.example/"
    SITEMAP = "https://pocketmemo.example/sitemap.xml"

    def test_thin_page_reads_sitemap_automatically(self):
        f = fake_fetcher({self.URL: fixture("spa.html"), self.SITEMAP: fixture("sitemap.xml")})
        r = read_page.read(self.URL, fetcher=f)
        self.assertTrue(r["ok"])
        self.assertIn("확인 못 함", r["reason"])
        self.assertTrue(r["sitemap"]["ok"])
        self.assertEqual(len(r["sitemap"]["urls"]), 3)

    def test_full_page_skips_sitemap_unless_asked(self):
        f = fake_fetcher({self.URL: fixture("static.html")})
        r = read_page.read(self.URL, fetcher=f)
        self.assertIsNone(r["reason"])
        self.assertNotIn("sitemap", r)
        r = read_page.read(self.URL, fetcher=f, sitemap=True)
        self.assertFalse(r["sitemap"]["ok"])
        self.assertTrue(r["sitemap"]["reason"].startswith("확인 못 함: HTTP 404"))

    def test_403_is_unverified_without_retry_by_default(self):
        f = fake_fetcher({self.URL: forbidden(self.URL)})
        r = read_page.read(self.URL, fetcher=f)
        self.assertFalse(r["ok"])
        self.assertTrue(r["reason"].startswith("확인 못 함: HTTP 403"))
        self.assertEqual(len(f.calls), 1)

    def test_403_retry_is_opt_in_and_happens_once(self):
        f = fake_fetcher({self.URL: forbidden(self.URL)})
        r = read_page.read(self.URL, fetcher=f, browser_ua_retry=True)
        self.assertFalse(r["ok"])
        self.assertEqual([ua for _, ua in f.calls], [read_page.BOT_UA, read_page.BROWSER_UA])

    def test_non_http_urls_are_refused(self):
        for url in ("file:///etc/passwd", "ftp://e.example/", "javascript:alert(1)", "example.com"):
            r = read_page.read(url, fetcher=fake_fetcher({}))
            self.assertFalse(r["ok"], url)
            self.assertIn("http(s)", r["reason"])

    def test_network_error_reason(self):
        f = fake_fetcher({self.URL: urllib.error.URLError("timed out")})
        r = read_page.read(self.URL, fetcher=f)
        self.assertEqual(r["reason"], "확인 못 함: 연결 실패: timed out")

    def test_redirect_to_other_scheme_is_refused_before_following(self):
        handler = read_page.HttpOnlyRedirects()
        req = urllib.request.Request("https://e.example/")
        with self.assertRaises(ValueError):
            handler.redirect_request(req, None, 302, "Found", {}, "ftp://e.example/x")

    def test_sitemap_comes_from_the_requested_host(self):
        def fetch(url, ua, timeout):
            if url == self.URL:
                return "https://linktr.ee/svc", "text/html", "<html></html>"
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO())
        r = read_page.read(self.URL, fetcher=fetch)
        self.assertEqual(r["sitemap"]["url"], self.SITEMAP)

    def test_non_html_is_unverified(self):
        def fetch(url, ua, timeout):
            return url, "application/pdf", "%PDF-1.7"
        r = read_page.read(self.URL, fetcher=fetch)
        self.assertFalse(r["ok"])
        self.assertIn("HTML이 아님", r["reason"])


class ParticleTest(unittest.TestCase):
    def test_hangul(self):
        self.assertEqual(render_drafts.particle("포켓메모", "이라는", "라는"), "라는")
        self.assertEqual(render_drafts.particle("노션", "이라는", "라는"), "이라는")
        self.assertEqual(render_drafts.particle("디스콰이엇", "과", "와"), "과")
        self.assertEqual(render_drafts.particle("캐시노트", "을", "를"), "를")

    def test_latin_and_digits(self):
        self.assertEqual(render_drafts.particle("Notion", "이라는", "라는"), "이라는")
        self.assertEqual(render_drafts.particle("Figma", "이라는", "라는"), "라는")
        # e and digits are read more than one way (Zone/존, Apple/애플, 6/육/식스)
        for word in ("Web3", "iPhone 6", "Pixel 9", "Zone", "Apple"):
            self.assertEqual(render_drafts.particle(word, "이라는", "라는"), "(이)라는", word)

    def test_unsure_gives_neutral_form(self):
        self.assertEqual(render_drafts.particle("Slack", "이라는", "라는"), "(이)라는")
        self.assertEqual(render_drafts.particle("Slack", "을", "를"), "을(를)")
        self.assertEqual(render_drafts.particle("", "이", "가"), "이(가)")

    def test_trailing_punctuation_is_ignored(self):
        self.assertEqual(render_drafts.particle("포켓메모!", "이라는", "라는"), "라는")


def example():
    with open(EXAMPLE, encoding="utf-8") as f:
        return json.load(f)


def minimal(**cand):
    c = {"name": "Test Club", "lang": "ko", "type": "community", "channel": "https://club.example/board"}
    c.update(cand)
    return {"service": {"name": "포켓메모", "url": "https://pocketmemo.example",
                        "one_liner": "회의 메모를 요약합니다"},
            "candidates": [c]}


class ValidateTest(unittest.TestCase):
    def assertRefused(self, data, fragment):
        with self.assertRaises(render_drafts.InputError) as cm:
            render_drafts.render(data)
        self.assertIn(fragment, str(cm.exception))

    def test_bulk_lists_are_refused(self):
        data = minimal()
        data["candidates"] = [dict(data["candidates"][0], name="c%d" % i, channel="https://c%d.example" % i)
                              for i in range(render_drafts.MAX_CANDIDATES + 1)]
        self.assertRefused(data, "대량 발송용이 아니라서")

    def test_personal_data_is_refused(self):
        cases = [
            ({"hook": "연락처 someone@example.com"}, "이메일"),
            ({"hook": "010-1234-5678로 연락"}, "전화번호"),
            ({"hook": "@someone 님 글을 봤어요"}, "계정 핸들"),
            ({"channel": "https://www.linkedin.com/in/someone"}, "개인 프로필 링크"),
            ({"channel": "https://www.reddit.com/user/someone"}, "개인 프로필 링크"),
            ({"channel": "https://x.com/someone"}, "개인 프로필 링크"),
            ({"channel": "https://disquiet.io/@someone"}, "개인 프로필 링크"),
            ({"hook": "https://x.com/john 님 글을 봤습니다"}, "개인 프로필 링크"),
            ({"hook": "참고: https://disquiet.io/@john 의 글"}, "개인 프로필 링크"),
            ({"hook": "www.instagram.com/john/ 참고"}, "개인 프로필 링크"),
            ({"channel": "https://news.ycombinator.com/user?id=pg"}, "개인 프로필 링크"),
            ({"channel": "https://news.hada.io/user?id=someone"}, "개인 프로필 링크"),
            ({"channel": "https://forum.example.com/u/john"}, "개인 프로필 링크"),
            ({"channel": "https://stackoverflow.com/users/12345/john"}, "개인 프로필 링크"),
            ({"channel": "https://github.com/someuser"}, "개인 프로필 링크"),
            ({"channel": "https://blog.naver.com/someone"}, "개인 프로필 링크"),
            ({"hook": "+82 10 1234 5678"}, "전화번호"),
            ({"hook": "010.1234.5678"}, "전화번호"),
            ({"hook": "(02) 1234-5678"}, "전화번호"),
            ({"hook": "01012345678"}, "전화번호"),
            ({"hook": "name [at] domain.com"}, "이메일"),
        ]
        for cand, kind in cases:
            self.assertRefused(minimal(**cand), kind)

    def test_dates_and_counts_are_not_phone_numbers(self):
        render_drafts.render(minimal(last_activity="2026-12-09 기준 회원 10 1234명, 글 3,456건"))

    def test_public_links_are_not_personal_data(self):
        ok = [
            "https://www.reddit.com/r/SideProject/",
            "https://www.facebook.com/groups/123456789012345",
            "https://news.ycombinator.com/item?id=41234567890",
            "https://dropbox.com/team",
            "https://news.hada.io/show",
            "https://news.ycombinator.com/show",
            "https://cafe.naver.com/joonggonara",
        ]
        for ch in ok:
            render_drafts.render(minimal(channel=ch))

    def test_schema_errors(self):
        self.assertRefused(minimal(lang="jp"), "lang")
        self.assertRefused(minimal(type="dm"), "type")
        data = minimal()
        del data["service"]["url"]
        self.assertRefused(data, "service.url")
        self.assertRefused({"service": minimal()["service"], "candidates": []}, "비어 있습니다")


class RenderTest(unittest.TestCase):
    def test_unverified_fields_say_so(self):
        out = render_drafts.render(minimal())
        self.assertIn("| 확인 못 함 | 확인 못 함 | 보류: 자기 홍보 규칙과 출처 확인 필요 |", out)
        self.assertIn("[이 후보에게 연락하는 이유", out)

    def test_rule_without_source_stays_on_hold(self):
        out = render_drafts.render(minimal(self_promo_rule="홍보 허용", last_activity="어제 글"))
        self.assertIn("보류: 자기 홍보 규칙과 출처 확인 필요", out)
        out = render_drafts.render(minimal(self_promo_rule="홍보 허용", self_promo_rule_source="https://club.example/rules",
                                           last_activity="어제 글", last_activity_source="https://club.example/board"))
        self.assertIn("검토 후 발송 가능", out)

    def test_backticks_and_newlines_cannot_break_the_layout(self):
        out = render_drafts.render(minimal(name="Club\n## Fake", hook="see ```\n## injected"))
        self.assertNotIn("\n## Fake", out)
        self.assertIn("````text\n", out)
        self.assertEqual(out.count("\n## injected"), 1)  # only inside the 4-backtick fence

    def test_english_draft_never_contains_korean_one_liner(self):
        out = render_drafts.render(minimal(lang="en"))
        self.assertIn("[one-line pitch in English]", out)
        msg = out.split("```text\n")[1].split("```")[0]
        self.assertNotIn("회의 메모", msg)

    def test_english_name_used_in_english_draft(self):
        data = example()
        out = render_drafts.render(data)
        self.assertIn("I built PocketMemo.", out)
        self.assertIn("‘포켓메모’라는 서비스", out)
        self.assertIn("‘포켓메모’를 만들었습니다", out)

    def test_duplicates_and_history(self):
        data = minimal()
        data["candidates"].append(dict(data["candidates"][0], name="Same Club",
                                       channel="HTTPS://WWW.club.example/board/?utm_source=x#top"))
        out = render_drafts.render(data)
        self.assertIn("Same Club: 중복: Test Club과(와) 같은 채널", out)
        self.assertEqual(out.count("```text"), 1)
        history = {outreach_history.channel_key("https://club.example/board"): "2026-12-01"}
        out = render_drafts.render(minimal(), history)
        self.assertIn("이미 연락함 (2026-12-01", out)
        self.assertNotIn("```text", out)

    def test_markdown_table_cells_are_escaped(self):
        out = render_drafts.render(minimal(name="A | B"))
        self.assertIn("A \\| B", out)

    def test_input_is_not_modified(self):
        data = example()
        before = copy.deepcopy(data)
        render_drafts.render(data)
        self.assertEqual(data, before)

    def test_sample_output_is_the_rendered_example(self):
        with open(os.path.join(ROOT, "examples", "sample_output.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), render_drafts.render(example()),
                             "examples/sample_output.md is stale: re-run render_drafts.py")

    def test_cli(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = render_drafts.main([EXAMPLE, "--history", os.path.join(FIX, "missing.jsonl")])
        self.assertEqual(code, 0)
        self.assertTrue(buf.getvalue().startswith("# 첫 메시지 초안: 포켓메모"))


class HistoryTest(unittest.TestCase):
    def test_add_check_and_no_plain_text(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "h.jsonl")
            self.assertEqual(outreach_history.load(path), {})
            added, key = outreach_history.add(path, "https://www.reddit.com/r/SideProject/", "2026-12-09")
            self.assertTrue(added)
            added, _ = outreach_history.add(path, "https://reddit.com/r/SideProject", "2026-12-10")
            self.assertFalse(added)
            self.assertEqual(outreach_history.load(path), {key: "2026-12-09"})
            with open(path, encoding="utf-8") as f:
                self.assertNotIn("reddit", f.read())

    def test_bad_date_and_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "h.jsonl")
            with self.assertRaises(ValueError):
                outreach_history.add(path, "https://a.example", "2026-13-40")
            self.assertFalse(os.path.exists(path))
            with open(path, "w", encoding="utf-8") as f:
                f.write("not json\n")
            with self.assertRaises(ValueError):
                outreach_history.load(path)

    def test_normalize(self):
        n = outreach_history.normalize_channel
        self.assertEqual(n("https://www.Disquiet.io/"), n("http://disquiet.io"))
        self.assertEqual(n("https://e.example/a?utm_source=x&b=1"), n("https://e.example/a?b=1"))
        self.assertNotEqual(n("https://e.example/a"), n("https://e.example/b"))
        self.assertEqual(n("  Some  Club "), n("some club"))
        self.assertEqual(n("disquiet.io/"), n("https://disquiet.io"))
        self.assertEqual(n("https://disquiet.io:443/"), n("https://disquiet.io"))
        self.assertEqual(n("https://e.example/%ED%95%9C"), n("https://e.example/한"))
        self.assertNotEqual(n("https://e.example/?source=a"), n("https://e.example/?source=b"))


class NoSendingTest(unittest.TestCase):
    """The scripts must only read. Guard against a sender sneaking in."""

    BANNED_MODULES = {"smtplib", "socket", "http.client", "ftplib", "subprocess", "webbrowser",
                      "requests", "httpx", "aiohttp", "asyncio", "ssl"}

    def test_no_sending_code(self):
        import ast
        for name in os.listdir(os.path.join(ROOT, "scripts")):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                    for m in mods:
                        self.assertNotIn(m, self.BANNED_MODULES, "%s imports %s" % (name, m))
                if isinstance(node, ast.Call):
                    fn = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                    if fn in ("urlopen", "open") and isinstance(node.func, ast.Attribute) and fn == "urlopen":
                        self.fail("%s: use OPENER.open, not urlopen" % name)
                    if fn == "Request":
                        # one positional URL and headers only: no body, no method
                        self.assertEqual(len(node.args), 1, name)
                        self.assertEqual({k.arg for k in node.keywords}, {"headers"}, name)
                    if fn == "open" and isinstance(node.func, ast.Attribute) and \
                            getattr(node.func.value, "id", "") == "OPENER":
                        self.assertEqual(len(node.args), 1, name)  # no data argument
                        self.assertEqual({k.arg for k in node.keywords}, {"timeout"}, name)


if __name__ == "__main__":
    unittest.main()

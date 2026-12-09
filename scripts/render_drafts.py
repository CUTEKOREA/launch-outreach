#!/usr/bin/env python3
"""Turn a verified candidate list (JSON) into first-message drafts (Markdown).

It never sends anything. It refuses input that looks like bulk outreach
(more than MAX_CANDIDATES candidates) or that contains personal data
(e-mail addresses, phone numbers, personal profile links), drops duplicate
channels, and skips channels already recorded in the local history file.

Usage: python3 render_drafts.py candidates.json [--history outreach_history.jsonl] [-o drafts.md]
Standard library only, Python 3.8+.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outreach_history  # noqa: E402

__version__ = "0.2.0"

UNVERIFIED = "확인 못 함"
MAX_CANDIDATES = 10
LANGS = {"ko": "한국어권", "en": "영어권"}
TYPES = {"board": "소개 게시판", "community": "커뮤니티", "partner": "파트너"}

TEMPLATES = {
    ("ko", "board"): (
        "제목: {service} - {one_liner_title}\n"
        "\n"
        "{service_q}{eul} 만들었습니다. {one_liner}\n"
        "{hook}\n"
        "써 볼 수 있는 주소: {url}\n"
        "써 보시고 불편한 점이나 궁금한 점을 남겨 주시면 직접 답하겠습니다."
    ),
    ("en", "board"): (
        "Title: {service} - {one_liner_title}\n"
        "\n"
        "I built {service}. {one_liner}\n"
        "{hook}\n"
        "You can try it here: {url}\n"
        "I'd love feedback, and I'm around to answer questions in the thread."
    ),
    ("ko", "community"): (
        "안녕하세요, {name} 운영진께 여쭙습니다.\n"
        "{service_q}{ira} 서비스를 만들고 있습니다. {one_liner}\n"
        "{hook}\n"
        "이 커뮤니티에 소개 글을 올려도 괜찮을지, 올린다면 어느 게시판과 형식이 맞을지 알려 주시면 그대로 따르겠습니다.\n"
        "{url}\n"
        "바쁘시면 답하지 않으셔도 괜찮습니다. 감사합니다."
    ),
    ("ko", "partner"): (
        "안녕하세요, {name} 담당자님.\n"
        "{service_q}{ira} 서비스를 만들고 있습니다. {one_liner}\n"
        "{hook}\n"
        "함께 해 볼 만한 일이 있을지 15분 정도 이야기 나눌 수 있을까요?\n"
        "{url}\n"
        "관심이 없으시면 답하지 않으셔도 괜찮습니다. 감사합니다."
    ),
    ("en", "community"): (
        "Hi {name} moderators,\n"
        "I'm building {service}. {one_liner}\n"
        "{hook}\n"
        "Would it be okay to share it here? If so, which thread or format should I use? I'll follow whatever you prefer.\n"
        "{url}\n"
        "No need to reply if it's not a fit. Thanks!"
    ),
    ("en", "partner"): (
        "Hi {name} team,\n"
        "I'm building {service}. {one_liner}\n"
        "{hook}\n"
        "Would you be open to a 15-minute call to see if there's something we could do together?\n"
        "{url}\n"
        "No need to reply if it's not a fit. Thanks!"
    ),
}

CHECKLIST = [
    "이 채널의 자기 홍보·DM 규칙을 직접 읽었고, 이 메시지가 그 규칙을 지킨다",
    "[...]로 표시된 빈칸과 「확인 못 함」이 메시지에 남아 있지 않다",
    "후보의 최근 글이나 활동을 직접 보고 연결 이유(hook)를 내 말로 고쳤다",
    "이 채널에는 처음 보낸다 (이력 파일 확인)",
    "개인정보·비공개 정보가 없다",
    "보낸 뒤 `outreach_history.py add`로 기록한다",
]

EMAIL = re.compile(r"[\w.+-]+\s*(?:@|[\[(]\s*at\s*[\])])\s*[\w-]+\.[\w.-]+", re.I)
# Phone numbers are matched after separators between digits are removed, so
# "010.1234.5678", "(02) 1234-5678" and "+82 10 1234 5678" all count.
PHONE = re.compile(r"(?<!\d)(?:(?:\+?82|0)(?:1[016789]|2|[3-6][1-5])\d{7,8}|\+\d{10,14})(?!\d)")
DIGIT_GAP = re.compile(r"(?<=\d)[\s.\-()]+(?=\d)|\((?=0\d)")
HANDLE = re.compile(r"(?<![\w/@.])@[A-Za-z0-9_.]{2,}")
URL = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:/\S*)?", re.I)
# Checked against each link on its own, wherever it appears in the text.
PROFILE_URL = re.compile(
    r"^(?:https?://)?(?:[\w-]+\.)*(?:"
    r"linkedin\.com/in/|reddit\.com/u(?:ser)?/|"
    r"(?:x|twitter|instagram|threads\.net|tiktok|github|dev\.to|medium)\.?(?:com)?/@?[^/?#\s]+/?(?:[?#].*)?$|"
    r"facebook\.com/(?!groups/|pages/)[^/?#\s]+/?$|"
    r"(?:blog|m\.blog)\.naver\.com/[^/?#\s]+/?$|"
    r"[^/\s]+/(?:\S*/)?@[^/\s]+|"
    r"[^/\s]+/(?:\S*/)?(?:u|users?|profile|members?)/[^/\s]+|"
    r"[^/\s]+/(?:\S*/)?user\?id=|[^/\s]+/\S*[?&](?:user|username|member|uid)=)",
    re.I)
HANGUL = re.compile(r"[가-힣]")

# Final-consonant guess for the last Latin letter as Koreans read loanwords:
# Notion -> 노션 (n: 받침), Figma -> 피그마 (a: none). Other letters are ambiguous
# (Slack -> 슬랙 but Hookcheck -> 훅체크; Zone -> 존 but Apple -> 애플), and digits
# can be read in Korean or English (6: 육/식스), so those get the neutral "(이)라는".
LATIN_BATCHIM = {"l": True, "m": True, "n": True,
                 "a": False, "i": False, "o": False, "u": False,
                 "y": False, "r": False, "w": False}


class InputError(ValueError):
    pass


def has_batchim(word):
    """True/False if the word's last sound has a final consonant, None if unsure."""
    for ch in reversed(word or ""):
        if "\uac00" <= ch <= "\ud7a3":
            return (ord(ch) - 0xAC00) % 28 != 0
        if ch.isdigit():
            return None
        if ch.isalpha():
            return LATIN_BATCHIM.get(ch.lower())
    return None


def particle(word, with_batchim, without_batchim):
    """Pick a Korean particle for `word`: 이라는/라는, 을/를, 이/가 ..."""
    b = has_batchim(word)
    if b is None:
        return "(%s)%s" % (with_batchim[:-len(without_batchim)] or with_batchim, without_batchim) \
            if with_batchim.endswith(without_batchim) else "%s(%s)" % (with_batchim, without_batchim)
    return with_batchim if b else without_batchim


def known(value):
    return isinstance(value, str) and value.strip() and value.strip() != UNVERIFIED


def field(d, key):
    v = d.get(key)
    return v.strip() if known(v) else UNVERIFIED


def localized(value, lang):
    """A service text given either as {"ko": .., "en": ..} or as one string."""
    if isinstance(value, dict):
        value = value.get(lang)
    if not known(value):
        return None
    value = value.strip()
    if lang == "en" and HANGUL.search(value):
        return None  # a Korean one-liner inside an English message is worse than a blank
    return value


def service_name(svc, lang):
    """Service name in `lang`; a dict without that language falls back to any name given."""
    name = svc.get("name")
    if isinstance(name, dict):
        name = name.get(lang) or next((v for v in name.values() if known(v)), None)
    return name.strip() if known(name) else None


def sentence(text):
    return text if text[-1:] in ".!?。" else text + "."


def scan_personal_data(data):
    """Return (path, kind) pairs for values that look like personal data."""
    hits = []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, "%s.%s" % (path, k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, "%s[%d]" % (path, i))
        elif isinstance(node, str):
            links = URL.findall(node)
            text = URL.sub(" ", node)  # long numeric IDs inside links are not phone numbers
            if EMAIL.search(node):
                hits.append((path, "이메일"))
            if PHONE.search(DIGIT_GAP.sub("", text)):
                hits.append((path, "전화번호"))
            if HANDLE.search(text):
                hits.append((path, "계정 핸들"))
            if any(PROFILE_URL.search(link) for link in links):
                hits.append((path, "개인 프로필 링크"))

    walk(data, "$")
    return hits


def validate(data):
    if not isinstance(data, dict):
        raise InputError("최상위는 JSON 객체여야 합니다")
    svc = data.get("service")
    if not isinstance(svc, dict) or not service_name(svc, "ko") or not known(svc.get("url")):
        raise InputError("service.name과 service.url이 필요합니다")
    cands = data.get("candidates")
    if not isinstance(cands, list) or not cands:
        raise InputError("candidates 목록이 비어 있습니다")
    if len(cands) > MAX_CANDIDATES:
        raise InputError("후보가 %d개입니다. 이 도구는 대량 발송용이 아니라서 %d개까지만 받습니다. "
                         "확인이 끝난 후보만 남기세요." % (len(cands), MAX_CANDIDATES))
    for i, c in enumerate(cands):
        if not isinstance(c, dict) or not known(c.get("name")):
            raise InputError("candidates[%d]: name이 필요합니다" % i)
        if c.get("lang", "ko") not in LANGS:
            raise InputError("candidates[%d]: lang은 ko 또는 en입니다" % i)
        if c.get("type", "community") not in TYPES:
            raise InputError("candidates[%d]: type은 board, community, partner 중 하나입니다" % i)
    hits = scan_personal_data(data)
    if hits:
        where = ", ".join("%s(%s)" % h for h in hits[:5])
        raise InputError("개인정보로 보이는 값이 있어 멈춥니다: %s. 이름·연락처·계정은 파일에 쓰지 말고, "
                         "커뮤니티나 조직의 공개 페이지 주소만 넣으세요. 단체의 SNS 계정도 막히니 공식 웹사이트 주소를 쓰세요." % where)


def dedupe(cands, history):
    keep, dropped, seen = [], [], {}
    for c in cands:
        ch = c.get("channel")
        key_src = ch if known(ch) else c.get("name")
        norm = outreach_history.normalize_channel(key_src)
        hkey = outreach_history.channel_key(key_src)
        if norm in seen:
            dropped.append((c, "중복: %s%s 같은 채널" % (seen[norm], particle(seen[norm], "과", "와"))))
        elif hkey in history:
            dropped.append((c, "이미 연락함 (%s, 이력 파일)" % (history[hkey] or "날짜 없음")))
        else:
            seen[norm] = c["name"]
            keep.append(c)
    return keep, dropped


def status(c):
    if not (known(c.get("self_promo_rule")) and known(c.get("self_promo_rule_source"))):
        return "보류: 자기 홍보 규칙과 출처 확인 필요"
    if not (known(c.get("last_activity")) and known(c.get("last_activity_source"))):
        return "보류: 최근 활동과 출처 확인 필요"
    return "검토 후 발송 가능"


def draft(svc, c):
    lang = c.get("lang", "ko")
    kind = c.get("type", "community")
    name = one_line(c["name"])
    service = service_name(svc, lang)
    one = localized(svc.get("one_liner"), lang)
    hook = c.get("hook") if known(c.get("hook")) else None
    if lang == "ko":
        blank_one, blank_hook = "[한 줄 소개]", "[이 후보에게 연락하는 이유: 최근 글이나 활동을 보고 직접 쓰기]"
    else:
        blank_one, blank_hook = "[one-line pitch in English]", "[why you are reaching out: write it after reading their recent posts]"
    return TEMPLATES[(lang, kind)].format(
        name=name,
        service=service,
        service_q="‘%s’" % service,
        ira=particle(service, "이라는", "라는"),
        eul=particle(service, "을", "를"),
        one_liner=sentence(one) if one else blank_one,
        one_liner_title=one.rstrip(".!?。") if one else blank_one,
        hook=sentence(hook.strip()) if hook else blank_hook,
        url=svc["url"].strip(),
    )


def fence(text):
    """A code fence longer than any backtick run inside the draft."""
    runs = re.findall(r"`+", text)
    return "`" * max(3, max((len(r) for r in runs), default=0) + 1)


def one_line(text):
    return re.sub(r"\s+", " ", text).strip()


def cell(text):
    return text.replace("|", "\\|").replace("\n", " ")


def render(data, history=None):
    validate(data)
    svc = data["service"]
    keep, dropped = dedupe(data["candidates"], history or {})
    out = [
        "# 첫 메시지 초안: %s" % service_name(svc, "ko"),
        "",
        "> 이 파일은 초안입니다. 아무것도 발송하지 않았습니다. 각 채널의 규칙을 직접 확인하고, "
        "아래 확인 목록을 모두 채운 뒤 사람이 직접 보내세요.",
        "",
    ]
    if known(data.get("_note")):
        out += ["> 참고: %s" % data["_note"].strip(), ""]
    out += [
        "## 서비스",
        "",
        "- 이름: %s" % " / ".join(dict.fromkeys(n for n in (service_name(svc, "ko"), service_name(svc, "en")) if n)),
        "- 주소: %s" % svc["url"].strip(),
        "- 한 줄 소개(ko): %s" % (localized(svc.get("one_liner"), "ko") or UNVERIFIED),
        "- 한 줄 소개(en): %s" % (localized(svc.get("one_liner"), "en") or UNVERIFIED),
        "- 대상 고객: %s" % field(svc, "audience"),
        "- 후보 확인일: %s" % field(data, "checked_at"),
        "",
        "## 후보",
        "",
        "| # | 구분 | 이름 | 유형 | 채널 | 자기 홍보 규칙 | 최근 활동 | 상태 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    order = sorted(keep, key=lambda c: (c.get("lang", "ko") != "ko",))  # Korean first, stable
    for i, c in enumerate(order, 1):
        out.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
            i, LANGS[c.get("lang", "ko")], cell(c["name"]), TYPES[c.get("type", "community")],
            cell(field(c, "channel")), cell(field(c, "self_promo_rule")),
            cell(field(c, "last_activity")), status(c)))
    for i, c in enumerate(order, 1):
        msg = draft(svc, c)
        out += [
            "",
            "## %d. %s (%s · %s)" % (i, one_line(c["name"]), LANGS[c.get("lang", "ko")],
                                    TYPES[c.get("type", "community")]),
            "",
            "- 채널: %s" % field(c, "channel"),
            "- 자기 홍보 규칙: %s" % field(c, "self_promo_rule"),
            "- 규칙 출처: %s" % field(c, "self_promo_rule_source"),
            "- 최근 활동: %s" % field(c, "last_activity"),
            "- 활동 출처: %s" % field(c, "last_activity_source"),
            "- 상태: **%s**" % status(c),
            "",
            fence(msg) + "text",
            msg,
            fence(msg),
            "",
            "발송 전 확인:",
            "",
        ]
        out += ["- [ ] %s" % item for item in CHECKLIST]
    if dropped:
        out += ["", "## 초안을 만들지 않은 후보", ""]
        out += ["- %s: %s" % (one_line(c["name"]), why) for c, why in dropped]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="후보 JSON으로 첫 메시지 초안을 만듭니다 (발송하지 않음).")
    ap.add_argument("candidates")
    ap.add_argument("--history", default=outreach_history.DEFAULT_FILE,
                    help="연락 이력 파일 (기본: %(default)s, 없으면 빈 이력)")
    ap.add_argument("-o", "--output", help="Markdown 파일로 저장 (기본: 표준 출력)")
    ap.add_argument("--version", action="version", version="render_drafts %s" % __version__)
    args = ap.parse_args(argv)
    try:
        with open(args.candidates, encoding="utf-8") as f:
            data = json.load(f)
        text = render(data, outreach_history.load(args.history))
    except (OSError, ValueError) as e:  # InputError and JSON errors are ValueError
        print("오류: %s" % e, file=sys.stderr)
        return 2
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

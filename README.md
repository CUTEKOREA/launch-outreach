![launch-outreach — Find where your first users are. Draft the first message. Send nothing.](assets/banner.jpg)

[![tests](https://github.com/CUTEKOREA/launch-outreach/actions/workflows/test.yml/badge.svg)](https://github.com/CUTEKOREA/launch-outreach/actions/workflows/test.yml) ![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue) ![dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen) [![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

**English** · [한국어 안내](README.ko.md)

**You shipped something. Where do the first users and partners hang out, and what do you say to them?** Give your coding agent a service URL, a one-line pitch and the audience. It reads your page, looks for Korean and English communities and partner types, checks each one's self-promotion rules and recent activity on their own pages, and writes a first message per channel in that channel's language.

**It sends nothing.** The output is a Markdown file of drafts, each with a pre-send checklist. A person reads the rules and posts.

![Three steps: read the service page, check each community's rules, draft with a pre-send checklist](assets/demo.png)

Example output: [`examples/sample_output.md`](examples/sample_output.md), rendered unedited from [`examples/candidates.json`](examples/candidates.json) (a made-up service, "PocketMemo", and four real communities checked on 2026-12-09).

## Install as an agent skill

Python 3.8+ and nothing else. No packages, no API keys.

```bash
git clone https://github.com/CUTEKOREA/launch-outreach.git ~/.claude/skills/launch-outreach
```

Then ask Claude Code something like *"Where should I find the first users for https://example.com? Use launch-outreach."* It follows [`SKILL.md`](SKILL.md). For Codex, Cursor or another agent, hand it `SKILL.md` as the instructions.

## What it refuses to do

| Risk | Guard |
|---|---|
| Sending on your behalf | There is no sending or posting code. A test fails if `smtplib`, a POST request or similar appears |
| Mass outreach | More than 10 candidates and no drafts are made |
| Two messages to one place | The same channel written differently (`www`, trailing `/`, `utm_`…) is kept once; channels you log as sent are skipped next time |
| Personal data | Emails (also `[at]` forms), phone numbers, `@handles` and personal profile links (LinkedIn `/in/`, Reddit `/u/`, HN `user?id=`, X, Instagram, GitHub accounts…) anywhere in the input stop the run. The history file stores only a SHA-256 of the channel URL and a date |
| Made-up facts | Rules and recent activity carry a source URL or say `확인 못 함` ("not verified"). A candidate without a checked rule is marked on hold |
| Getting around bot blocks | A 403 ends as `확인 못 함`. The browser User-Agent retry runs once, only with `--browser-ua-retry`, meant for your own page |
| Reading local files | Only `http(s)` URLs; `file://` and others are refused |

## Scripts

**`scripts/read_page.py`** reads the service page:

```bash
python3 scripts/read_page.py "https://example.com"
```

Title, meta / Open Graph / Twitter descriptions, JSON-LD name, description and keywords, `h1`/`h2`, and the first 1,500 characters of text, as JSON. When a JavaScript-rendered page has under 200 characters of text, `reason` says so and the page paths from `/sitemap.xml` are added (`--sitemap` to always read it). An unreadable page gives `"ok": false`, `확인 못 함: <reason>` and exit code 1.

**`scripts/render_drafts.py`** turns checked candidates into drafts:

```bash
python3 scripts/render_drafts.py examples/candidates.json -o drafts.md
```

The draft depends on the candidate type: `board` (Show HN, GeekNews Show) gets a post, `community` gets a note asking the moderators whether sharing is okay, `partner` gets a short request for a call. Korean particles follow the last sound of the service name (`‘포켓메모’라는`, `‘노션’이라는`); when a Latin name's sound can't be judged it stays `(이)라는` for a person to fix. Input format: [`SKILL.md`](SKILL.md#4-candidatesjson-쓰기). Rejected input exits with 2.

**`scripts/outreach_history.py`** logs channels you have posted to:

```bash
python3 scripts/outreach_history.py add   "https://news.hada.io/show"   # after you posted
python3 scripts/outreach_history.py check "https://news.hada.io/show"
```

## Tests

```bash
python3 -m unittest discover -s tests
```

Offline. HTML fixtures (a static page, a JavaScript-rendered page, a sitemap) cover the parser, and CI checks that `examples/sample_output.md` still matches a fresh render of `candidates.json`. CI runs Python 3.8 to 3.13.

## Background and limits

- **The demand evidence is thin.** The idea rests on two Korean Disquiet posts: one about getting replies after cold-emailing ten companies, one asking how people who build services with AI find users. Both had zero comments. Product Hunt was behind a CAPTCHA, so similar demand there was not checked.
- **Similar tools exist.** Rankhog (listed on BetaList) finds Reddit threads and drafts replies. This skill differs only in covering Korean communities, working in Korean and English side by side, and never posting.
- **Finding communities depends on your agent's web search and browsing.** The scripts here do not search. Places behind a login (Naver cafés, Discord, KakaoTalk open chats) and places that block bots (Reddit rule pages answered this tool with 403) stay `확인 못 함`.
- **Rules and activity change.** The example's were checked on 2026-12-09. Check again before you post.
- **Read the community's terms first.** Disquiet's terms, for example, forbid sales or advertising without the company's consent and automated collection. Do not use this to crawl communities.
- **Drafts are a starting point.** They come from templates and can read stiffly. The hook is meant to be rewritten after you read the channel's recent posts.

## License

[MIT](LICENSE)

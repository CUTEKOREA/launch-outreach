![launch-outreach — Find where your first users are. Draft the first message. Send nothing.](assets/banner.jpg)

[![tests](https://github.com/CUTEKOREA/launch-outreach/actions/workflows/test.yml/badge.svg)](https://github.com/CUTEKOREA/launch-outreach/actions/workflows/test.yml) ![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue) ![dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen) [![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

[English](README.md) · **한국어**

# launch-outreach: 첫 사용자·파트너 찾기

서비스 URL, 한 줄 소개, 대상 고객을 넣으면 Claude Code·Codex 같은 에이전트가 다음을 정리합니다.

1. 서비스 페이지를 읽어 핵심 키워드와 제공 가치를 뽑습니다.
2. 첫 사용자나 협업 파트너를 만날 커뮤니티와 파트너 유형을 **한국어권·영어권**으로 나눠 찾습니다. 실제로 열어 본 페이지에서 확인한 것만 넣고, 확인하지 못한 칸은 `확인 못 함`으로 둡니다.
3. 후보마다 그 언어로 첫 메시지 초안과 발송 전 확인 목록을 씁니다.

**아무것도 보내지 않습니다.** 결과는 초안 파일뿐이고, 발송은 사람이 각 커뮤니티 규칙을 읽은 뒤 직접 합니다.

![세 단계: 서비스 페이지 읽기 → 커뮤니티 규칙 확인 → 초안과 발송 전 확인 목록](assets/demo.png)

결과 예시: [`examples/sample_output.md`](examples/sample_output.md) (가상 서비스 「포켓메모」, 실제 커뮤니티 4곳. [`examples/candidates.json`](examples/candidates.json)을 스크립트로 렌더링한 그대로입니다)

## 안전장치

| 막는 것 | 방법 |
|---|---|
| 자동 발송 | 발송·게시 코드가 없습니다. 테스트가 `smtplib`, POST 요청 등이 들어오면 실패합니다 |
| 대량 발송 | 후보가 10곳을 넘으면 초안을 만들지 않습니다 |
| 같은 곳에 두 번 | 주소 표기가 달라도(`www`, 끝 `/`, `utm_` 등) 같은 채널은 하나만 남깁니다. 보낸 채널을 로컬 이력에 기록하면 다음엔 건너뜁니다 |
| 개인정보 | 이메일(`[at]` 표기 포함), 전화번호(`+82`·점·괄호 표기 포함), `@핸들`, 개인 프로필 링크(LinkedIn `/in/`, Reddit·포럼 `/u/`·`/users/`, HN·GeekNews `user?id=`, X·Instagram·GitHub 계정, 네이버 블로그 등)가 입력 어디에든 있으면 멈춥니다. 단체의 SNS 계정도 막히므로 공식 웹사이트 주소를 쓰세요. 이력 파일에는 채널 주소의 SHA-256 해시와 날짜만 씁니다 |
| 지어낸 정보 | 규칙·최근 활동은 출처 URL과 함께 적고, 없으면 `확인 못 함`. 규칙이나 그 출처가 빠진 후보는 `보류`로 표시됩니다 |
| 봇 차단 우회 | 403이면 `확인 못 함`으로 끝냅니다. 브라우저 User-Agent 재시도는 `--browser-ua-retry`를 줄 때만, 한 번만 합니다(내 서비스 페이지용) |
| 로컬 파일 읽기 | `http(s)` 주소만 읽습니다. `file://` 등은 거부합니다 |

## 설치

Python 3.8 이상만 있으면 됩니다. 설치할 패키지가 없습니다.

```bash
git clone https://github.com/CUTEKOREA/launch-outreach.git ~/.claude/skills/launch-outreach
```

Claude Code에서 「이 서비스 첫 사용자 어디서 찾지?」처럼 물으면 [`SKILL.md`](SKILL.md) 절차대로 움직입니다. 다른 에이전트에서는 `SKILL.md`를 지침으로 넘기면 됩니다.

## 스크립트

### `scripts/read_page.py`: 서비스 페이지 읽기

```bash
python3 scripts/read_page.py "https://example.com"
```

제목, 메타·Open Graph·Twitter 설명, JSON-LD의 이름·설명·키워드, `h1`/`h2`, 본문 앞 1,500자를 JSON으로 냅니다. 자바스크립트로 그리는 페이지라 본문이 200자 미만이면 그 사실을 `reason`에 적고 `/sitemap.xml`의 페이지 주소를 함께 냅니다(`--sitemap`으로 항상 읽기). 읽지 못하면 `"ok": false`와 `확인 못 함: <이유>`, 종료 코드 1입니다.

### `scripts/render_drafts.py`: 초안 만들기

```bash
python3 scripts/render_drafts.py examples/candidates.json -o drafts.md
```

후보 유형별로 초안 형태가 다릅니다. `board`(Show HN 같은 소개 게시판)는 게시글, `community`는 운영진에게 올려도 되는지 묻는 메시지, `partner`는 조직 담당자에게 보내는 짧은 제안입니다. 서비스 이름 뒤 한국어 조사는 끝소리에 맞춰 붙이고(`‘포켓메모’라는`, `‘노션’이라는`), 영문 이름 끝소리를 판단할 수 없으면 `(이)라는`으로 남깁니다. 입력 형식은 [`SKILL.md`](SKILL.md#4-candidatesjson-쓰기)에 있습니다. 입력을 거부하면 종료 코드 2입니다.

### `scripts/outreach_history.py`: 보낸 채널 기록

```bash
python3 scripts/outreach_history.py add   "https://news.hada.io/show"   # 직접 보낸 뒤에
python3 scripts/outreach_history.py check "https://news.hada.io/show"
```

`outreach_history.jsonl`(`.gitignore`에 포함)에 해시와 날짜만 남습니다. `render_drafts.py`는 이 파일을 읽어 기록된 채널의 초안을 만들지 않습니다.

## 테스트

```bash
python3 -m unittest discover -s tests
```

네트워크 없이 돕니다. HTML 픽스처(정적 페이지, 자바스크립트 렌더링 페이지, 사이트맵)로 파서를 확인하고, `examples/sample_output.md`가 `candidates.json`의 렌더링 결과와 같은지도 검사합니다.

## 배경과 한계

- **수요 근거가 약합니다.** 이 도구를 만든 근거는 디스콰이엇 글 두 건뿐입니다. 위비즈의 「콜드메일 10곳 회신 받고…」, 에구 커뮤니티의 「AI로 서비스를 만드는 사람은 많아졌는데, 사용하는 사람은 어떻게 찾고 계신가요?」입니다. 두 글 모두 댓글이 0개였습니다. Product Hunt는 CAPTCHA 때문에 읽지 못해 비슷한 수요를 확인하지 못했습니다.
- **비슷한 도구가 있습니다.** BetaList에 올라온 Rankhog는 레딧 글을 찾아 답변 초안을 써 줍니다. 이 스킬이 다른 점은 한국 커뮤니티를 포함하고 한·영을 같이 다룬다는 것, 그리고 발송·답글을 하지 않는다는 것뿐입니다.
- **커뮤니티 확인은 에이전트의 웹 검색·브라우징 능력에 달려 있습니다.** 이 저장소의 스크립트는 후보를 찾지 않습니다. 로그인해야 보이는 곳(네이버 카페, Discord, 오픈채팅)과 봇을 막는 곳(Reddit 규칙 페이지는 이 도구의 요청에 403)은 `확인 못 함`으로 남습니다.
- **규칙과 활동은 바뀝니다.** 예시의 규칙·활동은 2026-12-09에 확인한 것입니다. 보낼 때 다시 확인하세요.
- **커뮤니티 약관을 먼저 읽으세요.** 예를 들어 디스콰이엇 약관은 회사의 사전 동의 없는 영업·광고 활동과 자동화된 수집을 금지합니다. 이 도구로 커뮤니티를 크롤링하지 마세요.
- **초안은 출발점입니다.** 템플릿 문장이라 어색할 수 있습니다. 연결 이유(hook)는 상대의 최근 글을 직접 보고 고쳐 쓰는 것을 전제로 합니다.

## 라이선스

MIT

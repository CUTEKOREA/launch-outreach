---
name: launch-outreach
description: Find where a new product's first users and partners gather, in Korean and English communities, and draft first messages without sending anything. Reads the service page, lists communities and partner types whose existence, recent activity and self-promotion rules were checked on their own pages, and renders Korean/English drafts with a pre-send checklist. Use when someone asks where to find first users, beta testers or launch partners, where to post a new service, or for outreach/cold message drafts for a launch.
---

# 첫 사용자·파트너 찾기 (launch-outreach)

서비스 URL, 한 줄 소개, 대상 고객을 받아 ① 서비스 요약 ② 확인된 커뮤니티·파트너 후보 ③ 후보별 첫 메시지 초안과 발송 전 확인 목록을 만든다.

## 절대 규칙

1. **보내지 않는다.** 메시지·댓글·글을 보내거나 올리지 않는다. 가입·로그인·양식 제출도 하지 않는다. 결과물은 초안 파일뿐이다.
2. **지어내지 않는다.** 직접 열어 본 페이지에 있던 것만 쓴다. 열지 못했거나 찾지 못한 값은 `확인 못 함`이다. 검색 결과 요약문(snippet)만 본 것은 확인이 아니다.
3. **규칙 먼저.** 후보마다 자기 홍보 규칙을 그 커뮤니티의 규칙·가이드·약관 페이지에서 확인하고 출처 URL을 남긴다. 확인하지 못한 후보는 `보류`로 남고, 사용자에게 직접 확인하라고 말한다.
4. **대량 발송을 돕지 않는다.** 후보는 10곳까지다(스크립트가 거부한다). 같은 채널에 두 번 보내지 않는다. 사람 개인을 대상으로 한 목록을 만들지 않는다.
5. **개인정보를 파일에 쓰지 않는다.** 이름, 이메일, 전화번호, 계정 핸들, 개인 프로필 링크를 넣지 않는다. 커뮤니티나 조직의 공개 페이지 주소만 쓰고, 단체도 SNS 계정 대신 공식 웹사이트 주소를 쓴다. 스크립트가 이런 값을 보면 멈춘다.
6. **봇 차단을 뚫지 않는다.** 커뮤니티 페이지가 403·로그인·CAPTCHA로 막히면 `확인 못 함`으로 적고 사용자에게 브라우저로 직접 확인하라고 한다. `--browser-ua-retry`는 사용자 자신의 서비스 페이지에만 쓴다.

## 입력

| 항목 | 필수 | 비고 |
|---|---|---|
| 서비스 URL | 예 | 읽지 못해도 진행하되 요약은 사용자 입력만으로 쓴다 |
| 한 줄 소개 | 예 | 영어권 후보가 있으면 영어 한 줄 소개도 받는다. 없으면 초안에 빈칸으로 남는다 |
| 대상 고객 | 예 | 후보 검색의 기준 |

모자라면 한 번만 묻고, 답이 없으면 있는 것으로 진행하며 빠진 것을 결과에 적는다.

## 절차

### 1. 서비스 페이지 읽기

```bash
python3 <skill-dir>/scripts/read_page.py "<서비스 URL>"
```

- `ok: false`면 `reason`을 그대로 전하고, 요약은 사용자가 준 한 줄 소개로만 쓴다.
- `reason`에 「자바스크립트로 그리는 페이지」가 있으면 `title`, `description`, `json_ld`, `headings`, `sitemap.urls`(페이지 경로)만 근거로 쓴다. 본문을 추측하지 않는다.
- 자기 서비스가 CDN 때문에 403이면 `--browser-ua-retry`로 한 번 더 읽는다.

### 2. 서비스 요약

- 핵심 키워드 5~10개: 페이지에 실제로 나온 낱말 위주. 페이지에 없는 키워드를 넣었다면 「추가한 키워드」로 따로 표시한다.
- 제공 가치 3개 이내: 페이지 문장이나 사용자 입력에서 근거를 댈 수 있는 것만.

### 3. 후보 찾기 (한국어권·영어권)

후보는 세 유형이다.

| type | 뜻 | 초안 형태 |
|---|---|---|
| `board` | 직접 만든 것을 소개하는 공개 게시판 (예: Show HN, GeekNews Show) | 게시글 제목·본문 |
| `community` | 규칙상 홍보 여부가 불분명한 커뮤니티 | 운영진에게 올려도 되는지 묻는 메시지 |
| `partner` | 협업할 조직·서비스 유형 (회사 공개 페이지) | 담당자에게 짧은 통화를 청하는 메시지 |

검색 예시 (웹 검색 도구가 있을 때. 키워드는 2단계에서 뽑은 것):

- 한국어권: `"<키워드>" 커뮤니티`, `"<대상 고객>" 모임`, `Show GN <키워드>`, `site:disquiet.io <키워드>`
- 영어권: `"<keyword>" community`, `site:reddit.com/r "<keyword>"`, `"Show HN" <keyword>`, `<audience> slack OR discord community`

후보마다 다음을 **직접 열어서** 확인한다. 하나라도 못 하면 그 칸은 `확인 못 함`이다.

1. **실제 존재**: 채널 페이지를 연다. 못 열면 후보에서 빼거나 전 칸 `확인 못 함`으로 둔다.
2. **최근 활동**: 가장 최근 글·활동의 날짜를 페이지에서 읽고 `last_activity`에 날짜와 함께 쓴다(예: `2026-12-09 기준 3시간 전 글`). 출처 URL은 `last_activity_source`.
3. **자기 홍보 규칙**: 규칙·가이드·약관 페이지를 열어 홍보 관련 내용을 1~2문장으로 요약해 `self_promo_rule`에, 그 URL을 `self_promo_rule_source`에 쓴다. 원문을 길게 옮기지 않는다.
4. **연결 이유(hook)**: 후보의 언어로, 확인한 사실에만 기대어 쓴다. 보지 않은 글을 「읽었다」고 쓰지 않는다. 쓸 근거가 없으면 비워 둔다(초안에 빈칸이 남는다).

`read_page.py`로 규칙 페이지를 읽어도 되지만 커뮤니티를 훑어 수집(크롤링)하는 데 쓰지 않는다. 한 후보당 2~3쪽이면 충분하다. 네이버 카페·오픈채팅·Discord처럼 로그인해야 보이는 곳은 존재만 적고 나머지는 `확인 못 함`이다.

후보는 3~6곳을 권장하고 10곳을 넘기지 않는다. 한국어권과 영어권을 모두 찾되, 확인된 후보가 없는 쪽은 「확인된 후보 없음」이라고 쓴다.

### 4. candidates.json 쓰기

```json
{
  "checked_at": "YYYY-MM-DD",
  "service": {
    "name": {"ko": "포켓메모", "en": "PocketMemo"},
    "url": "https://...",
    "one_liner": {"ko": "한국어 한 줄 소개", "en": "English one-liner"},
    "audience": "대상 고객"
  },
  "candidates": [
    {"name": "GeekNews Show", "type": "board", "lang": "ko",
     "channel": "https://news.hada.io/show",
     "self_promo_rule": "1~2문장 요약 또는 확인 못 함", "self_promo_rule_source": "URL 또는 확인 못 함",
     "last_activity": "날짜가 들어간 관찰 또는 확인 못 함", "last_activity_source": "URL 또는 확인 못 함",
     "hook": "후보 언어로 쓴 연결 이유, 근거 없으면 빈 문자열"}
  ]
}
```

`name`과 `one_liner`는 문자열 하나로 줘도 된다. 영어 초안에 한글 한 줄 소개는 들어가지 않고 빈칸으로 남는다. 예시: [`examples/candidates.json`](examples/candidates.json).

### 5. 초안 만들기

```bash
python3 <skill-dir>/scripts/render_drafts.py candidates.json -o drafts.md
```

- 종료 코드 2는 입력 거부(개인정보, 후보 10곳 초과, 필수 칸 누락)다. 메시지를 읽고 입력을 고친다. 검사를 피하려고 값을 바꾸지 않는다.
- 같은 채널(주소 표기만 다른 것 포함)은 하나만 남는다. `outreach_history.jsonl`에 기록된 채널은 초안을 만들지 않는다.
- 한국어 조사는 서비스 이름 끝소리에 맞춰 붙는다(`‘포켓메모’라는`, `‘노션’이라는`). 영문 끝소리를 판단할 수 없으면 `(이)라는`으로 남으니 사람이 고친다.

### 6. 보고

사용자에게 다음을 준다.

1. 서비스 요약 (키워드, 제공 가치, 페이지를 못 읽었다면 그 이유)
2. 후보 표: 한국어권/영어권, 상태(`검토 후 발송 가능` / `보류`)
3. `drafts.md` 경로와 초안
4. 확인하지 못한 것 목록과, 사람이 브라우저로 직접 볼 곳
5. 안내 한 줄: 보낸 뒤에는 `python3 <skill-dir>/scripts/outreach_history.py add <채널 URL>`로 기록하면 다음 실행에서 그 채널을 건너뛴다

## 발송 전 확인 목록 (사람이 직접)

초안마다 붙는다.

- [ ] 이 채널의 자기 홍보·DM 규칙을 직접 읽었고, 이 메시지가 그 규칙을 지킨다
- [ ] `[...]`로 표시된 빈칸과 「확인 못 함」이 메시지에 남아 있지 않다
- [ ] 후보의 최근 글이나 활동을 직접 보고 연결 이유(hook)를 내 말로 고쳤다
- [ ] 이 채널에는 처음 보낸다 (이력 파일 확인)
- [ ] 개인정보·비공개 정보가 없다
- [ ] 보낸 뒤 `outreach_history.py add`로 기록한다

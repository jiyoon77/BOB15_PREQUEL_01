# ClaudeCodeChatParser

Claude Code가 남기는 대화 로그(JSONL)를 파싱해 타임스탬프·모델·토큰 사용량 등 메타데이터를
**CSV로 저장하는 포렌식 파서**입니다.

원본을 수정하지 않고 읽기 전용으로만 접근하며, 파싱 전후 SHA-256을 비교해 무결성을 검증합니다.
외부 의존성 없이 Python 표준 라이브러리만 사용합니다.

---

## 요구 사항

- Python 3.9 이상

## 설치

```bash
git clone https://github.com/<owner>/BOB15_PREQUEL_01.git
cd BOB15_PREQUEL_01
```

## 빠른 시작

```bash
python -m ClaudeCodeChatParser
```

`~/.claude`를 읽어 `./out/`에 CSV 5개를 생성합니다.

## 사용법

```bash
python -m ClaudeCodeChatParser [--root PATH] [--out DIR] [--preview-chars N] [--no-history] [--encoding ENC]
```

## 출력 CSV

| 파일 | 행 단위 | 주요 컬럼 |
|---|---|---|
| `messages.csv` | 대화 레코드 1건 | `timestamp_utc`, `actor`, `model`, `stop_reason`, `total_tokens`, `uuid`/`parent_uuid`, `is_sidechain`, `cwd`, `git_branch`, `version` |
| `tool_calls.csv` | 도구 호출 1건 | `tool_name`, `latency_ms`, `is_error`, `input_json`, `result_preview` |
| `sessions.csv` | 세션 1건 | `duration_sec`, `n_user_prompts`, `n_tool_calls`, `models`, `total_tokens` |
| `prompts.csv` | 사용자 입력 1건 | `history.jsonl` 기반 프롬프트 이력 |
| `sources.csv` | 원본 파일 1건 | `sha256_before`, `sha256_after`, `integrity_ok`, `record_count`, `parse_errors` |

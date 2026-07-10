# ClaudeCodeChatParser

Claude Code가 남기는 대화 로그(JSONL)를 파싱해 타임스탬프·모델·토큰 사용량 등 메타데이터를
**CSV로 저장하는 포렌식 파서**입니다.

원본을 수정하지 않고 읽기 전용으로만 접근하며, 파싱 전후 SHA-256을 비교해 무결성을 검증합니다.
외부 의존성 없이 Python 표준 라이브러리만 사용합니다.

> BoB 15기 디지털포렌식 트랙 사전과제 · `BOB15_PREQUEL_01`

---

## 요구 사항

- Python 3.9 이상
- 설치할 패키지 없음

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

```
[*] 수집 대상: C:\Users\jungj\.claude
[*] 파일 21개 발견, SHA-256 산출 완료
[+] out\messages.csv    (2779 rows)
[+] out\tool_calls.csv   (643 rows)
[+] out\sessions.csv      (20 rows)
[+] out\prompts.csv      (622 rows)
[+] out\sources.csv       (21 rows)
[*] 무결성 검증 통과 (파싱 전후 SHA-256 일치)
```

## 사용법

```bash
python -m ClaudeCodeChatParser [--root PATH] [--out DIR] [--preview-chars N] [--no-history] [--encoding ENC]
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--root PATH` | `$CLAUDE_CONFIG_DIR` 또는 `~/.claude` | 분석할 Claude 설정 디렉터리 |
| `--out DIR` | `out` | CSV 출력 디렉터리 |
| `--preview-chars N` | `200` | 본문 미리보기 길이. `0`이면 본문을 일절 기록하지 않음 |
| `--no-history` | — | `history.jsonl`을 수집 대상에서 제외 |
| `--encoding ENC` | `utf-8-sig` | CSV 인코딩 |
| `--version` | — | 버전 출력 |

### 예시

```bash
# 압수한 사본을 분석해 지정 폴더에 저장
python -m ClaudeCodeChatParser --root D:/evidence/.claude --out D:/analysis/case01

# 본문 없이 메타데이터만 추출 (타임라인·모델·토큰만 필요할 때)
python -m ClaudeCodeChatParser --preview-chars 0 --out ./data

# 프롬프트 이력 제외
python -m ClaudeCodeChatParser --no-history
```

### 종료 코드

| 코드 | 의미 |
|---|---|
| `0` | 정상 종료. 무결성 검증 통과 |
| `1` | JSONL 로그를 찾지 못함 |
| `2` | `--root` 경로가 없음 |
| `3` | 분석 중 원본 해시가 변경됨 (Claude Code 세션 실행 중일 가능성) |

## 출력 CSV

| 파일 | 행 단위 | 주요 컬럼 |
|---|---|---|
| `messages.csv` | 대화 레코드 1건 | `timestamp_utc`, `actor`, `model`, `stop_reason`, `total_tokens`, `uuid`/`parent_uuid`, `is_sidechain`, `cwd`, `git_branch`, `version` |
| `tool_calls.csv` | 도구 호출 1건 | `tool_name`, `latency_ms`, `is_error`, `input_json`, `result_preview` |
| `sessions.csv` | 세션 1건 | `duration_sec`, `n_user_prompts`, `n_tool_calls`, `models`, `total_tokens` |
| `prompts.csv` | 사용자 입력 1건 | `history.jsonl` 기반 프롬프트 이력 |
| `sources.csv` | 원본 파일 1건 | `sha256_before`, `sha256_after`, `integrity_ok`, `record_count`, `parse_errors` |

`sessions.csv`에서 관심 세션의 `session_id`를 고른 뒤 나머지 CSV를 그 값으로 필터링하면 빠릅니다.
`messages.uuid` ↔ `parent_uuid`로 대화 트리를 복원하고, `tool_calls.assistant_uuid`로 조인합니다.

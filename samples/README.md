# samples

`ClaudeCodeChatParser`의 동작을 재현할 수 있는 샘플 데이터와 파싱 산출물 묶음입니다.

## 구성

```
samples/
├─ input/
│  └─ projects/
│     └─ C--Users-jungj-Downloads/
│        └─ 5573fc4d-88e2-49e9-a0e2-971ac38aba48.jsonl   # 샘플 대화 로그(JSONL)
└─ output/
   ├─ messages.csv      # 대화 레코드 (28행)
   ├─ tool_calls.csv    # 도구 호출 (4행)
   ├─ sessions.csv      # 세션 요약 (1행)
   ├─ prompts.csv       # history 기반 프롬프트 (0행)
   └─ sources.csv       # 원본 파일 무결성 (SHA-256 일치, parse_errors=0)
```

## 재현 방법

레포 루트에서 다음을 실행하면 `output/`의 CSV가 동일하게 재생성됩니다.

```bash
python -m ClaudeCodeChatParser --root samples/input --out samples/output
```

`input/`은 파서가 기대하는 `<root>/projects/<project>/<session>.jsonl` 구조를
그대로 따르므로 `--root samples/input` 만 지정하면 됩니다.

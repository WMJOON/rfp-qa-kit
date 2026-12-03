# rfp-qa-kit

관리자 웹 서비스의 QA를 **RFP(요구사항) → 세부 정책 → 데이터·화면 → TC** 순서로 만드는 Agent Skill입니다(Claude Code, Codex 등).
정본은 RDF/OWL Turtle(TTL)이고, RFP·IA·접근권한·화면 요소·기능 TC·영향 TC·테스트 계정·브리핑은 모두 TTL에서 생성합니다.

## 들어 있는 것

- **새 QA 저장소 생성**: `scripts/init_qa_repo.py`가 서비스 코드·이름·네임스페이스를 받아 저장소를 만들고 첫 빌드까지 돌립니다.
- **검증**: SHACL 규칙과 위반 예시(selftest). 출처 RFP가 없는 정책은 경고로 표시합니다.
- **생성물**: 고정 폴더 구조(`test-case/<빌드>/` 결과 3종, `items/` 항목 7종)와 커밋 전 훅.
- **운영 규칙**: 브랜치 작업, 머지 때만 버전·태그, 변경 이유 기록(context-memory).
- **실행기 예시**: 브라우저 스모크 실행·화면 수집 예시(서비스마다 새로 만듭니다).

## 설치

```bash
cp -R skills/rfp-qa-kit ~/.claude/skills/
```

스킬 자체는 표준 라이브러리만 씁니다. 의존성(pyoxigraph, rdflib, pyshacl, playwright)은 새로 만드는 QA 저장소의 가상환경에 설치됩니다(`--venv`).

## 사용

```bash
python3 skills/rfp-qa-kit/scripts/init_qa_repo.py ./acme-qa --code ACME --name "애크미" \
  --ns https://example.com/acme/qa --repo-url https://github.com/<계정>/acme-qa --site-url https://admin.example.com --venv
cd acme-qa && source .venv/bin/activate
```

- `--venv`: 저장소 안에 `.venv`를 만들고 의존성을 설치해 그 Python으로 첫 빌드·점검을 돌립니다. 커밋 전 훅도 `.venv`가 있으면 그 Python을 씁니다.
- `--browser`: `--venv`와 함께 쓰면 TC 브라우저 실행용 Playwright Chromium까지 설치합니다.

자세한 절차는 [skills/rfp-qa-kit/SKILL.md](skills/rfp-qa-kit/SKILL.md)를 보세요.

## 라이선스

MIT

---
name: rfp-qa-kit
version: 0.2.0
description: 관리자 웹 서비스의 QA 저장소를 RFP(요구사항) → 세부 정책 → 데이터·화면 → TC 순서로 TTL 정본에서 만들고 운영하는 키트. 새 서비스 QA 저장소 생성(init_qa_repo.py), RFP·정책·사이트맵 abox 작성, SHACL 검증, RFP·IA·접근권한·화면 요소·기능/영향 TC·테스트 계정·브리핑 생성, 고정 폴더 구조와 커밋 전 훅, 브랜치·머지 시 버전 규칙, context-memory 기록을 다룬다. 사용자가 "QA 저장소 만들어", "이 서비스도 TC 뽑자", "RFP로 테스트 케이스", "rfp-qa-kit"라고 할 때 사용한다.
---

# rfp-qa-kit

정본은 TTL(abox)이고 csv·md 산출물은 모두 생성물이다.

## 1. 새 서비스 저장소 만들기

```bash
python3 ~/.claude/skills/rfp-qa-kit/scripts/init_qa_repo.py <대상 폴더> \
  --code ACME --name "애크미" \
  --ns https://example.com/acme/qa \
  --repo-url https://github.com/<계정>/acme-qa \
  --site-url https://admin.example.com
```

- `--venv`를 붙이면 저장소 안에 .venv를 만들고 requirements.txt를 설치해 그 Python으로 점검한다(시스템 Python을 건드리지 않는다). TC 브라우저 실행까지 쓸 거면 `--browser`도 붙여 Playwright Chromium을 설치한다. 이후 `source .venv/bin/activate`로 쓰고, 커밋 전 훅은 .venv가 있으면 자동으로 그 Python을 쓴다.
- 코드(code)·이름(name)·네임스페이스는 사용자에게 먼저 묻고 정한다(이름을 임의로 짓지 않는다).
- 시작용 abox(로그인 요구사항 1, 정책 1, 화면 2, 계정 종류 1, 테스트 계정 1)를 넣고 git init, 커밋 전 훅 연결, 검증·빌드·브리핑·구조 점검을 한 번 돌린다. 커밋은 하지 않는다.
- 이후 저장소의 README.md와 CLAUDE.md가 그 저장소의 운영 규칙이다. 작업 전에 읽는다.

## 2. 변경 순서 (필수)

1. **RFP**: model/version/requirements/ 의 req:REQ-NNN (대분류 t2:category1, 중분류 t2:category2, 소분류 rdfs:label)
2. **정책**: pol:POL-NNN-n. t2:refines로 출처 RFP를 단다(없으면 경고 "출처 없음 - 점검 필요"), t2:testedAs로 점검 계정 종류, 쓰기 정책은 t2:writes와 testSteps의 "되돌리기:"
3. **데이터·화면**: entity abox(do:, skos:scopeNote = 바뀌었을 때 확인 기준), sitemap abox(scr:, view:, ui:, 메뉴 묶음·순서·노출 화면 모드). 아직 없는 화면은 skos:editorialNote "개발 예정: ..."을 달면 TC가 "개발 예정"으로 분류돼 스모크에서 빠진다
4. **빌드**: `python3 script/validate.py && python3 script/build_qa.py && python3 script/brief.py`

새 클래스·속성·개체 이름은 후보를 사용자에게 묻고 정한다. 추정한 내용은 dcterms:source에 `[추정]`을 단다.

## 3. 점검 (변경 후 매번)

```bash
python3 script/validate.py            # SHACL(위반 0, 경고는 실패 아님)
python3 script/validate.py --selftest # 위반 예시가 모두 걸리는지
python3 script/check_structure.py     # directory.ttl 고정 구조
python3 script/check_repo_model.py
python3 script/memory.py check        # context-memory 기록
```

커밋 전 훅(.githooks/pre-commit)이 같은 점검을 돌린다.

## 4. 산출물 (고정 구조)

```
test-case/<빌드>/
├── 01_BRIEF  02_ACCOUNT  03_TEST-RESULT(실행일별)
└── items/ 01_RFP  02-1_SITEMAP(IA md)  02-2_ACCESS  02-3_ELEMENT
           03-1_POLICY(기능 TC)  03-2_IMPACT(md)  03-3_IMPACT-TC
```

구조 변경은 사용자 승인 후 directory.ttl부터 고친다.

## 5. 버전·커밋

- 브랜치에서 작업하고, 자동 커밋하지 않는다. 커밋·푸시·머지는 사용자가 요청할 때만.
- 브랜치 푸시에는 버전을 올리지 않는다. main 머지 때 버전을 확정하고 태그를 붙인다. 태그 없는 마지막 빌드는 build_qa.py가 덮어쓴다.
- 커밋·머지 전: context-memory 기록(`memory.py add`), `memory.py check`, 브리핑 재생성, 점검 전부.

## 6. 서비스마다 맞출 것

템플릿은 멀티 테넌트 관리자 화면 기준이라 아래는 서비스에 맞게 고친다.

- **접근권한 계층**: 기본은 서비스 운영자 / 워크플레이스 관리자 두 가지(멀티 테넌트). 계층이 다르면 tbox의 AccountRole 개체, shapes의 View 패턴(operator|brand…), build_qa.py의 ACCESS 열, CLAUDE.md 규칙을 함께 고친다.
- **IA 트리 문구**: build_qa.py의 사이트맵 md 머리(헤더·사이드바 설명)는 서비스 화면에 맞춘다.
- **TC 실행기**: 브라우저 스모크 실행은 서비스마다 다르다. references/example_run_tc.py(로그인·사이드바 수집·회사별 순회·결과 csv)와 references/example_sitemap.py(메뉴·화면 요소 수집)를 참고해 저장소의 script/run_tc.py를 만든다. directory.ttl에는 script/*.py가 이미 선언돼 있다.
- **실행 규칙**: 헤드 모드, 요청 사이 최소 7초(QA_INTERVAL), 전체 크롤링 금지, 읽기 전용(저장·삭제·적용은 사용자 승인 후). .env 값은 출력하지 않고 키 존재만 확인한다. 긴 브라우저 실행은 사용자 확인 후.

## 참고

- references/example_run_tc.py, references/example_sitemap.py: 실행기 예시(서비스 특화, 그대로 쓰지 않고 참고만)

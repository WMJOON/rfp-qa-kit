# __SVC__ QA 작업 규칙 (에이전트용)

사람용 안내는 README.md다. 이 파일은 저장소를 고치는 에이전트가 지킬 규칙과 구조다.

---

## 정본과 생성물

| 구분 | 경로 | 편집 |
| --- | --- | --- |
| QA 스키마·규칙 | model/__svc__-qa.tbox.ttl, model/__svc__-qa.shapes.ttl | 직접 |
| 저장소 관리 스키마·규칙 | model/repo.tbox.ttl, model/repo.shapes.ttl | 직접 |
| context-memory 스키마·규칙 | model/context-memory.tbox.ttl, model/context-memory.shapes.ttl | 직접 |
| SPARQL 쿼리 | model/queries/*.rq | 직접 (영향 계산·변경 정책 탐지는 여기서만) |
| abox | model/version/{requirements,entity,sitemap}/__SVC__-qa-abox-<종류>-<버전>-<생성일>.ttl | 직접, 버전은 파일명으로 구분 |
| 빌드 레지스트리 | model/version/dataset-registry.ttl | abox 항목은 직접, 빌드 항목은 build_qa.py |
| 저장소 구조 | directory.ttl | 직접, 파일 추가·삭제 시 함께 갱신 |
| 기록 | context-memory/records.ttl | script/memory.py add로만 |
| 테스트 계정 | model/version/requirements abox의 t2:TestAccount → test-case/<빌드>/02_ACCOUNT-*.csv | build_qa.py가 목록, run_tc.py가 로그인 결과를 채움. 비밀번호는 .env에만, TTL에는 키 이름만 |
| 브리핑 | test-case/<빌드>/01_BRIEF-*.md(결과 폴더 첫 파일) | script/brief.py로만 (기록 질의는 model/queries/brief-records.rq) |
| 테스트 항목 | test-case/<빌드 버전>/items/01_RFP-, 02-1_SITEMAP-(IA md), 02-2_ACCESS-, 02-3_ELEMENT-, 03-1_POLICY-(기능 TC), 03-2_IMPACT-(영향표 md), 03-3_IMPACT-TC-(영향 TC csv) | build_qa.py로만, 직접 수정 금지. 번호는 보는 순서다 |
| 실행 결과 | test-case/<빌드 버전>/02_ACCOUNT-(테스트 계정 목록·로그인 결과), 03_TEST-RESULT-(TC 결과) | run_tc.py로만. 버전 폴더 바로 아래에는 결과와 브리핑만 둔다 |

- 정본은 TTL이다. YAML·JSON spec을 따로 만들지 않는다.
- SPARQL·대량 점검은 pyoxigraph를 먼저 쓴다. pyshacl은 SHACL Core 검사에만, rdflib는 보조로만 쓴다.
- 이전 버전 파일은 지우지 않는다.

---

## 고정 구조 (필수)

- 빌드 폴더 구조는 고정이다. test-case/<빌드>/에는 01_BRIEF, 02_ACCOUNT, 03_TEST-RESULT(실행일별)만, items/에는 01_RFP, 02-1_SITEMAP, 02-2_ACCESS, 02-3_ELEMENT, 03-1_POLICY, 03-2_IMPACT, 03-3_IMPACT-TC만 둔다. 각 항목은 폴더마다 정확히 1개다.
- 정본은 directory.ttl의 slot·optionalSlot 선언이고, script/check_structure.py가 강제한다. 다시 빌드하면 build_qa.py가 이전 생성일 파일을 지운다.
- 파일 추가·삭제·이름 변경 같은 구조 변경은 사용자 승인 없이 하지 않는다. 승인되면 directory.ttl부터 고치고, 생성 스크립트·README·CLAUDE.md를 맞춘 뒤 context-memory에 decision으로 남긴다.
- 커밋 전 훅(.githooks/pre-commit)이 구조·모델·기록 점검을 돌린다. 새로 받은 저장소에서는 git config core.hooksPath .githooks로 켠다.

---

## 모델

- TC와 정책 문구·절차에 특정 회사(브랜드) 이름이나 현재 값(개수 등)을 쓰지 않는다. 회사별 기대 값은 sitemap abox(t2:availableIn)에 두고 파일로 따로 내보내지 않는다. 워크플레이스 관리자 화면 미리보기 TC는 모든 회사를 순회해 판정한다(model/queries/company-menus.rq).

- 접근권한 계층은 서비스 운영자와 워크플레이스 관리자 두 가지뿐이다(t2:AccountRole, role/operator·role/workplaceAdmin). 둘은 사이드바 메뉴 노출로 구분한다. 서비스 운영자의 회사 전환은 '워크플레이스 관리자 화면 미리보기'로 본다. 모든 정책은 t2:testedAs로 점검 계정을 밝힌다.
- 인증·보안 요구사항(대분류 인증·보안: 인증, 세션, 권한 검증, 계정 보호)은 메뉴 숨김과 별개로 서버 측 차단까지 요구한다.
- 요구사항 분류: 대분류 t2:category1(IA 메뉴 구분), 중분류 t2:category2(기능 묶음), 소분류는 요구사항명(rdfs:label). t2:group은 v0.1.0 abox 호환용으로만 남긴다.
- 클래스: Requirement, Policy, Screen, DataObject, TestCase, View, UIElement.
- 관계: refines(정책→요구사항), appliesTo(정책→화면), dependsOn(의존), writes(정책→바꾸는 데이터). affects는 dependsOn의 역방향이라 TTL에 쓰지 않고 impact.rq(dependsOn+)로 계산한다.
- UIElement locator는 role+accessibleName 우선, 필요할 때만 cssSelector.
- IRI: req/REQ-<3자리>, pol/POL-<요구사항 3자리>-<순번>, scr/·do/는 lowerCamel, do notation은 lower_snake, view/operator·view/brand<코드>, ui/<화면>-<종류>-<2자리>. 상세는 shapes 머리말.
- 새 클래스·속성·개체 이름은 후보를 사용자에게 묻고 정한다. 사이트맵 속성 이름(availableIn, onScreen, menuSection, menuOrder, companyCode, elementType, role, accessibleName, cssSelector)은 아직 사용자 확정 전이다.

---

## 변경 순서 (필수)

요구사항이 바뀌거나 새 점검 대상이 생기면 아래 순서를 지킨다. 정책·TC를 먼저 만들고 요구사항을 나중에 맞추지 않는다.

1. RFP: requirements abox에 Requirement를 추가·수정한다(새 범위면 새 REQ 번호).
2. 세부 정책: 그 요구사항을 refines하는 Policy를 추가한다(POL-<요구사항 번호>-<순번>).
   - t2:refines가 정책의 출처 RFP다. 출처가 없는 정책은 빌드는 되지만 SHACL 경고가 나고, TC의 출처 RFP 열에 '출처 없음 - 점검 필요'로 표시된다. 경고를 남긴 채 커밋하지 않는다.
   - RFP와 TC에는 요구사항이 처음 들어온 RFP 버전(도입 RFP 버전)이 함께 나온다. requirements abox 버전 파일을 차례로 질의해 계산한다.
3. 데이터·화면: 필요하면 entity·sitemap abox의 의존관계와 허용 범위를 고친다.
4. 빌드: build_qa.py로 RFP·사이트맵·TC·영향표와 테스트 계정 목록을 다시 만든다.

---

## 버전

- 표기는 v<메이저>.<마이너>.<패치>(예시: v0.1.2). abox 종류별 버전과 빌드 버전 모두 같다.
- 작업은 브랜치에서 한다(main에 직접 커밋하지 않는다). 버전은 main에 머지할 때만 올린다. 브랜치에서의 커밋·푸시는 버전을 바꾸지 않고, 진행 중인 버전(abox 파일, 빌드 폴더)에 계속 반영한다. 태그는 머지할 때 main에 붙인다.
- 패치: 기능 추가 없이 누락·오류를 채우거나 고친 것(문구, 기대 결과, 절차, 의존관계 보정). 대부분의 변경이 여기 해당한다.
- 마이너: 새 요구사항·정책·화면·데이터 종류 추가, 스키마(tbox) 확장처럼 범위가 넓어진 것.
- 메이저: 구조나 정본 형식을 바꿔 이전 버전과 호환되지 않는 것.
- build_qa.py는 새 조합이면 마지막 빌드의 패치 번호를 올린다. 마이너·메이저는 --build로 직접 정한다.
- 브랜치 작업 중에는 build_qa.py가 진행 중인 빌드 폴더를 덮어쓴다. 마지막 빌드에 git 태그가 없으면 abox 조합이 바뀌어도 그 빌드를 갱신한다. 머지할 때 생성 코드나 abox가 바뀌었으면 다음 패치 버전으로 빌드한다(이전 빌드 폴더는 덮어쓰지 않는다).

1. 브랜치 작업 중에는 진행 중인 버전의 abox 파일을 그대로 고친다. 머지할 때 바뀐 종류만 버전을 올린 새 파일로 만든다(이전 파일 유지).
2. model/version/dataset-registry.ttl에 ds:<종류>-<버전>을 등록한다.
3. 변경 이유를 context-memory에 change로 남긴다.
4. build_qa.py를 실행한다. 같은 abox 조합이면 기존 빌드를 갱신하고, 새 조합이면 다음 빌드 버전을 등록한다.

---

## 변경 후 점검

| 점검 | 명령 |
| --- | --- |
| QA 모델 | python3 script/validate.py, 규칙 자체 점검 --selftest |
| 저장소 관리 데이터 | python3 script/check_repo_model.py, --selftest |
| 구조 | python3 script/check_structure.py |
| 기록(SHACL) | python3 script/memory.py check, --selftest |

규칙을 추가하면 model/fixtures/에 위반 예시를 넣어 실제로 걸리는지 확인한다.

---

## context-memory 기준

- 남긴다: 구조·스키마·규칙·용어 결정(대안과 이유가 중요할 때), abox·빌드 버전을 올린 이유, 해결 전까지 추적할 제품 문제.
- 남기지 않는다: 오타 수정, 생성물 재생성, 단순 리팩터, 일회성 확인.
- 확정 기록은 고치지 않고 새 기록 + dcterms:isReplacedBy. issue 상태(open→closed)만 제자리에서 고친다.

---

## 브라우저 실행

- TC 실행: v0.1.0 이후 형식은 script/run_tc.py(화면 요소 locator는 sitemap abox에서 읽음), v0.0.0 형식은 script/run_tc_v0.py.
- TC를 실행한 뒤에는 python3 script/brief.py로 브리핑(test-case/<빌드>/01_BRIEF-<빌드>-<작성일>.md)을 다시 만든다.
- 계정: 운영자는 .env의 __SVC___ID·__SVC___PW, 워크플레이스 관리자는 __SVC___WP_ID·__SVC___WP_PW. 워크플레이스 관리자 계정이 비어 있으면 그 TC는 미실행으로 남긴다.
- 항상 헤드 모드(headless=False). 창 위치는 .env의 QA_WINDOW.
- 페이지 요청 간격 최소 7초(QA_INTERVAL). 사이트 전체 크롤링 금지.
- 회사 관리자 화면 전환은 서버 세션에 저장되고 되돌릴 수단이 없다. 회사마다 로그아웃(#profile → #logout) 후 재로그인한다.
- 화면을 바꾸는 동작(저장·삭제·적용)은 사용자 승인 없이 실행하지 않는다. 스크립트는 읽기 전용 점검만 한다.

---

## 커밋·푸시·머지

- 작업은 브랜치에서 하고, 커밋·푸시·머지는 사용자가 요청할 때만 한다. 작업이 끝나도 자동으로 커밋·푸시하지 않는다.
- 브랜치 푸시에는 버전을 올리지 않는다. 버전 올리기와 태그는 main에 머지할 때 한다(위 버전 절).

### 커밋·푸시·머지 전 기록 (필수)

커밋, 푸시, 머지 직전에 반드시 아래를 확인하고, 빠진 기록이 있으면 먼저 남긴 뒤 진행한다.

1. 이번 변경에 context-memory 기준(위 절)에 해당하는 결정·버전 변경·이슈가 있었는지 본다. 있으면 python3 script/memory.py add로 기록한다.
2. 이번 변경으로 해결된 issue는 상태를 closed로 바꾸고, 해결한 내용을 change 기록으로 남겨 해당 이슈를 참조한다.
3. python3 script/memory.py check로 기록 SHACL 검증을 통과시킨다.
4. TC를 실행했거나 빌드를 바꿨으면 python3 script/brief.py로 브리핑을 갱신해 함께 커밋한다.
5. 변경 후 점검(위 절)의 명령을 모두 통과시킨다.

기록할 것이 없다고 판단했으면 그 판단으로 끝내도 되지만, 확인 단계 자체는 건너뛰지 않는다.

---

## 커밋

- .env, runs/, .auth/는 커밋하지 않는다.
- 커밋 메시지 끝에 Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

# context-memory

__SVC__ QA 저장소에서 나중에 이유를 다시 찾아야 하는 것만 남기는 기록이다. 모든 작업을 남기지 않는다.

---

## 기록 대상

| 종류 | 언제 남기나 | 예시 |
| --- | --- | --- |
| decision | 구조·스키마·규칙·용어를 정했을 때, 대안이 있었고 이유가 중요할 때 | abox를 수명 주기별로 나눔, 관계 이름을 writes로 정함 |
| change | abox·빌드 버전을 올렸을 때 그 이유 | sitemap v0.1.2: 정산 화면 버튼 추가 배포 |
| issue | QA에서 찾은 제품 문제 가운데 해결 전까지 계속 추적할 것 | 브랜드 관리자 화면 복귀 수단 없음 |

남기지 않는 것: 오타 수정, 생성물 재생성, 단순 리팩터, 한 번 하고 끝나는 확인.

---

## 기록 형식

정본은 records.ttl 하나다. 항목마다 아래를 쓴다.

| 속성 | 내용 |
| --- | --- |
| dcterms:type | decision, change, issue 가운데 하나 |
| dcterms:date | 기록일 |
| dcterms:title | 한 줄 요약 |
| dcterms:description | 이유와 내용 |
| dcterms:relation | 관련 버전 데이터셋(model/version/dataset-registry.ttl의 ds:<종류>-<버전>) |
| dcterms:references | 참조(파일 경로, 정책·TC ID, 커밋, 다른 기록) |
| dcterms:isReplacedBy | 뒤집힌 결정이면 새 기록 |
| skos:editorialNote | issue의 상태(open, closed) |

---

## 사용

| 작업 | 명령 |
| --- | --- |
| 추가 | python3 script/memory.py add --type decision --title "…" --reason "…" --dataset sitemap-v0.1.0 --ref "POL-012-1" |
| 버전으로 찾기 | python3 script/memory.py search --dataset build-v0.1.0 (빌드면 구성 abox 기록까지 함께) |
| 단어로 찾기 | python3 script/memory.py search --keyword 과금 |
| 미해결 이슈 | python3 script/memory.py search --type issue --open |
| 형식 점검 | python3 script/memory.py check |

---

## 비고

- 기록 ID는 CM-<날짜>-<2자리>다.
- 확정된 기록은 고치지 않고, 바뀌면 새 기록을 만들고 이전 기록에 dcterms:isReplacedBy를 단다. issue 상태 변경만 제자리에서 고친다.

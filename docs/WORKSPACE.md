# 프로젝트 상황판

첫 화면은 커뮤니티가 아닌 **등록 프로젝트 목록**이다. 프로젝트를 선택하면 채팅과 도구 호출, 파일, 자료·학습, 지식 관계를 펼친다. 원래 Graphify 그래프는 `/graph.html`에 보존한다. 기본 화면의 변화는 검색/추출 엔진을 대체하지 않는다.

## 실행

README의 고정 의존성 설치 후 새 checkout에서:

```sh
.venv/bin/python -I -B integration/demo.py init
.venv/bin/python -I -B integration/demo.py verify
.venv/bin/python -I -B integration/serve_graph.py --port 8773
```

`http://127.0.0.1:8773/`는 프로젝트 상황판, `/graph.html`은 공식 네이티브 그래프다. 합성 예제 두 프로젝트만 사용하며 실제 프로젝트나 대화가 저장소에 포함되지 않는다. 기존 input이 있으면 init은 거부한다. 검증에는 Node가 필요하다.

기존 허브를 읽되 별도 표시 캐시를 사용하려면:

```sh
.venv/bin/python -I -B integration/serve_graph.py \
  --root /absolute/path/to/separate-display-cache \
  --source-root /absolute/path/to/existing-hub \
  --app-snapshot /absolute/path/to/app-snapshot.json \
  --port 8773
```

표시 캐시는 source-root 밖이어야 한다. source-root와 프로젝트 설정을 수정하거나 MCP 경로를 자동 재등록하지 않는다. 스냅샷 인자는 선택 사항이며 없어도 도구 활동·지식 조회는 동작한다.

## 이용법

1. 전체 목록에서 프로젝트를 선택한다. 원본 문서 수는 source-registry의 고유 허용 경로이며 그래프의 문서·구간 노드 수와 다르다. 현재 상태와 진행/입력 대기 수는 앱이 보고한 채팅 스냅샷 기준이다. 수집 안 됨·목록에 없음·만료·일부 상태 누락은 숫자 0으로 표시하지 않는다. 숫자가 있어도 조회된 채팅 일부 범위이다.
2. ‘작업과 활동’에서 채팅과 MCP 도구 호출을 각각 확인한다. 역할/에이전트 연결이 없으면 확인 불가로 표시한다.
3. ‘파일과 원문’에서 폴더별 메타데이터를 연다. 검색 색인된 파일만 기존 SHA 검증 원문 경로로 읽는다. 변경 이력은 수정 주체 증거가 아니다.
4. ‘자료와 학습’에서 짧은 식별자로 공식 Graphify 검색을 한다. 검색 결과와 원문 열기/학습 채택은 별개다. candidate는 명시적으로 포함할 때만 검색한다.
5. ‘연결 이유’에서 지식 구조의 이유와 출처를 확인한다. 실제 실행 기록은 별도 활동 영수증이다. 그래프 첫 인접선을 실행 경로로 추정하지 않는다.

기록/재사용 쓰기는 기존 Codex MCP의 lesson_schema → 후보 중복 조회 → record_learning → 재검색/canonical → 조건·revision 검토 → 실제 적용/근거 → acknowledge_reuse 흐름을 유지한다. HTTP는 읽기 전용이다. candidate 자동 승격은 없다.

## 앱 스냅샷 연결 경계

Python 웹 서버에 Codex 앱 커넥터를 상시 호출하는 권한이나 지원 전송 경로가 자동 제공되지 않는다. 지원 도구로 실제 가져온 최소 메타데이터만 아래 형태로 명시적으로 전달한다. title/ID/status 이외 요약·본문·환경 변수·인증 정보는 넣지 않는다.

```json
{
  "source": "codex-app-list_threads",
  "observed_at": "2000-01-01T00:00:00Z",
  "sessions": [
    {"thread_id": "explicit-source-id", "project_id": "synthetic-alpha", "title": "합성 예시", "status": "idle"}
  ]
}
```

```sh
.venv/bin/python -I -B integration/import_app_snapshot.py \
  --source-root /absolute/path/to/hub \
  --input /absolute/path/to/supported-tool-metadata.json \
  --output /absolute/path/to/app-snapshot.json
```

import는 앱 도구를 직접 호출하지 않는다. 목록 조회 범위를 표시하며 120초 이후 현재 상태를 확인 불가로 바꾼다. 마지막 보고 상태와 확인 시각은 남는다. ‘서버 데이터 다시 읽기’는 서버 데이터를 다시 읽을 뿐 앱 스냅샷을 새로 수집하지 않는다. 서버 수신·앱 수동 확인·최근 MCP 활동 시각을 따로 표시한다. 새 앱 상태는 Codex 지원 도구로 다시 가져와야 한다.

MCP의 5초 lease/20초 만료는 프로세스 연결만 나타낸다. PID를 실제 에이전트로 세거나 유휴를 작업 완료로 바꾸지 않는다. 현재 채팅과 MCP instance 사이의 전송 식별자가 없으면 같은 프로젝트라는 이유로 임의 연결하지 않는다. 에이전트/역할/외부 자료 수집은 현재 미연결이다.

## 상태와 근거

- 지식 데이터: 기존 project/source/lesson UUID/주제·검토 관계. 별도 영속 그래프를 새로 만들지 않는다.
- 활동 데이터: 실제 event_id/call_id/instance_id/project_id/관찰 시각과 최소 출처. thread/turn/agent ID가 없으면 생성하지 않는다.
- 호출 완료는 해당 도구 호출만 뜻한다. 전체 채팅 완료나 학습 효과의 독립 검증을 뜻하지 않는다.
- 중복 event_id 제거, seq 순서, 완료 후 늦은 start 무시, stream 변경과 보관 누락 표시, 최대 500 이벤트를 유지한다.
- 타임라인에는 전체 수신을 반영하고 강조 큐는 20건까지만 순차 처리하며 넘친 효과는 집계한다. 필터·선택·스크롤은 데이터 변화가 없을 때 보존한다. 카메라 이동은 기본 해제된 실행 따라가기에서만 사용한다.
- 모션 정지/축소 동작에서도 데이터와 상태는 계속 갱신된다. 저장 기록은 원래 시각과 재생 표시를 유지한다.

## 파일·보안·검증

Git tracked 메타데이터와 기존 allowlist를 구분한다. Git 저장소가 아니면 기존 허용 문서 이름만 fallback으로 표시하며 원문 재수집을 하지 않는다. 숨김 설정·의존성/빌드·비밀/키 경로·symlink/traversal을 제외한다. 등록 root 밖은 열 수 없다. 원문 SHA 불일치는 최신 확인으로 표시하지 않는다.

Host/Origin/loopback/CSP/읽기 전용 HTTP를 유지한다. 검색어는 access log에 남기지 않는다. DOM 문자열은 textContent로 표시하며 인증 포함 URL과 쿼리/fragment는 외부 참조의 저장 대상이 아니다.

```sh
.venv/bin/python -I -B -m unittest discover -s tests -v
node tests/workspace_ui_contract.cjs
```

DOM 계약 검사는 상태/선택/큐/만료·오류 동작의 모델 검사다. 실제 브라우저 검사와 별도로 기록한다. 내장 브라우저에서 360/768/1280px, 대표 프로젝트 3개, 검색·원문·후보·연결 이유, Escape 복귀와 수신 중 선택 보존을 직접 확인했다. 보조기술 전체 검사나 실제 에이전트 수집 검증은 아니다. 로컬 프로젝트·스크린샷이 포함된 검증 증거는 공개 저장소에 넣지 않는다. 자세한 출처·지원 인터페이스 범위는 [OBSERVABILITY.md](OBSERVABILITY.md)를 따른다.
## 선택적 앱 상태 자동 조회

2026-10-23에 추가된 [앱 도구 heartbeat](APP_SYNC.md)는 고정+최근 최대 50개
채팅과 현재 채팅 트리의 실제 에이전트 상태를 5분마다 조회한다. 전체 앱 채팅·
타 채팅 에이전트·turn 구독은 포함하지 않는다. 수집기 자체 실행과 사용자 작업을
구분하고 420초 뒤 미갱신 데이터는 확인 불가로 표시한다. 아래의 수동 스냅샷
검증 설명은 해당 시점과 revision의 범위다.

## 프로젝트 감독 표시

감독 배지는 지식 그래프 원본의 노드·관계를 바꾸지 않는 표시다. 그래프의 배지나 프로젝트를 선택하면 **감독 설정**, **최근 예약 판단**, **검증된 작업 결과**를 따로 확인할 수 있다. 앱의 감독 설정만 활성이라고 해서 실제 예약 실행이나 작업 진전으로 표시하지 않는다.

로컬 서버 실행에 다음 옵션을 추가한다. `--supervision-project`는 등록된 중앙 프로젝트 ID이고, `--supervision-config`는 연결할 Codex heartbeat 하나의 실제 `automation.toml`이다. `--supervision-label`과 `--supervision-receipt`는 선택 사항이다. 서버는 지정된 파일만 읽으며 자동화 프롬프트는 응답에 포함하지 않는다. 프로젝트 설정, 자동화 설정, 지식 그래프 원본에 쓰지 않는다.

```sh
--supervision-project prj-c7cd653d0f1d \
--supervision-config /absolute/path/to/xgraphify-xweather/automation.toml \
--supervision-label 'xGraphify' \
--supervision-receipt /absolute/path/to/display-cache/xweather-supervision.json
```

마지막 경로는 별도의 외부 수집기가 실제 감독 실행에서 만든 최소 영수증이다. 다음은 **예시**이며 화면에 실제 증거로 설치하지 않는다. 기록을 교체할 때는 같은 폴더의 임시 파일에서 원자적으로 교체한다. 앱 자동화 등록이나 일반 xWeather 실행기 결과를 감독 실행으로 재분류하지 않는다. 파일이 없으면 ‘첫 실행 미확인’을 표시한다.

```json
{
  "schema_version": 1,
  "project_id": "prj-c7cd653d0f1d",
  "automation_id": "xgraphify-xweather",
  "supervisor_thread_id": "actual-supervisor-thread-id",
  "run_id": "actual-run-id",
  "started_at": "2000-01-01T00:00:00Z",
  "observed_at": "2000-01-01T00:01:00Z",
  "decision": "no_change"
}
```

판단은 `proceed`, `overlap`, `no_change`, `blocked`, `complete` 중 하나다. 검증된 작업 결과가 있을 때만 `last_work`에 `step_id`, `commit_sha`(40자리), `verified_at`, `result`(`pass`, `fail`, `partial`)를 넣는다. 일치하지 않는 프로젝트·자동화·감독 채팅의 영수증은 화면에 표시하지 않는다. 예약 실행을 자동으로 영수증에 연결하는 수집기는 이 읽기 전용 서버에 포함되지 않는다.

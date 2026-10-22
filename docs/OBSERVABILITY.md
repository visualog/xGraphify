# 관찰 범위와 데이터 출처

이 상황판은 Graphify의 영속 지식과 일시적인 작업 활동을 별개로 읽어 ID로 연결한다. 커뮤니티는 주제 묶음이며 프로젝트가 아니다.

| 항목 | 출처·수집 | 갱신 | 실제 범위 | 부족한 부분 |
|---|---|---|---|---|
| 프로젝트 | 기존 input/projects.json | HTTP 읽기 | enabled 등록 프로젝트 | 앱 전체 폴더 자동 등록 아님 |
| 채팅/세션 | 지원되는 Codex list_threads의 최소 메타데이터 | 선택적 앱 heartbeat 5분 / 명시적 조회, 시각/TTL 표시 | pinned + 최근 최대 50개 | 전체 채팅 보장 없음; Python HTTP 서버가 직접 앱 도구를 호출하지 않음 |
| 작업 | MCP call_id 시작/완료, 별도 채팅 상태 | MCP 자동 계측 / 앱 스냅샷 | 도구 호출과 채팅 세션 각각 | 채팅을 하나의 task/turn/agent로 세지 않음 |
| 실제 에이전트 | collaboration.list_agents의 명시적 이름·상태 | 같은 heartbeat / 명시적 조회 | 현재 채팅 트리만 | 다른 채팅·역할·turn 미연결; 자체 수집기 실행은 사용자 작업으로 세지 않음 |
| 역할 | 명시적 역할 + 출처만 | 동일 | 현재 실제 출처 없음 | 역할 미지정 |
| 실행/대기/완료/오류 | 앱이 보고한 상태 / MCP 시작·완료 | 스냅샷 TTL / 1.5초 polling | MCP 실행은 해당 호출만, 앱 active는 앱 보고 | 만료/연결 끊김은 확인 불가; idle을 완료로 바꾸지 않음 |
| 열어 본 파일 | open_source의 SHA·줄 영수증 | 자동 | 허용 문서만 | 에디터에서 연 모든 파일 아님 |
| 변경된 파일 | Git tracked metadata/status | 요청 시, 짧은 캐시 | 등록 root 내 안전 경로 | 특정 에이전트 변경으로 귀속하지 않음 |
| 내부 검색/열람 | search_documents/open_source | 자동 | 결과와 실제 SHA 확인을 구분 | 반환 결과가 의미 채택은 아님 |
| 외부 검색/열람 | 지원되는 관찰 어댑터 필요 | 현재 미연결 | 없음 | 전체 대화/브라우저 수집하지 않음; URL 검색 쿼리/인증 저장 금지 |
| 학습 기록/채택 | record_learning / review_learning / acknowledge_reuse | 자동 | 후보/중복/무결성/작업자 명시 채택 각각 | 의미 정확성 독립 검증/자동 승격 아님 |

## 최소 실증

지원되는 list_projects/list_threads는 현재 Codex 도구 컨텍스트에서 실제 조회 가능했다. 응답은 ID·제목·프로젝트·상태·확인 시각만 선별한다. 전체 대화·summary·도구 출력은 가져오지 않는다. 이 사실은 Python 서버가 그 도구를 호출할 수 있다는 증거가 아니므로 서버는 snapshot 파일을 읽는 기능만 제공한다. 자동 재조회·전역 hook·비공개 DB·인증 추출은 없다. 세션 스냅샷은 기본 120초 뒤 현재 상태를 확인 불가로 바꾸며 마지막 확인 상태/시각을 따로 보존한다.

MCP producer lease는 프로세스 연결에 관한 관찰이다. 생각/코딩/에이전트 수의 대용 지표로 사용하지 않는다. 호출이 끝나도 전체 채팅 작업이 완료됐다고 표시하지 않는다.

## 시간·누락·보관

활동은 기존 bounded 500 이벤트 journal이 권위 있다. event_id로 중복 제거, seq로 순서를 정한다. 늦게 도착한 start는 이미 완료한 호출을 running으로 되돌리지 않는다. stream 변경 시 cursor를 새 stream으로 전환하고 보관 경계/누락을 표시한다. 서버가 응답해도 journal/세션 스냅샷/연결 lease는 각각 만료될 수 있다.

UI는 새 이벤트 전체를 bounded 타임라인에 반영하고 짧은 강조 큐는 최대 20건으로 제한한다. 폭주 시 나머지는 집계하며 무한 지연을 만들지 않는다. 최초 로드·저장 기록 재생은 현재 실행 수와 분리한다. 모션 정지와 축소 동작에서도 데이터 수신은 계속한다.

## 파일과 안전

등록 root의 Git tracked 파일 이름만 폴더별로 제한 조회한다. Git 메타데이터를 사용할 수 없으면 기존 문서 allowlist의 파일 이름만 표시하며 출처를 명시한다. 임의 폴더 전체를 스캔하지 않는다. 파일 목록은 검색 색인과 별개다. .git, 의존성/빌드 폴더, 숨김 설정, .env, credential/secret/key 파일, symlink와 traversal을 제외한다. 원문 본문은 기존 allowlist + 현재 SHA 검증 경로로만 읽는다. Git diff의 존재를 에이전트 변경 증거로 쓰지 않는다. HTTP는 loopback/정확한 Host/Origin/CSP와 읽기 전용을 유지한다.

## 개수와 시각의 의미

`documents`는 활성 프로젝트별 source-registry의 고유 relative_path 수다. 그래프의 `kind=document`에는 구간·개념 노드도 있어 별도 `document_nodes`로 표시한다. 학습은 lesson_id로 중복을 제거한다. 세션이 목록에 없거나 스냅샷이 만료됐거나 상태가 일부 누락되면 진행/대기 수는 null이다. 명시적인 0도 `observed-subset` 범위에서만 유효하다. 서버 polling 성공 시각은 앱 스냅샷 확인 시각이나 MCP 활동 시각을 갱신하지 않는다.

## 지원 인터페이스 조사: 2026-10-22

| 후보 경로 | 공식 기능과 로컬 확인 | 이 대시보드에서 가능한 결론 |
|---|---|---|
| Codex app-server | stdio/WS/Unix socket, loaded thread 목록·runtime 알림을 제공한다. 로컬 CLI 0.145.0의 공개 protocol에 thread/session/parentThread ID와 명시적 agentNickname/agentRole이 있다. | 해당 서버 연결에서 관찰한 작업에 사용할 수 있다. 별도 서버 실행이 이미 열린 Desktop 전체 채팅 관찰이라는 뜻은 아니다. |
| app-server daemon/proxy | CLI help와 읽기 전용 daemon version 확인. 이 환경의 기본 control socket이 없어 연결 실패했다. | 현재 Desktop의 지원된 지속 연결을 실증하지 못했다. 임의 socket 추측·daemon 시작·auth 추출·DB 열람은 수행하지 않았다. |
| Codex SDK | 새 작업 시작·기존 작업 계속 실행을 위한 공식 API이다. | 새로운 실행을 만들거나 기존 실행을 재개하지 않고 Desktop의 모든 채팅을 감시한다는 근거가 아니다. |
| 현재 앱 도구 | 지원되는 list_projects/list_threads 및 Graphify MCP를 현재 앱 도구 문맥에서 호출할 수 있다. | Python 서버가 이 도구를 상시 호출할 수 있다는 근거가 아니다. 앱 목록은 수동 전달이고 Graphify 5단계만 자동 영수증이다. |

공식 자료: [App-server](https://learn.chatgpt.com/docs/app-server), [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk). 이 조사는 현재 환경의 연결 경계를 설명하며 향후 제품이나 다른 앱 버전의 기능을 단정하지 않는다. 지속 수집에는 사용자가 허용한 실제 Desktop 실행을 제공하는 지원 전송 경로가 먼저 필요하다. 새 전역 설정·모니터·LaunchAgent·공개 포트를 만들지 않았다.

## 공통 최소 이벤트 수신 경계

`integration/observations.py`는 전송이 없는 정규화·중복 제거 모듈이다. `/api/workspace`의 `observations`에 현재 Graphify 영수증을 최소 metadata로 투영한다. 미래 앱 어댑터나 외부 자료 수집을 연결했다고 표시하지 않는다. HTTP 쓰기 endpoint는 없다.

| 필드 | 규칙 |
|---|---|
| project_id / event_id / observed_at | 등록 프로젝트·명시적 관찰 ID·timezone이 있는 시각 필수 |
| thread_id / task_id / agent_id | 실제 출처가 제공한 ID만, 미제공은 null. MCP PID를 agent로 변환하지 않는다. |
| role / role_source | 비-MCP 출처의 명시적 역할과 출처가 함께 있을 때만 보존 |
| action_type / state | 발견·원문 열람·후보·canonical·채택과 turn/파일/테스트/외부 행동 구분. 실패한 열람을 채택으로 바꾸지 않음 |
| references | 허용 문서 경로·SHA 또는 학습 ID. 외부 URL은 credential 거부, query/fragment 제거 |
| source_mode / transport_connected | 호출자가 채널을 고정한다. 입력 본문이 자동 연결로 승격할 수 없음. 현재 MCP 외에는 false |
| observation_level / evidence_pointer | discovery/read-integrity/actor-attestation/failed/metadata-only 구분, 해당 event_id 참조 |

본문·요약·전체 도구 출력·환경 변수는 저장하지 않는다. 최대 500개를 유지하고 동일 ID의 충돌은 거부한다. replay는 fixture-not-live, 수동 전달은 manual-unverified, 미래 supported-app-event는 adapter-unconnected이다. 이 모듈의 합성 단위 검사는 실제 앱 전송이나 실제 역할 관찰의 증거가 아니다.
## Supported polling follow-up

An optional thread heartbeat can now refresh the supported app-tool metadata
snapshot every five minutes. See [APP_SYNC.md](APP_SYNC.md) for its privacy,
observer-effect and coverage boundaries. This extends the earlier explicit
snapshot route; it does not attach to Desktop's private stdio channel or provide
whole-app turn/agent event coverage. Earlier explicit-snapshot validation is
bound to its original manual-snapshot revision.

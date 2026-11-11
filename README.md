# xGraphify

Optional local activity visualization: [tool receipts, explicit reuse and Desktop connection limits](docs/ACTIVITY.md).

여러 프로젝트의 문서와 작업 중 얻은 학습을 근거와 함께 찾고 재사용하는
로컬 지식 저장소입니다. 공식 [Graphify](https://github.com/Graphify-Labs/graphify)의
그래프 엔진·검색·`save-result`·`reflect`를 사용하고, 프로젝트 범위·원문 검증·
학습 후보·프로젝트 간 관계·시각화를 보완합니다.

첫 화면은 비개발자를 위한 **프로젝트·작업·지식 상황판**입니다. 프로젝트를
선택해 채팅 상태 스냅샷과 실제 도구 호출, 파일·원문·학습·연결 이유를
확인합니다. [상황판 이용법과 수집 범위](docs/WORKSPACE.md)를 먼저 확인하세요.

현재 xGraphify 개발 버전은 **`0.1.0-dev`**입니다. 버전별 변경 내용,
테스트 의존 조건과 확인 범위는 [개발 버전 기록](docs/RELEASES.md)에 남깁니다.

기반 버전은 `graphifyy 0.9.92`, 로컬 보안 수정 버전은
`0.9.92+local.security1`입니다. 공식 새 릴리스라는 뜻은 아닙니다.
실제 프로젝트 문서·학습·대화·설정·개인 경로는 이 저장소에 포함하지 않습니다.

## 제공 기능

- 프로젝트별 문서 검색, 현재 SHA256·줄 번호를 확인하는 원문 열기.
- 프로젝트 목록 → 상세 작업/도구 활동 → 파일·자료·학습·관계 근거 탐색.
- 자동 MCP 활동과 시점별 앱 상태 스냅샷 구분. 역할/실제 에이전트·외부 자료가
  연결되지 않으면 확인 불가로 표시하며 전체 Codex 행동을 추정하지 않습니다.
- 증상·원인·해결·적용/제외 조건·검증 한계를 포함한 학습 후보 기록과 재검색.
- 현재 근거가 검증된 프로젝트 간 공통 주제와 학습 재사용 후보 관계.
- 공식 그래프 화면의 프로젝트 필터·색상·연결 이유·양쪽 출처 표시.
- Codex에서 사용하는 프로젝트별 stdio MCP 연결. 기존 규칙이 우선합니다.
- 실제 데이터가 필요 없는 두 프로젝트 합성 예제와 회귀 테스트.

주제의 관련성, 실제 재사용 검증, 학습의 검증 상태는 별개입니다. 후보를
자동으로 공유 지식이나 프로젝트 규칙으로 승격하지 않습니다. 요약·읽기
전용 작업도 지식 검색 대상이며, 새 학습 기록은 별도로 승인된 중앙 범위에
한정합니다. 앱 종료 시 대화를 수집하는 백그라운드 기능은 없습니다.

## 설치

검증한 의존성 잠금 파일은 **macOS arm64 / CPython 3.14**용입니다. 다른
플랫폼에서는 바이너리 SHA와 동작을 별도로 검토해야 합니다. 모든 설치는
이 폴더의 가상 환경에서 진행하며 전역 설정은 변경하지 않습니다.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-tooling.txt
.venv/bin/python -m pip download --no-deps --only-binary=:all: --require-hashes -r requirements-base.txt -d .downloads
.venv/bin/python -I -B tools/package_runtime.py --wheel .downloads/graphifyy-0.9.92-py3-none-any.whl
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-macos-arm64-py314.txt
.venv/bin/python -m pip install --no-deps --require-hashes -r runtime/requirements-local.txt
```

첫 다운로드와 의존성 설치에는 PyPI 네트워크가 필요합니다. 기본 wheel은
고정 SHA를 검증하는 포장 입력이며, 실행 환경에는 로컬 보안 수정 wheel을
설치합니다. 문서 추출 provider나 Git hook을 활성화하지 않습니다.

## 합성 예제로 실행

```sh
.venv/bin/python -I -B integration/demo.py init
.venv/bin/python -I -B integration/demo.py verify
.venv/bin/python -I -B integration/serve_graph.py --port 8769
```

브라우저에서 [로컬 그래프](http://127.0.0.1:8769/)를 엽니다.
루트는 프로젝트 상황판이며 공식 네이티브 그래프는 `/graph.html`입니다.
`verify`는 합성 원문 검색·SHA 확인·중앙 후보 기록·재검색과 재사용 검토를
실행합니다. 모든 생성 데이터는 Git에서 제외한 로컬 폴더에 남습니다.
기존 운영 중인 허브나 프로젝트를 이 예제로 교체하지 않습니다.

테스트 실행 방법과 실제 검증 범위는 [검증 기록](docs/VALIDATION.md)을
확인하세요.

## 프로젝트 자동 탐색 및 등록 도구

새 로컬 프로젝트나 문서를 발견하고 `input/projects.json`에 안전하게 추가하는 도구(`tools/scan_projects.py`)를 제공합니다. 원본 코드를 수정하지 않고 식별 마커(`package.json`, `AGENTS.md` 등)와 주요 설계 문서를 자동 추출합니다.

```sh
# 1. 대상 디렉터리 내 프로젝트 탐색 및 미리보기 (dry-run)
.venv/bin/python -I -B tools/scan_projects.py /path/to/repositories --dry-run

# 2. 특정 단일 프로젝트를 스캔하여 초안 JSON 생성
.venv/bin/python -I -B tools/scan_projects.py /path/to/my-project --single -o draft-projects.json

# 3. 발견된 프로젝트를 기존 input/projects.json에 중복 없이 안전하게 병합
.venv/bin/python -I -B tools/scan_projects.py /path/to/repositories --merge

# 4. 저전력 OS 커널 이벤트 기반 실시간 감시 모드 (macOS kqueue + 10초 디바운스 + 수신함)
.venv/bin/python -I -B tools/scan_projects.py /path/to/repositories --watch

# 5. 수신함(Pending Inbox) 확인 및 승인
.venv/bin/python -I -B tools/scan_projects.py --list-pending
.venv/bin/python -I -B tools/scan_projects.py --approve prj-123456789abc  # 또는 --approve all
```

## Codex 연결

다음은 **검토용 설정 예시**입니다. 전역·프로젝트 설정에 자동으로 쓰지
않습니다. 실제 경로와 등록된 프로젝트 ID로 바꿔 기존 설정에 필요한 항목만
연결하세요.

```toml
[mcp_servers.graphify_knowledge]
command = "/absolute/path/to/xGraphify/.venv/bin/python"
args = ["-I", "-B", "/absolute/path/to/xGraphify/integration/mcp_server.py", "--root", "/absolute/path/to/xGraphify", "--project", "synthetic-alpha"]
```

먼저 `hub_status`의 현재 프로젝트를 확인하고 `search_documents` →
`open_source`로 채택 근거를 확인합니다. 학습 재사용 시 candidate 포함 여부,
canonical 원문 SHA, 적용/제외 조건을 따로 확인합니다. 다른 프로젝트의
자료는 `related=true`로 명시적으로 확장합니다.

기존 규칙을 유지하는 [프로젝트 연결 템플릿](templates/codex-project-connection.md)을
제공합니다. 새 연결에는 중앙 후보 기록 권한을 별도로 부여해야 합니다.
합성 예제 이외의 실제 데이터는 선택 문서와 검토된 annotation·revision을
로컬 registry에 구성해야 하며, 자동 전체 폴더 수집은 제공하지 않습니다.

## 구성과 보안

- `src/graphify/`: 출처와 라이선스를 유지한 Graphify 소스와 로컬 보안 수정.
- `integration/`: 공식 API를 사용하는 중앙 builder, MCP, 관계·화면 확장.
- `examples/`, `tests/`: 합성 자료·스키마와 회귀 검증.
- `vendor/`, `supply-chain/`, `tools/`: 고정 시각화 자산, 출처·패치·포장 도구.
- `input/`, `runtime/`, `global/`, `projects/`, `graphify-out/`: 로컬 생성
  영역이며 커밋하지 않습니다.

[구조와 데이터 흐름](docs/ARCHITECTURE.md), [보안 범위와 한계](SECURITY.md),
[서드파티 고지](THIRD_PARTY_NOTICES.md)를 함께 확인하세요. 선택된 경로의
보안 보완과 회귀 검증이며 전체 코드·의존성의 안전 인증은 아닙니다.

Graphify의 Apache-2.0 라이선스, 과거 MIT 라이선스 대상 코드와 NOTICE를
보존합니다. 자세한 조건은 저장소의 라이선스 파일과 서드파티 고지를 따릅니다.
## 앱 상태 자동 조회

선택적인 [앱 도구 heartbeat](docs/APP_SYNC.md)는 5분마다 고정 채팅·최근 최대
50개 채팅과 현재 채팅의 실제 에이전트 트리를 조회합니다. 일반 Codex 사용량을
사용하며, 전체 앱 채팅이나 다른 채팅의 에이전트까지 포함하지 않습니다.
수집기 자신의 실행·만료·미관찰은 사용자 작업 진전과 구분합니다.

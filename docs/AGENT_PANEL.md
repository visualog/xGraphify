# 에이전트 패널

오른쪽 패널은 프로젝트별 **Codex 채팅 작업**을 보여준다. 독립된 하위
에이전트 인벤토리가 아니다. 카드의 제목은 Codex가 제공한 채팅 제목이며
실제 마지막 도구의 종류는 해당 턴과 연결된 경우에만 함께 표시한다.

별도 관측 파일을 `serve_graph.py --agent-turn-snapshot /absolute/path/agent-turns.json`에 연결한다.
수집은 명시적 Codex 앱 도구 조회다. 지원되는 `list_projects`, `list_threads`,
`wait_threads(timeoutMs: 0)`를 사용한다. 호출 중인 채팅은 wait 대상에서 제외한다.
완료된 다른 채팅이 먼저 응답할 수 있으므로 실제 응답한 대상만 포함한다.
패널 전용 Codex heartbeat가 앱 상태 수집 자동화와 별개로 관측을 갱신한다.
heartbeat의 호출 채팅은 제외하고, 직전에 진행·대기였던 채팅을 다시 확인해 종료를 놓치지 않는다.
일부 조회가 실패하면 성공한 행만 갱신하고 실패한 행의 관측 시각은 그대로 둔다.
앱 조회에 전부 실패하면 저장 파일을 교체하지 않는다. 서버는 앱을 직접 호출하지 않고
새 파일을 읽으며, 브라우저는 기존 폴링으로 페이지를 다시 열지 않아도 새 상태를 표시한다.
채팅별로 7분간 새 관측이 없으면 진행·대기는 상태 미확인으로 바뀌고, 종료 결과는 남는다.

관측 직후 UTC ISO 8601 `observed_at`과 `observations` 배열(로컬 채팅 1~8개)을
다음 구조로 구성해 표준 입력으로 전달한다. 대화·요약·명령·도구 출력은 전달하지 않는다.

- `project`: 채팅의 projectId/hostId에 해당하는 list_projects의 label
- `chat`: list_threads의 id, hostId, kind, title
- `poll`: 동일 ID의 wait_threads 응답 중 thread(id, hostId, status),
  latestTurn(id, status, startedAt, completedAt) 및 선택적으로 latestToolMarker(turnId, type)

```sh
.venv/bin/python -I -B integration/agent_panel.py --output /absolute/path/agent-turns.json --merge \
  --exclude-thread COLLECTOR_CHAT_ID
```

각 카드는 `codex://threads/<threadId>` 링크다. 이고처럼 외부 앱 URL을 지원하지 않는
브라우저에서는 macOS 서버를 `--agent-turn-snapshot`과 `--open-codex-links`로 실행한다.
이때 일반 클릭은 동일 출처에서만 허용되는 로컬 요청으로, 현재 관측 파일에 포함된
채팅 ID만 Codex 앱에 전달한다. 이 옵션이 없으면 기존 직접 링크를 사용한다.
원격 호스트는 지원하지 않는다.

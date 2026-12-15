# 스테이션 브랜치용 AI 안내 (AGENTS.md 원본)

비전 V1(`vision-ai`), 비전 V2(`vision-v2`), 전압(`voltage-station`) 브랜치는 `main`과 역사가 따로라서
그 브랜치에서 일하는 AI 에이전트는 `main`의 `AGENTS.md`·`bridge/README.md`를 보지 못한다.
그래서 브랜치마다 넣을 `AGENTS.md`를 여기 둔다. 각 브랜치 루트에 `AGENTS.md`로 복사하고, `CLAUDE.md`에는 `@AGENTS.md` 한 줄.
에이전트(Claude Code, Codex 등)는 저장소를 열면 이 파일부터 읽는다.

| 폴더 | 브랜치 | 스테이션 |
|---|---|---|
| `vision-ai/` | `vision-ai` | V1 |
| `vision-v2/` | `vision-v2` | V2 |
| `voltage-station/` | `voltage-station` | VT |

여기를 고치면 각 브랜치의 `AGENTS.md`도 같이 고친다 (원본은 여기).

사람에게 보낼 한 줄 (브랜치에 아직 안 들어갔을 때, 에이전트에게 그대로 붙여넣기):

> pack-production 저장소 main의 `docs/station-agents/<브랜치>/AGENTS.md`를 이 저장소 루트에 `AGENTS.md`로 복사하고(CLAUDE.md는 `@AGENTS.md`), 거기 적힌 대로 허브 보고를 붙여줘. 라인 독립 원칙을 먼저 지키고, 모르는 번지·이름은 나에게 물어봐.

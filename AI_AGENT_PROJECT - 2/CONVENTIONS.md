# Project Conventions

프로젝트 전반의 **검증 인프라**와 **규약**을 한곳에 고정해두는 문서. 새 규약이 생기면 이 문서에 추가. 이전 규약을 바꾸려면 여기부터 수정하고 이유를 남긴다.

Phase 1의 "실험 모드 먼저" 원칙의 일반화: **검증 방법이 불명확하면 검증 결과도 의미 없다.**

---

## 1. MD5 검증 기준

### 공식 기준: `md5sum` (표준 유틸)

로그 파일의 재현성 비교는 **`md5sum` 의 raw 파일 해시**를 공식 기준으로 사용한다.

```bash
md5sum logs/session_*.jsonl
```

### 재현성 검증은 `--headless --fast-tick` 으로

기본 모드는 `clock.tick(FPS=60)` + 10 TPS 로 58k 틱에 **~97분**이 걸린다. 매 체크포인트마다 이 비용은 감당 불가. `main.py` 는 다음 두 플래그로 검증용 고속 경로를 제공한다:

```bash
python main.py --experiment --seed 42 --headless --fast-tick
```

- `--headless`: pygame display/이벤트/렌더 블록 전부 스킵 (SDL dummy driver). `--experiment` 필수 (종료 트리거가 4-death 뿐이므로).
- `--fast-tick`: `clock.tick()` 생략, 루프 iteration당 1틱 발동.

조합 효과: 97분 → **~7초** (≈810×). 세 모드 교차 확인 결과 로그는 바이트 동일 (`33227e5a...`). 렌더·틱 속도는 로그에 영향을 주지 않음.

체크포인트 완료 시 재현성 검증은 항상 이 조합으로 수행한다.

### 금지 사항

Python 스크립트로 MD5를 계산할 때 다음을 **하지 말 것**:

- `json.loads` → `json.dumps(..., sort_keys=True)` 로 재직렬화
- `timestamp` 등 특정 필드를 `pop` 으로 가공
- 공백·줄바꿈 정규화

이유: 위 작업들은 **"내용 동등성"을 테스트**하는 다른 목적의 해시이지, 파일 비트 단위 재현성과는 다른 값을 낸다. 두 해시를 혼용하면 "같은 MD5인데 왜 파일 크기가 다르지?" 같은 혼동을 낳는다 (실제로 Checkpoint 1 진행 중 발생).

Python 스크립트가 필요하면 다음 형태만:

```python
import hashlib
with open(path, 'rb') as f:
    print(hashlib.md5(f.read()).hexdigest())
```

### 현재 기준점

| 시점 | MD5 (`md5sum`) | 파일 | 비고 |
|---|---|---|---|
| **Phase 2a Checkpoint 1 완료** | `33227e5a6b5a2b97ba903b5d0d5f3b2f` | `logs/session_20260423_043521.jsonl` (58,301 줄 / 35.8 MB) | `raycast()` 추가됐지만 호출 경로에 없음 → Part 2 완료 시점과 내용 동일 |
| **Phase 2a Checkpoint 2 + 헤드리스/fast-tick 인프라 완료** | `33227e5a6b5a2b97ba903b5d0d5f3b2f` | `logs/session_20260423_052328.jsonl` (동일 크기) | `VisionSystem` 추가 (렌더 경로에서만 호출, 로그 미기록). `--headless --fast-tick` 플래그 도입 (로그 무영향). 세 실행 모드 MD5 교차 확인. |
| **Phase 2a Checkpoint 3 완료 (양안 시각)** | `33227e5a6b5a2b97ba903b5d0d5f3b2f` | `logs/session_20260423_160107.jsonl` (동일 크기) | 오른눈 추가 (`perceive()` → (left, right)). HUD 두 스트립 + 탑다운 양색 레이. 뇌 미변경 → 로그 동일. 8.1초 소요. |
| **Phase 2a Checkpoint 4 완료 (양안 통합 + 시차 거리)** | `91d742a8d934f431ffd6f632bad954bf` | `logs/session_20260423_163304.jsonl` (4,145 줄 / 8.8 MB) | **기준선 교체**. 뇌가 양안 rays 만 소비; target = (bearing, distance). 5×5 격자·rear_glimpse·GLANCE_BACK emit 제거. 로그 스키마 변경 (`left_rays`, `right_rays`, `ray_angles_rad`, `target_debug`). 4 deaths 모두 hunger+thirst, 생애당 1,033틱 (CP3 대비 14× 짧음 — 성능 저하는 예상된 trade-off). 동일 시드 2회 bit-identical. |
| **Phase 2a Checkpoint 5 완료 (실험 모드 통합 검증)** | `91d742a8d934f431ffd6f632bad954bf` | `logs/session_20260423_163304.jsonl` (CP4 동일) | 코드 변경 없음. `scripts/verify_reproducibility.py` 추가로 재현성 검증 자동화 (`--headless --fast-tick` × 2회 → MD5 비교, 불일치 시 exit 1). 스냅샷 구조 동결 (CP4 MD5 보존). |
| **Phase 2a Checkpoint 6 완료 (비교 분석)** | `91d742a8d934f431ffd6f632bad954bf` | `logs/session_20260423_163304.jsonl` (CP4 동일) | 코드 변경 없음. `scripts/analyze_phase2a.py` + `analysis_phase2a.md` 추가. Phase 1 vs CP4 정량 비교 (생존 -92.9%, 시차 shift=1 편향 53%, LRLR per-tick 7× 증가). **Phase 2a 공식 종료**. 성능 복구는 Phase 2b (기억 시스템) 과제. |
| **Phase 2b Checkpoint 1 완료 (단기 링 버퍼 메모리)** | `160b6d58705762d0b2ffb1d246c12d48` | `logs/session_20260425_011559.jsonl` (4,145 줄 / 8.4 MB) | 새 기준선. `agent/memory.py` 신규 (~30줄). Brain 에 `MemoryStore` + `remember()` + `_memory_blocks_forward()` 통합. HAZARD 기억 기반 forward-gate 하나만 추가 (pursue 는 target 유지 + turn, wander 는 turn). 감각/body/기존 의사결정 로직 동결. **중요 발견**: memory 발동 0회 — CP4 의 `_front_blocked` 가 HAZARD 를 WALL 로 취급해 에이전트가 hazard 를 104틱 인접에도 한 번도 밟지 않음. 행동은 CP4 와 bit-identical (snapshot 의 `"memory": []` 필드 제외). 상세: `analysis_phase2b.md`. |

새 체크포인트에서 실험 모드가 변경될 때마다 **여기에 새 기준점 줄을 추가**. 이전 기준점은 역사를 위해 남겨둔다.

---

## 2. 각도 규약 (Raycasting / Vision)

**화면 좌표계** (screen convention) 사용. `agent.body.DIRECTION_DELTA` 와 정합.

- `dx = cos(angle)`, `dy = sin(angle)` — **+y 는 남쪽(아래)**

| 각도 | 방향 |
|---|---|
| `0` | EAST (+x) |
| `+π/2` | SOUTH (+y) |
| `π` / `-π` | WEST (-x) |
| `-π/2` | NORTH (-y) |

수학 관례(+y=위)를 쓰면 매번 `dy = -sin(a)` flip 이 필요해 버그를 유발. 화면 규약이 Wolfenstein/Doom 류 2.5D 관례와도 맞음.

**출처**: `world/grid.py::Grid.raycast()` docstring 최상단.

---

## 3. 실험 모드 재현성

- **Seed 고정**: `EXPERIMENT_RANDOM_SEED`, `BRAIN_SEED` 로 모든 RNG 제어
- **Life-local tick**: 실험 모드에서 `grid.maybe_respawn` 은 `life_tick` 기반 (세션 누적 아님) — 생애별 타이밍 정합 보장
- **World reset**: `EXPERIMENT_RESET_WORLD_ON_RESPAWN = True` 일 때 매 생애 월드 재생성
- **검증**: 같은 시드로 두 번 실행 → `md5sum` 동일해야 함

---

## 4. 체크포인트별 확장

각 체크포인트는 이 문서에 다음 중 해당되는 것을 추가:

- 새 규약이 생겼을 때 (예: 센서 좌표계, 로그 스키마 확장)
- 재현성 기준점 (체크포인트 완료 시점 MD5)
- 금지 사항 (과거 실수의 재발 방지)

이 문서가 길어지는 것은 문제가 아니다. **짧은 문서보다 명확한 문서가 낫다.**

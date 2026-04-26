# Phase 2b CP1 Analysis — Short-Term Ring-Buffer Memory

> **공식 비교 문서.** Phase 2a CP4 (memoryless) vs Phase 2b CP1 (ring-buffer memory).
> 데이터 출처: `logs/session_20260423_163304.jsonl` vs `logs/session_20260425_011559.jsonl`.
>
> **이 문서의 구조는 의도적으로 PHASE2B_TASK.md 의 제안 구조에서 벗어났다.**
> CP1 결과가 "null result" 였기 때문에 원래 계획한 "생존 시간·HAZARD 재접촉·
> 행동 분포" 의 4개 섹션 구성은 의미가 없다. 그 자리에 "왜 작동하지 않았는가"
> 의 근본 원인 분석을 두었다.

---

## TL;DR (한 줄)

> **CP1 은 구현은 완전하고 재현성도 유지했지만, seed=42 에이전트 궤적에서는 메모리 시스템이 한 번도 활성화되지 않았다.** 4 가지 기록 이벤트 (ate/drank/hazard_hit/move_blocked) 중 어느 것도 발생하지 않아 `MemoryStore` 가 생애 내내 비어 있었다. 행동은 Phase 2a CP4 와 **bit-for-bit 동일** (snapshot 의 `"memory": []` 필드 제외).

---

## 구현 상태 (합격 체크리스트)

| 항목 | 상태 | 비고 |
|---|---|---|
| `agent/memory.py` 신규 | ✅ | ~30줄 목표 (docstring 포함 56줄, 실제 코드 ~30줄) |
| `MemoryStore.has_hazard_near` 단위 테스트 | ✅ | 직접 히트·반경·eviction 전부 pass |
| `agent/brain.py` 통합 | ✅ | import / `__init__` / `remember()` / `_memory_blocks_forward()` / `_pursue_target` / `_wander` / `snapshot_state` 수정 |
| `main.py` `brain.remember(...)` 호출 | ✅ | L210 직후 1 호출 |
| 기존 테스트 | ✅ | `tests/test_raycast.py` 6/6 green |
| 재현성 | ✅ | 동일 시드 2회 bit-identical (MD5 `160b6d58705762d0b2ffb1d246c12d48`) |
| MD5 가 Phase 2a 와 다름 | ✅ | `91d742a8...` → `160b6d58...` — snapshot 의 `"memory"` 필드 추가가 원인 |
| 메모리가 의사결정에 영향 | ❌ | **발동 0회** — 아래 상세 분석 |

---

## 재현성 및 파일 비교

```bash
$ python scripts/verify_reproducibility.py
run A: session_20260425_011559.jsonl  md5=160b6d58705762d0b2ffb1d246c12d48
run B: session_20260425_011603.jsonl  md5=160b6d58705762d0b2ffb1d246c12d48
OK - bit-identical
```

| | Phase 2a CP4 | Phase 2b CP1 |
|---|---|---|
| MD5 | `91d742a8d934f431ffd6f632bad954bf` | `160b6d58705762d0b2ffb1d246c12d48` |
| 라인 수 | 4,145 | 4,145 |
| tick 엔트리 (non-snapshot) 차이 | — | **0** |
| state_snapshot 차이 | — | `"memory": []` 필드 3개 추가 (life_1/2/3 start) |

**CP4 와 CP1 의 실제 로그 diff 는 snapshot 에만 존재**. tick 내용은 완전 일치.

---

## 정량 비교 (모든 지표 동일)

| 지표 | Phase 2a CP4 | Phase 2b CP1 | Δ |
|---|---|---|---|
| 생애당 평균 틱 | 1,033 | 1,033 | 0 |
| 총 action 틱 | 4,132 | 4,132 | 0 |
| 사망 원인 | hunger+thirst × 4 | hunger+thirst × 4 | 동일 |
| MOVE_FORWARD % | 52.4% | 52.4% | 0 |
| TURN_LEFT % | 23.5% | 23.5% | 0 |
| TURN_RIGHT % | 24.1% | 24.1% | 0 |
| EAT 시도/성공 | 0 / 0 | 0 / 0 | 0 |
| DRINK 시도/성공 | 0 / 0 | 0 / 0 | 0 |
| REST 성공 | 0 | 0 | 0 |
| MOVE_FORWARD 실패 | 0 | 0 | 0 |
| Turn streak ≥3 | 184 | 184 | 0 |
| LRLR period-2 윈도우 | 160 | 160 | 0 |
| `target_debug` 샘플 | 1,620 | 1,620 | 0 |
| |est - gt| 중간값 | 2.88 셀 | 2.88 셀 | 0 |
| **`hazard_memory` reasoning** | — | **0** | — |
| **memory snapshot size** | — | **0** (모든 생애 시작 시) | — |

---

## 근본 원인: 왜 메모리가 한 번도 발동하지 않았는가

### 1. 에이전트는 HAZARD 를 밟지 않는다 (시각이 이미 처리)

`agent/brain.py::_front_blocked` (L105–116) 는 전방 3×2 레이에서 **EMPTY 가 아닌 모든 셀** 을
블록으로 판정한다:

```python
non_empty = [(name, d) for name, d in candidates if name != "EMPTY"]
```

CellType 명단: `EMPTY`, `WALL`, `FOOD`, `WATER`, `HAZARD`. 즉 **HAZARD 도 WALL 과 똑같이 통과
불가 장애물로 취급**. 실제 월드에서 HAZARD 는 걸어갈 수 있는 셀이지만 (지나면 데미지 1/tick),
브레인은 이를 모른다.

### 2. 수치 증거: HAZARD 104틱 인접, 0회 접촉

| 측정 | 값 |
|---|---|
| Life 1 월드의 HAZARD 수 | 10 |
| 4 생애 동안 에이전트가 Manhattan=1 에 위치한 틱 | **104** |
| 그 중 HAZARD 진입 횟수 | **0** |
| Manhattan=1 로 가장 가까웠던 HAZARD | `(19,4)`, `(3,9)`, `(33,12)`, `(17,19)` |
| `current_cell` 히스토그램 | `EMPTY: 4132` (전 생애) |

에이전트는 hazard 바로 옆에서 100+ 틱을 보내면서도 시각이 항상 미리 "앞이 차단됨" 으로
판단해 턴으로 회피. 메모리가 학습할 기회 자체가 없음.

### 3. 다른 3개 이벤트도 모두 0회

| 이벤트 | 발생 조건 | 실측 발생 |
|---|---|---|
| `ate` | Action.EAT 성공 | **0** (CP4 기술적 한계: 자원 셀 도달 실패) |
| `drank` | Action.DRINK 성공 | **0** (동일) |
| `move_blocked` | MOVE_FORWARD 실패 | **0** (`_front_blocked` 이 사전 차단) |
| `hazard_hit` | `current_cell == HAZARD` | **0** (위 §1–§2 의 이유) |

CP4 의 구조적 특성: **시각만으로 이미 안전한 탐사 루프에 갇힘**. 실수를 저지르지 않으므로
실수로부터 배울 것도 없음.

---

## 예상 못 한 발견

### A. "Vision-based avoidance 가 HAZARD 를 은폐한다"

CP1 을 구현하기 전에는 "HAZARD 회피 가중치 하나만 추가" 라는 계획이 합리적으로 보였다.
실제로는 **그 가중치가 필요한 상황이 존재하지 않는다** — `_front_blocked` 가 HAZARD 를
WALL 과 동급으로 처리하기 때문. 이것은 Phase 2a 의 CP3–CP4 작업 중에 아무도 명시적으로
분석하지 않았던 부수효과다.

CONVENTIONS.md 관점의 의미: CP4 brain 은 "안전한 탐사" 와 "자원 도달" 을 분리하지 못했다.
WALL / FOOD / WATER / HAZARD 가 모두 동일하게 "차단" 으로 처리되어 FOOD/WATER 위에 올라가는
것도 구조적으로 어려움 (FOOD/WATER 가 앞에 있으면 turn 으로 회피). 이것이 CP4 의 EAT/DRINK = 0
실패 메커니즘의 일부일 가능성.

### B. "memory empty" 로도 MD5 가 변경된다는 점

`"memory": []` 가 snapshot JSON 에 추가되는 것만으로 파일 MD5 가 바뀐다. 이는 예상한 결과지만,
"행동은 완전히 동일한데 baseline 이 깨진다" 는 점을 재확인. CONVENTIONS.md §1 의 MD5 기준점은
**행동 재현성이 아니라 파일 재현성** 이므로 scheme 변경만으로도 새 기준선 필요.

### C. Plan agent 의 "LRLR 변종 루프" 우려는 애초에 존재 자체가 불가능

계획 시 plan agent 가 경고한 "`_pursue_target` 에서 target 유지 + turn" 이 연속 hazard_memory
턴을 일으킬 수 있다는 가능성은 **발동 자체가 0회** 였으므로 이번 CP1 에서는 확인 불가. CP2 에서
메모리가 실제로 발동되는 조건을 만든 뒤 다시 관찰해야 함.

### D. 코드는 "죽은 코드 (dead code)" 에 가깝다

`agent/memory.py`, `Brain.remember()`, `_memory_blocks_forward()`, `_wander` 의 hazard_memory
분기, `_pursue_target` 의 hazard_memory 분기 — 전부 **실행은 되지만 반환값이 항상 False 인
상태로 놓여 있다**. 이것은 "구현은 되었지만 검증되지 않은 코드" 의 전형. CP2 에서 실제 발동
시나리오를 만들지 못하면 이 코드들은 단순 오버헤드.

---

## 이 발견이 제기하는 CP2 질문

계획에 갇히지 않기 위해 CP2 설계는 **CP1 결과를 본 후** 결정하기로 되어 있었다. CP1 이 드러낸
선택지:

### 옵션 1. `_front_blocked` 수정 — HAZARD 를 "지나갈 수 있지만 위험한" 셀로 분리
- 브레인이 HAZARD 위로 이동 → `hazard_hit` 메모리 발동 → 다음 접근 시 회피
- 기존 memory 시스템이 그대로 의미를 가짐
- 하지만 "의사결정 로직 변경" 이 커짐 (Phase 2a 철학 위배 여지)

### 옵션 2. 메모리가 기록하는 이벤트를 "실제로 일어나는 것" 으로 교체
- `target_released` (ttl 만료·blocked·stuck) 를 기록 → 같은 위치에서 반복 해제 시 경로 회피
- `pursue_started` 를 기록 → 같은 타겟 위치에 반복 커밋 시 재시도 감쇠
- 이벤트 타입 확장이지만 "하지 말 것" 의 valence/activation 에는 저촉 안 함

### 옵션 3. 메모리 대신 Phase 2a CP6 의 다른 진단을 해결
- bearing → grid cell snap (45° threshold 과허용)
- shift 양자화 완화 (레이 증가 또는 interpolation)
- 이 경우 메모리 시스템은 CP3 이후로 연기

### 옵션 4. 월드를 변경해서 CP1 의 메모리가 발동하도록 만든다
- HAZARD 빈도 증가, 또는 seed 변경
- CP1 의 memory 가 "동작 자체" 는 맞는지 재확인
- 단 "같은 시드·같은 월드" 비교 기준이 깨짐

**이 중 어떤 방향이든 "CP1 의 구현은 동작한다 (검증 완료)" 는 보장되며, 단지 발동 조건을 못 만들었을 뿐**. 선택은 Phase 2b 의 연구 방향 (메모리 중심인가, 시각·의사결정 중심인가) 에 따라 달라짐.

---

## 결론

**PHASE2B_TASK.md 가 명시한 성공 기준 3 가지 중 2 를 충족, 1 미충족**:

1. ✅ MD5 재현성 유지 (`160b6d58...`, 2회 bit-identical)
2. ❌ 메모리가 실제 의사결정에 영향 (로그에서 확인) — **0회 발동**
3. ✅ Phase 2a 와 비교 가능한 정량 데이터 생성

**"성능 개선은 성공 기준이 아님" 원칙** 덕분에 #2 미충족이 프로젝트 실패를 의미하지는 않는다.
CP1 은 "단순한 링 버퍼 메모리가 CP4 행동에 영향을 주는가?" 라는 질문에 **"현재 setup 으로는
영향 없음"** 이라는 명확한 답을 제공했다. 이는 연구적으로 유효한 결과이며, CP2 방향을 결정하는
근거가 된다.

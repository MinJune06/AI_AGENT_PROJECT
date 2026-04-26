# Phase 2a Analysis — Binocular 1D Vision Replacement

> **공식 비교 문서.** Phase 1 Part 2 (5×5 grid vision) vs Phase 2a Checkpoint 4
> (24 rays × 2 eyes + disparity). 데이터 출처:
> `scripts/analyze_phase2a.py logs/session_20260423_041605.jsonl logs/session_20260423_163304.jsonl`.

## 요약 (TL;DR)

- **감각 교체는 성공**. 브레인이 양안 rays 만으로 의사결정하고, 재현성(MD5) 은 유지됨.
- **생존력은 Phase 1 대비 -92.9%** (14,460 → 1,033 ticks/life, 생애당 평균).
- **EAT/DRINK/REST 성공 0회** — 목표 도달 실패가 주원인. 4 life 모두 hunger+thirst 동반사.
- **시차 거리 추정은 작동하지만 편향됨**: 53.1% 의 샘플이 shift=1 (d≈6.88 로 고정)에 몰림 → 체계적 과대추정. 절대 오차 중간값 2.88 셀, 최대 17.71 셀.
- **LRLR 진동은 per-tick 기준 7× 증가**: 0.54% (Phase 1) → 3.87% (CP4). 뇌가 같은 bearing 을 왕복 turn 으로 쫓음.
- **결론: Phase 2a 기술 목표 달성. 성능 복구는 Phase 2b (기억·정렬) 과제.**

---

## 비교 조건

| 항목 | Phase 1 Part 2 | Phase 2a CP4 |
|---|---|---|
| Log | `session_20260423_041605.jsonl` | `session_20260423_163304.jsonl` |
| Seed | `RANDOM_SEED=42`, `EXPERIMENT_RANDOM_SEED=42`, `BRAIN_SEED=42` | 동일 |
| Spawn | `(34, 9)` facing `NORTH` | 동일 |
| 감각 입력 | 5×5 grid patch + rear_glimpse | 24 rays × 2 eyes + `target_debug` |
| 뇌 target | `(x, y)` cell | `(bearing_rad, distance)` |
| 실험 파라미터 | `EXPERIMENT_MAX_LIVES=4`, `EXPERIMENT_RESET_WORLD_ON_RESPAWN=True` | 동일 |
| 엔트로피 | 같은 seed → 같은 월드 → 같은 spawn → 같은 첫 틱 | 동일 |

같은 감각 조건이었다면 두 로그는 bit-identical 했을 것. 차이는 전부 감각/브레인 구조에서 비롯됨.

---

## A. 생존 / 자원 획득

| 지표 | Phase 1 | CP4 | Δ |
|---|---|---|---|
| 생애당 평균 틱 | **14,460** | **1,033** | **-92.9%** |
| 4 생애 총합 틱 | 57,840 | 4,132 | -92.9% |
| 생애당 food eaten | 44 | 0 | -100% |
| 생애당 water drunk | 68 | 0 | -100% |
| 죽음 원인 | hunger+thirst × 4 | hunger+thirst × 4 | 동일 |
| 최종 position (L1) | `(6, 28) WEST` | `(37, 19) SOUTH` | 맵 반대쪽 끝 |

4 life 전원 동일 수치: 실험 모드의 world-reset 이 완벽하게 작동 중 — 뇌가 deterministic 하므로 생애가 복제됨. 재현성 검증은 `scripts/verify_reproducibility.py` 로 자동화 (CP5).

---

## B. 행동 분포 변화

| 행동 | Phase 1 % | CP4 % | 해석 |
|---|---|---|---|
| `MOVE_FORWARD` | 51.0% | 52.4% | 거의 동일 — 두 뇌 모두 forward 가 기본 축 |
| `TURN_LEFT` | 20.7% | 23.5% | 살짝 증가 |
| `TURN_RIGHT` | 20.6% | 24.1% | 살짝 증가 |
| `GLANCE_BACK` | 3.6% | **0.0%** | CP4 에서 emit 제거됨 (설계) |
| `REST` | 3.4% | **0.0%** | **사라짐** |
| `DRINK` | 0.5% | 0.0% | — |
| `EAT` | 0.3% | 0.0% | — |

**해석**: 뇌는 target 을 계속 commit 하고 pursue 하지만 도달 못 함 → hunger/thirst 가 80 을
넘어 HIGH 상태가 되고, `REST_STATE_CAP = 70` 을 동시에 만족하는 순간이 거의 없어
`REST` 자체가 emit 안 됨. GLANCE_BACK 은 CP4 설계상 뇌에서 제거.

행동 성공률:

| 행동 | Phase 1 attempt / success | CP4 attempt / success |
|---|---|---|
| EAT | 176 / 176 (100%) | 0 / 0 |
| DRINK | 272 / 272 (100%) | 0 / 0 |
| REST | 1,940 / 1,940 (100%) | 0 / 0 |
| MOVE_FORWARD | 29,476 / 29,476 (100%) | 2,164 / 2,164 (100%) |

CP4 는 자원 셀 위에 "서 본 적 없음". Forward 는 벽 블록에 막혔을 때만 실패하지만 그 로그는 이미 100%.

---

## C. Turn streak & LRLR 진동

| 지표 | Phase 1 | CP4 | per-tick 비율 |
|---|---|---|---|
| 연속 3+ turn streak 카운트 | 2,444 | 184 | 4.22% vs 4.45% |
| 최대 streak 길이 | 18 | 18 | — |
| LRLR period-2 윈도우 (non-overlapping) | 312 | 160 | 0.54% vs **3.87%** |

**핵심**: 절대 수치로는 CP4 가 훨씬 적지만 (4,132 틱밖에 안 살았으니) **per-tick 비율로는
LRLR 진동이 7.2× 증가**. pursue 단계에서 `_pursue_target` 의 `±45°` 임계가 허용적이라
bearing 이 살짝 틀어지면 turn → turn → ... 을 반복. Phase 1 의 `(x, y)` cell target 보다
CP4 의 bearing-only target 이 더 미세한 조정을 유도한다는 증거.

streak length 분포에서 `len=18` 이 24회 (CP4) — 한 번 턴 루프에 빠지면 길게 빠짐.

---

## D. 거리 추정 품질 (CP4 only)

전체 `target_debug` 샘플 **1,620 건**.

### shift 히스토그램

| shift | count | % | 대응 거리 (cells) |
|---|---|---|---|
| 0 (stale/reject) | 204 | 12.6% | — |
| **1** | **860** | **53.1%** | **6.88** |
| 2 | 316 | 19.5% | 3.44 |
| 3 | 192 | 11.9% | 2.29 |
| 4 | 24 | 1.5% | 1.72 |
| 5 | 24 | 1.5% | 1.38 |

> 절반 이상 샘플이 **shift=1 에 뭉쳐서 d≈6.88 로 고정**. 구조적 한계.

### 오차 분포

- `|est - gt|`: n=1,620, median **2.88 셀**, mean 3.36 셀, max 17.71 셀.
- `est - gt` (부호 포함): median **+2.28 셀**, mean +2.37 셀 — **체계적 과대추정**.

### 추정 vs 실측 (est-bucket → mean gt)

| est 구간 | n | mean(gt) | median(gt) |
|---|---|---|---|
| 1–2 | 48 | 1.30 | 0.60 |
| 2–3 | 224 | 3.18 | 1.75 |
| 3–4 | 124 | 3.89 | 2.60 |
| 4–5 | 160 | 3.37 | 3.45 |
| **6–7** | **860** | **4.02** | **2.50** |
| 13–14 | 204 | 6.79 | 6.60 |

**해석**: 가장 많은 샘플이 모인 `est~6.88` 버킷에서 실제 gt median 은 2.5 셀 — 거의 3× 과대추정.
shift=1 로 매핑된 대상들은 실제로 2–10 셀 범위에 분포. 24 rays × 120° = **레이당 5° 해상도**
때문에 거리 bin 이 넓고 (d = B / (shift · Δθ) 의 이산화), shift 가 2 이상으로 넘어가려면
양안 run 이 5° 이상 어긋나야 하는데 짧은 거리의 작은 타겟에서는 run 이 같은 ray-index 에
포개지기 쉬움.

---

## E. 목표 커밋 → 도달 실패율

reasoning 문자열 카운트:

| 프리픽스 | Phase 1 | CP4 |
|---|---|---|
| `target committed` | 988 | 160 |
| `target released` (+ stuck/blocked 변형) | 8,884 (release-ish) | 2,076 (release-ish) |
| `pursuing WATER target` 계열 | 12,032 | 456 |
| 도달 (EAT/DRINK 성공) | 448 | **0** |

CP4 는 **160 commit 전부 release 로 끝남. 도달 0.** 주요 해제 사유는 ttl 만료·stuck·blocked
(정확한 분류는 reasoning 문자열에서 union 카운트). Phase 1 대비 commit 수 자체가 6× 적다는
점도 주목 — 뇌가 짧은 생애에 commit 할 기회 자체가 적음.

---

## 분석 포인트 답변 (PHASE2A_TASK §분석 포인트)

### 1. 양안 시각이 에이전트 행동을 질적으로 바꿨는가?
**그렇다.** REST 소멸 (자원 미도달 → HIGH 상태 지속), GLANCE_BACK 제거, pursue 실패 루프
등장. per-tick LRLR 진동 7× 증가. 행동 분포 자체는 MOVE/TURN 비율로는 유사해
보이지만 "무엇을 하는 TURN 인가" 의 의미가 다름 (Phase 1: exploratory turn vs CP4: bearing-correction turn).

### 2. 거리 추정이 정확한가?
**"같은 order of magnitude" 수준만.** `|est - gt|` 중간값 ~2.88 셀, max 17.71 셀. 체계적으로
+2.28 셀 과대추정. shift 양자화가 주요 노이즈원 — 53.1% 샘플이 shift=1 단일 bin 에 몰림.

### 3. 스테레오 매칭은 언제 실패하는가?
세 가지 모드:
- (a) 한쪽 눈에만 type run 존재 → `_find_closest_disparity` 가 `None` 반환.
- (b) `shift ≤ 0` (오른눈 index 가 왼눈보다 작거나 같음) → reject. shift=0 로 분류된 204 건
(12.6%) 은 대부분 직전 target 이 `ttl` 로 유지되지만 현재 매칭이 실패한 "stale" 경우.
- (c) 같은 타입이 FOV 양단에 분리돼 있을 때 center-proximity pick 이 두 눈에서 다른
대상을 고르면 shift 가 엉뚱한 값 → bearing 도 엉뚱한 방향.

### 4. Phase 1 의 LRLR 진동이 감소했는가?
**아니다, 증가했다.** 절대 수치 (312 → 160) 만 보면 감소지만 생애 길이가 14× 짧아진 것을
감안하면 **per-tick 기준 7.2× 증가**. pursue 단계에서 `±45°` 임계가 허용적이라 bearing 주변을
왕복 스윙.

### 5. 새로운 이상 행동이 나타났는가?
**그렇다.** "commit → turn → forward → release (blocked/ttl) → wander → re-commit" 사이클이
자원 셀 근처에서 루프. 자원을 FOV 안에 두고도 셀 정합은 못 함. Phase 1 에는 없던 패턴.
`target_debug` 에서 gt 가 2–3 셀로 매우 가까운데도 도달 실패하는 케이스가 다수.

### 6. 시차가 0인 먼 물체는 어떻게 처리되는가?
`_find_closest_disparity` 가 `shift ≤ 0` 을 `None` 으로 reject → 브레인에 안 보임.
원거리에서 양안 run 이 같은 ray-index 에 포개지면 시차 매칭 자체가 실패로 처리됨.
버그가 아니라 설계 — 시차로 거리 추정이 의미 있는 범위(약 1.4–7 셀) 바깥은
"모르겠음" 으로 다룸.

---

## Phase 2a 공식 성공 기준 체크

(PHASE2A_TASK.md §성공 기준)

1. ✅ 재현성 유지 — CP4, CP5 에서 MD5 bit-identical 확인. 자동 gate: `scripts/verify_reproducibility.py`.
2. ✅ 비교 가능성 — 같은 seed·월드·spawn·실험 파라미터로 두 로그 존재 (본 문서의 비교 조건).
3. ✅ 거리 추정 작동 — `target_debug` 1,620 건 기록. 정확도는 낮지만 "작동" 은 맞음.
4. ✅ 시각화 완성 — HUD 양안 스트립 + 탑다운 레이 (CP3/CP4 작업분).
5. ✅ 정량 비교 문서화 — 본 문서 (CP6).

**→ Phase 2a 공식 종료.**

---

## Phase 2b 로 넘기는 과제

설계상의 trade-off 로 미뤄둔 것들:

- **단기 메모리**: 지나친 자원의 좌표·bearing 을 몇 틱 기억. "시야에 들어왔다가 사라진" 대상을 다시 rotate 해서 찾을 수 있어야 함.
- **bearing → grid cell 정합**: `±45°` 임계가 너무 허용적. 전방 cell 중심까지의 잔여 각도가 작을 때 `MOVE_FORWARD` 로 snap, 아니면 오버슈트.
- **shift 양자화 완화**: linear interpolation (run 경계에서 sub-ray shift), 또는 `VISION_RAYS_PER_EYE` 증가 (해상도·비용 trade-off).
- **stereo correspondence 개선**: 현재 center-proximity pick 은 단순하지만 FOV 양단 분리 상황에서 취약. 전체 run-쌍에 대해 (shift > 0, |run_width_l − run_width_r| 최소) 를 최적화하는 비용 함수로 교체 검토.
- **`_front_blocked` 와 pursue 의 상호작용**: blocked 감지 시 bearing 을 잠깐 잊고 side-step 하는 로직 (현재는 그냥 turn 으로 넘어가서 또 같은 벽을 봄).

메모리 시스템이 들어오면 "자원 놓침" 문제의 핵심이 풀리며, 위 항목 대부분도 함께 완화될 것으로 예상.

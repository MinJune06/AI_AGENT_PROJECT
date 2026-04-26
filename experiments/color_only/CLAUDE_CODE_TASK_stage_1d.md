# Claude Code 작업 지시 — color_only 단계 1d

## 작업 폴더

`C:\python\AI_AGENT_PROJECT\experiments\color_only\`

## 이전 단계 참조

- 단계 0 동결본: `experiments\color_only_stage_0\` (MD5 `77db5ad9051936c27b24687c8c228f22`)
- 단계 1a 동결본: `experiments\color_only_stage_1a\` (MD5 `d55d4204f875ead4f71be45c034504bb`)
- 단계 1b 동결본: `experiments\color_only_stage_1b\` (MD5 `423c0a8a18a0e7b92168fb66de6e68ce`)
- 단계 1c 동결본: `experiments\color_only_stage_1c\` (MD5 `423c0a8a...` = 1b와 동일, null result)

## 명세 위치

`EXPERIMENT_NOTES.md`의 **"단계 1d 결정 (2026-04-26)"** 섹션 참조.

## 핵심 변경 한 줄 요약

`Brain.decide()` Branch 3의 visual 점수 계산에서 미학습 색 default를 0.0이 아닌 `_CURIOSITY_BONUS_VISUAL = 0.2`로 변경.

## 변경 파일

`agent/brain.py` 한 곳만 수정. Passability, Senses, Body 등 다른 파일 손대지 않음.

```python
# 모듈 수준에 상수 추가
_CURIOSITY_BONUS_VISUAL = 0.2

# Branch 3 본문에서 visual 합산 시
left_visual = sum(
    feelings.get(c, _CURIOSITY_BONUS_VISUAL)  # 0.0 → 보너스
    for c, _ in p.left.rays[:half] + p.right.rays[:half]
)
right_visual = sum(
    feelings.get(c, _CURIOSITY_BONUS_VISUAL)  # 0.0 → 보너스
    for c, _ in p.left.rays[half:] + p.right.rays[half:]
)
```

module docstring도 업데이트 ("Stage 1d: visual curiosity for unlearned colors").

## 비변경 (의도적)

다음 모두 그대로:

- ❌ `agent/passability.py` — 단계 1c의 호기심 보너스 (`_CURIOSITY_BONUS = 0.2`) 유지
- ❌ Branch 1 (view changed → EAT)
- ❌ Branch 2 (view static → 50/50 turn)
- ❌ ColorAssociation 학습 (feelings)
- ❌ Passability 학습
- ❌ 통합 결정 식, W_PASS, _SCORE_THRESHOLD
- ❌ Senses, Body, main.py 등 다른 파일

**한 변화만** 원칙. 단계 1c와 1d의 분리된 효과 측정 가능.

## 효과 분석 (시뮬레이션)

ray 누적이라 단계 1c (passability) 보다 강할 가능성:

| 시나리오 | left_visual (1c) | left_visual (1d) | diff 변화 |
|---|---|---|---|
| 미학습 FOOD 6 ray + EMPTY 6 ray | -0.11 | +0.49 | 회전 발동 (임계값 0.3 넘음) |
| 미학습 FOOD 1 ray + EMPTY 11 ray | -0.20 | +0.00 | 회전 임계 근처 |
| 미학습 FOOD 12 ray | 0 | +2.4 | 강한 회전 |
| 학습 EMPTY 12 ray만 | -0.22 | -0.22 | 변화 없음 (학습된 색만이라) |

**핵심**: 단계 1c의 컬럼 갇힘에서 시야에 FOOD 5093 ray 관찰됐음. 이제 그 ray들이 visual 점수에 +값 기여 → 회전 결정에 영향.

## 결정론 검증

`feelings.get`의 default 값 변경만. RNG 호출 변화 없음. 같은 시드 → 같은 결과 → 새 MD5 (단계 1b/1c와 다름).

**기대**: 부트스트랩 함정 풀리면서 행동 시퀀스가 단계 1c와 매우 다른 경로로 발산 → MD5 완전히 다름.

## 검증 절차

### 1. 단위 확인
```bash
cd "C:\python\AI_AGENT_PROJECT\experiments\color_only"
python -c "
from agent.brain import _CURIOSITY_BONUS_VISUAL
print(f'_CURIOSITY_BONUS_VISUAL = {_CURIOSITY_BONUS_VISUAL}')
print('OK')
"
```

### 2. 실행
```bash
python main.py --experiment --seed 42 --headless --fast-tick
```
정상 종료, logs/ 새 JSONL 생성.

### 3. 재현성
```bash
python scripts/verify_reproducibility.py
```
"OK - bit-identical" + 새 MD5.
**기대**: 단계 1c `423c0a8a...`와 다름.

## 보고 항목

### 기본 비교 표

| 지표 | 단계 0 | 1a | 1b | 1c | **1d** |
|---|---|---|---|---|---|
| MD5 | 77db5ad9 | d55d4204 | 423c0a8a | 423c0a8a | ? |
| 생애당 틱 | 1192 | 1033 | 1148 | 1148 | ? |
| food_eaten | 6 | 1 | 0 | 0 | ? |
| water_drunk | 2 | 0 | 0 | 0 | ? |
| MOVE_FORWARD % | 50.8 | 46.2 | 48.2 | 48.2 | ? |
| EAT % | 45.3 | 38.0 | 44.5 | 44.5 | ? |
| TURN % | 3.9 | 15.7 | 7.4 | 7.4 | ? |
| attract turn 횟수 | 0 | 320 | 168 | 168 | ? |

### 사용자 요청 추가 보고

#### ① Visual curiosity 효과 추적
- 단계 1c 미만남 색들 (FOOD/WATER/HAZARD) 도달 횟수
- 처음 만난 시점 (어느 tick)
- 만난 후 feelings 학습 변화 (호기심 → 학습 전환)

#### ② 단계 1c 함정 패턴 변화
- 컬럼 갇힘 (X=34 컬럼) 해소 여부
- 새 함정 등장 (시야 가장자리 색 추구, HAZARD 추적 등)
- 안전 영역 (BED 영역) 머무는 비율 변화

#### ③ Visual curiosity vs 학습 전환
- feelings dict 크기 추이: tick 10 / 50 / 100 / 200 / 500 / 1000 / death
- 학습된 색 수 변화 — 호기심이 학습으로 자연스럽게 대체되는가
- 시야의 미학습 ray 비율 변화 (시간 따라 줄어드는가)

#### ④ Branch 3 케이스 분류 (단계 1c와 같은 방식)

| 케이스 | 정의 |
|---|---|
| vis 우세 | visual diff가 결정 방향 |
| pure pass-only | 양측 visual=0 |
| 시너지 | vis와 pass 같은 방향 |
| 충돌 (pass override) | vis와 pass 반대, pass 결정 |
| **호기심 작용 (visual)** | visual에 미학습 색 영향 (`_CURIOSITY_BONUS_VISUAL` 사용) |
| **호기심 작용 (passability)** | 단계 1c와 동일 |

두 종류 호기심이 동시에 작용할 수 있음. 분리 카운트.

### 새 영역 탐험 흔적

- 방문한 셀 위치 분포 (히트맵 데이터)
- 단계 1c에서 안 갔던 영역 도달 여부 (X 좌표 34 외)
- 방문 셀 색 분포 (color_id 별 카운트)

### 사용자 추가 요청 (단계 1c 추가 보고와 같은 형식)

#### ⑤ 첫 자원 만남의 흐름
- 어느 tick에 어느 자원 처음 만남
- 그 직전 행동들 (visual curiosity로 회전한 결과인가)
- 만남 후 feelings 학습 변화

#### ⑥ 컬럼 갇힘 해소 메커니즘
- 어떻게 컬럼 벗어났는가
- view_static 회전이 트리거였나
- visual curiosity가 어떻게 작용했나

## 성공/실패 기준

성공 신호:
- food_eaten 또는 water_drunk > 0 → 부트스트랩 풀림
- feelings dict에 FOOD/WATER 등록 → 학습 회복
- 컬럼 갇힘 해소 → 함정 풀림
- 새 영역 탐험 흔적

실패 신호:
- 안전 영역 너무 빨리 깸 → 단계 1a보다 짧은 생존
- 위험 색 추구 (HAZARD 학습된 후 호기심으로 또 도달)
- 새 함정 등장 (시야 가장자리 추구 등)
- 부트스트랩 함정 변형으로 지속

**양쪽 다 데이터로 가치**. 실패 시 단계 1e (회피 본능 추가) 또는 다른 방향의 동기.

## 작업 후 보고 항목 정리

1. 새 MD5
2. 기본 지표 비교 표 (단계 0/1a/1b/1c/1d)
3. End-of-life passability + feelings dump (생애 1, 2)
4. 단계 1c 함정 (컬럼 갇힘) 해소 여부 직접 추적
5. 새 영역 탐험 흔적 (방문 셀 색 분포)
6. 사용자 요청 추가 보고 6가지
7. 관찰된 한계 (단계 1e 동기로 활용)

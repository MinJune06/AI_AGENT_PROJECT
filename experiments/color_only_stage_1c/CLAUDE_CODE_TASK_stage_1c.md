# Claude Code 작업 지시 — color_only 단계 1c

## 작업 폴더

`C:\python\AI_AGENT_PROJECT\experiments\color_only\`

## 이전 단계 참조

- 단계 0 동결본: `experiments\color_only_stage_0\` (MD5 `77db5ad9051936c27b24687c8c228f22`)
- 단계 1a 동결본: `experiments\color_only_stage_1a\` (MD5 `d55d4204f875ead4f71be45c034504bb`)
- 단계 1b 동결본: `experiments\color_only_stage_1b\` (MD5 `423c0a8a18a0e7b92168fb66de6e68ce`)

## 명세 위치

`EXPERIMENT_NOTES.md`의 **"단계 1c 결정 (2026-04-26)"** 섹션 참조.

## 핵심 변경 한 줄 요약

`Passability.get()` 메서드를 변경: 미학습 색에 대해 0.0 대신 `_CURIOSITY_BONUS = 0.2` 반환.

## 변경 파일

`agent/passability.py` 한 곳만 수정. Brain, Senses, Body 등 다른 파일 손대지 않음.

```python
# 현재 (단계 1b)
def get(self, color_id: int) -> float:
    return self.scores.get(color_id, 0.0)

# 단계 1c (변경)
_CURIOSITY_BONUS = 0.2

def get(self, color_id: int) -> float:
    if color_id in self.scores:
        return self.scores[color_id]
    return _CURIOSITY_BONUS
```

## 확인할 것 (작업 전)

1. 단계 1b 코드 구조 그대로 유지되는지 (brain.py의 통합 결정 로직 무수정)
2. `_CURIOSITY_BONUS` 값이 적절한지: WALL(-1.0)보다 매력적, EMPTY(+1.0)보다 약한 매력 — +0.2가 이 범위에 맞음
3. 학습 전환 자연스러운지: 한 번이라도 학습되면 `scores`에 등록 → 호기심 보너스 사라짐 → 학습값 사용

## 원칙

- **한 변화만**: passability.get() 메서드 한 곳. 다른 로직 손대지 않음.
- **결정론 유지**: RNG 호출 변화 없음. 같은 시드 → 같은 결과 → 같은 MD5.
- **단계 1b와 비교 가능**: 같은 환경, 같은 시드.

## 검증 절차

### 1. 단위 확인
```bash
cd "C:\python\AI_AGENT_PROJECT\experiments\color_only"
python -c "
from agent.passability import Passability, _CURIOSITY_BONUS
p = Passability()
# 미학습 색
assert p.get(99) == _CURIOSITY_BONUS, 'curiosity bonus failed'
# 학습 후
p.update(99, +1.0)
assert p.get(99) != _CURIOSITY_BONUS, 'learned value should override'
print(f'curiosity bonus = {_CURIOSITY_BONUS}')
print('Passability curiosity OK')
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
"OK - bit-identical" + 새 MD5. **기대**: 단계 1b `423c0a8a...`와 다름.

### 4. 비교 분석 (단계 0 / 1a / 1b / 1c)

| 지표 | 단계 0 | 단계 1a | 단계 1b | 단계 1c 기대 |
|---|---|---|---|---|
| 생애당 틱 | 1192 | 1033 | 1148 | ? |
| food_eaten | 6 | 1 | 0 | ↑ (희망 ≥1) |
| water_drunk | 2 | 0 | 0 | ↑ (희망 ≥1) |
| 컬럼 갇힘 | — | 무한 회전 | 컬럼 왕복 | 해소 (희망) |
| 새 영역 탐험 | — | — | — | 등장 (희망) |

핵심 분석 포인트:
- 단계 1b의 (34, 1)~(34, 11) 컬럼 왕복 패턴 해소 여부
- feelings dict에 FOOD/WATER 등록되는지 (자원 만남 증거)
- passability에 새 색 등록되는지 (탐험 증거)
- 호기심이 너무 강해서 침대 영역 깨는지

## 사용자 요청 추가 보고 항목

기본 보고 외에 다음을 포함:

1. **호기심 효과 추적**:
   - 단계 1b에서 미만남이었던 셀들 (FOOD, WATER, HAZARD?)에 도달 횟수
   - 처음 만난 시점 (어느 tick)
   - 만난 후 행동 변화 (학습 후 행동)

2. **단계 1b 함정 패턴 변화**:
   - (34, 1) ↔ (34, 11) 컬럼 왕복 해소 여부
   - 새로운 함정 패턴 등장하는지
   - 침대 영역에 머무는 비율 변화

3. **호기심 vs 학습 전환**:
   - 학습된 색 수의 변화 (passability dict 크기 추이)
   - 시간 경과에 따라 호기심이 줄어드는지 (학습으로 대체되는지)

4. **Branch 3 케이스 분류 (단계 1b처럼)**:
   - vis 우세 / pure pass-only / 충돌 / 시너지
   - 호기심 보너스로 인한 새 케이스 (학습 안 된 색이 +0.2로 영향) 별도 카운트

## 성공/실패 기준

성공 신호:
- food_eaten 또는 water_drunk > 0
- feelings dict에 FOOD/WATER 등록
- 컬럼 갇힘 패턴 해소
- 새 영역 탐험

실패 신호:
- 안전 영역 너무 빨리 깸 → 1a보다 짧은 생존
- 새 함정 등장 (위험한 색 추구 등)
- 부트스트랩 함정 변형으로 지속

**양쪽 다 데이터로 가치**. 실패 시 단계 1d (A-1 + A-2 결합) 또는 다른 방향의 동기.

## 작업 후 보고 항목

1. 새 MD5
2. 행동 분포 (단계 0/1a/1b/1c 표 비교)
3. End-of-life passability + feelings dump
4. 단계 1b 함정 (컬럼 왕복) 해소 여부
5. 새 영역 탐험 흔적 (방문한 셀 색 분포)
6. 사용자 요청 추가 보고 4가지
7. 관찰된 한계 (단계 1d 동기로 활용)

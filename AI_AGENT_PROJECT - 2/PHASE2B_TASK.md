# Phase 2b Task

## 목표

가장 단순한 메모리 시스템을 도입해서 에이전트 행동이 어떻게 달라지는지 관찰한다.

Phase 2a의 분석에서 드러난 문제들 (자원 셀 도달 실패, 같은 실수 반복) 중 일부가 **단기 메모리만으로도** 개선되는지 확인하는 게 목적. 부정 편향, 활성화 수준, 생애 간 유지 같은 복잡한 기능은 **지금은 넣지 않는다**. 이후 체크포인트에서 필요성이 확인되면 추가한다.

## 유지할 것

- Phase 2a의 모든 것:
  - 양안 1D 시각 (24 rays × 2 eyes)
  - 시차 기반 거리 추정
  - 실험 모드 (재현성)
  - `--headless --fast-tick` 인프라
  - 루프 탐지, 목표 커밋
  - JSONL 로그 형식

## Checkpoint 1: 고정 크기 링 버퍼 메모리

### 구현

**1. `agent/memory.py` 신규 생성** (~30줄 목표)

```python
from collections import deque
from dataclasses import dataclass

@dataclass
class Memory:
    position: tuple[int, int]
    tick: int
    event_type: str  # "ate", "drank", "hazard_hit", "move_blocked"

class MemoryStore:
    def __init__(self, capacity: int = 100):
        self.memories: deque[Memory] = deque(maxlen=capacity)
    
    def add(self, memory: Memory):
        self.memories.append(memory)
    
    def recent_at(self, position: tuple[int, int], radius: int = 3) -> list[Memory]:
        """주어진 위치의 반경 내 기억 조회"""
        x, y = position
        return [m for m in self.memories 
                if abs(m.position[0] - x) <= radius 
                and abs(m.position[1] - y) <= radius]
```

**2. `agent/brain.py` 수정**

- `MemoryStore` 인스턴스 추가
- 에이전트가 다음 이벤트 발생 시 `MemoryStore.add()` 호출:
  - EAT 성공 → `event_type="ate"`
  - DRINK 성공 → `event_type="drank"`
  - HAZARD 접촉 → `event_type="hazard_hit"`
  - MOVE_FORWARD 실패 (벽에 막힘) → `event_type="move_blocked"`
- 의사결정 시 `recent_at(current_position, radius=3)` 조회
- 근처에 `hazard_hit` 기억이 있으면 bearing 계산 시 **회피 가중치** 추가

### 하지 말 것

- Valence (감정 가중치) 없음
- Activation level 없음
- 부정 편향 감쇠 없음
- 생애 간 유지 없음 (respawn 시 MemoryStore 리셋)
- 기억의 추가 메타데이터 (context, 시각 상태 등) 없음
- 복잡한 인출 알고리즘 없음

**단순함이 핵심**. 나중에 추가할 수 있지만 지금은 넣지 않는다.

### 재현성

- 메모리 추가는 결정론적 (같은 시드 → 같은 이벤트 순서)
- `--headless --fast-tick --experiment --seed 42` 로 실행 후 MD5 기록
- 이것이 Phase 2b CP1의 새 baseline

### 분석 (완료 후)

Phase 2a baseline (`91d742a8d934f431ffd6f632bad954bf`)과 정량 비교:

1. **생존 시간**: 생애당 평균 틱 (Phase 2a: 1033틱)
2. **HAZARD 접촉 빈도**: 같은 HAZARD를 반복 접촉하는가, 감소하는가
3. **자원 획득**: EAT/DRINK 시도 및 성공 횟수 (Phase 2a: 0회)
4. **행동 분포**: MOVE/TURN 비율, blocked 비율
5. **예상 못 한 관찰**: 새로 나타난 패턴, 이상 행동

### 성공 기준

- MD5 재현성 유지
- 메모리가 실제로 의사결정에 영향 (로그에서 확인)
- Phase 2a와 비교 가능한 정량 데이터 생성

**성능 개선은 성공 기준이 아님**. Phase 2a처럼 "성능이 떨어져도 왜 그런지 이해하면 성공"이라는 원칙 유지.

## Checkpoint 2 이후

**지금 미리 정하지 않는다**.

CP1 결과 분석 후 다음 방향을 결정:
- 단기 메모리가 충분히 효과적이면 → 생애 간 유지 시도
- 무의미하면 → 메모리 구조 자체 재검토
- 다른 문제(예: 시각 해상도)가 더 핵심이면 → 그 방향 전환
- 예상 못 한 발견이 있으면 → 그 발견을 따라감

**계획에 갇히지 않기**. Phase 1의 값진 발견들이 계획 밖에서 나왔다는 것을 기억.

---

## 이 명세서 자체에 대한 메모

이 문서는 **30줄 이내**를 목표로 했지만 여기저기 설명 추가하다 보니 길어졌다. 
그럼에도 Phase 2a 명세서(382줄)보다 **훨씬 짧게** 쓰려는 의도적 선택.

설계를 먼저 완전히 잡고 구현하는 방식이 Phase 2b에서는 **피하고 싶은 접근**이다.
구현하면서 설계가 드러나게 하려는 시도.

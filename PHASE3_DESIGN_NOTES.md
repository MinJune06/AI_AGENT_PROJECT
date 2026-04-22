# Phase 3 Design Notes

**작성 시점**: 2026년 4월 (Phase 1 완료 직후)  
**용도**: Phase 3 시작할 때 열어볼 미래의 나에게 보내는 메모

Phase 3는 **기억 시스템과 자기 인식 메커니즘**을 에이전트에 추가하는 단계다. Phase 1에서 관찰한 한계들을 바탕으로, 다음 설계 원칙들을 미리 정리해둔다. 여기 적힌 것들은 아이디어 스케치일 뿐이며, 구현 시 재검토 필요.

---

## 설계 원칙 1: Confidence 표현 메커니즘

### 문제 인식

Phase 1 에이전트는 **"확신 있는 결정"과 "그냥 추측한 결정"을 구분하지 않는다.** 모든 행동이 같은 종류의 출력으로 나온다. 현재 LLM도 같은 문제를 가진다 — 확신 있는 답과 환각이 같은 어조로 나온다.

인간은 정보가 부족하면:
- 말을 아끼거나
- "~인 것 같아"로 헤지를 쓰거나
- 더 많은 정보를 수집하려고 한다

이 선택지가 에이전트에게 없다.

### 구현 아이디어

```python
@dataclass
class Decision:
    action: Action
    confidence: float  # 0.0 ~ 1.0
    reasoning: str
    
    def is_uncertain(self) -> bool:
        return self.confidence < CONFIDENCE_THRESHOLD_LOW  # 예: 0.3
```

브레인의 의사결정에 confidence 계산 추가:

```python
def decide(self, perception):
    # 시야에 WATER가 보이고, 경로가 명확함 → 높은 confidence
    # 시야가 복잡하고 여러 목표가 경쟁 → 낮은 confidence
    # 직전 결정이 실패했음 → confidence 감소
    
    confidence = self._estimate_confidence(perception)
    
    if confidence < CONFIDENCE_THRESHOLD_LOW:
        # 당신이 어릴 때 했던 것: "확실하지 않으면 말하지 않는다"
        return Decision(
            action=Action.OBSERVE,  # 새 행동: 판단 유보
            confidence=confidence,
            reasoning="uncertain, observing"
        )
    
    return self._rule_based_decide(perception, confidence)
```

### 새 행동: OBSERVE

현재 에이전트는 매 틱 반드시 뭔가를 선택한다. OBSERVE는 **"판단 유보"** 상태. 제자리에서 시야만 관찰하고, 다음 틱에 정보가 더 명확해졌는지 재평가.

이게 왜 중요한가:
- LRLR 진동의 많은 부분이 "낮은 confidence로 억지로 결정"에서 나옴
- OBSERVE가 있으면 애초에 진동에 진입하지 않을 수 있음
- REST와 다름: REST는 체력 회복 목적, OBSERVE는 **정보 부족 시 시간 벌기**

### 예상되는 트레이드오프

- **장점**: 잘못된 결정 감소, 환각성 행동 감소
- **위험**: 너무 자주 OBSERVE하면 굶어 죽음. Confidence threshold 튜닝 필요.
- **실험 지표**: confidence 분포, OBSERVE 사용률, 생존 시간 변화

---

## 설계 원칙 2: 부정 편향 기반 기억 시스템

(저널의 "성찰 2"와 연결)

### 핵심 설계

```python
@dataclass
class Memory:
    position: tuple
    timestamp: int
    event_type: str
    valence: float              # -10 ~ +10
    context: dict               # 발생 시점의 시야, 내부 상태 등
    
    def current_strength(self, now: int) -> float:
        age = now - self.timestamp
        if self.valence < 0:
            # 부정 기억: 느리게 희미해짐
            decay = 0.001
        else:
            # 긍정 기억: 10배 빠르게 희미해짐
            decay = 0.01
        return abs(self.valence) * exp(-decay * age)
```

### Valence 부여 규칙 (초안)

| 이벤트 | Valence |
|--------|---------|
| 거의 죽을 뻔함 (체력 < 10) | -10 |
| HAZARD 밟음 | -5 |
| 루프 탐지 발동 | -3 |
| 목표 커밋 실패 (벽 차단) | -1 |
| EAT/DRINK 성공 | +2 |
| REST 성공 | +1 |

### 기억 인출 규칙

- 새 위치로 이동 시 반경 3칸의 기억 검색
- 부정 기억 총합이 임계값 초과 → "경계 모드" 진입 (회피 반경 2→4칸)
- 긍정 기억이 있으면 선호 가중치만 약간 증가

---

## 설계 원칙 3: 루프 탐지의 확장

Phase 1 루프 탐지는 **즉각적 교착(최근 20틱)**만 감지했다. Phase 3에서는:

### 다층 루프 탐지

```python
class LoopDetector:
    immediate: deque[20]    # 즉각적 (Phase 1과 동일)
    short_term: deque[100]  # 단기 (같은 패턴 반복)
    long_term: MemoryQuery  # 장기 (이전 생애 기억 조회)
```

- **즉각**: 현재 위치에서 교착
- **단기**: "같은 순환 경로를 3번째 돌고 있다"
- **장기**: "이 지역에서 전에도 실패한 적 있다"

세 번째가 부정 편향 기억 시스템과 합쳐진다.

---

## 설계 원칙 4: 수면 사이클 (Sleep Cycle)

### 핵심 아이디어

Phase 3 에이전트는 **체화된(embodied) 존재**다. 가상 신체, 체력, 내부 상태가 있고, 시간 안에서 연속적으로 산다. 이 조건이 일반 LLM과 결정적으로 다르다. 일반 LLM에게 "잠"은 은유일 뿐이지만, **이 에이전트에게는 실제로 의미 있는 사건**이 될 수 있다.

수면은 세 가지 기능을 하나로 묶는다:
- **체력 회복** (생물학적 재생)
- **기억 통합** (학습의 실질적 단계)
- **취약성 허용** (안전 환경에서의 의식 차단)

이 세 가지는 사람에서 **한 몸**으로 묶여 있다. 따로 구현하는 것보다 **수면이라는 하나의 상태**로 통합하는 것이 더 자연스럽고, 에이전트의 의사결정을 더 풍부하게 만든다.

### 중요: 체력 시스템의 확장 가능성을 고려한 설계

현재 Phase 1의 체력 시스템은 단순하다: 단일 `health` 값. 하지만 Phase 3 이후로는 이것이 확장될 가능성이 높다:

- **피로도(fatigue)**: 활동으로 누적, 수면으로만 해소
- **정신적 피로**: 복잡한 의사결정으로 누적
- **상처(injury)**: HAZARD로 입은 손상, 회복에 시간 필요
- **질병**: 특정 조건에서 발생, 지속 효과
- **회복력(stamina)**: 단기 활동 한도, 체력과 별개

**수면 메커니즘은 이런 확장을 수용할 수 있도록 설계한다.** 체력 시스템이 복잡해질수록 수면의 역할도 풍부해진다.

### 인터페이스 설계 (확장 가능하도록)

```python
class BodyState:
    """
    현재는 health, hunger, thirst만 있지만
    추후 fatigue, injury, stamina 등이 추가될 것을 염두에 둔다.
    """
    health: float
    hunger: float
    thirst: float
    # 추가 예정 (Phase 3 중반 이후):
    # fatigue: float
    # injury_level: float
    # stamina: float
    
    def needs_sleep(self) -> bool:
        """
        수면 필요 여부 판단.
        현재는 health 기반이지만, 체력 시스템 확장 시 이 함수만 수정하면 됨.
        """
        # Phase 3 초기: 단순 조건
        return self.health < 70
        
        # Phase 3 중반 이후 (확장 시):
        # return (self.health < 70 or 
        #         self.fatigue > 80 or 
        #         self.stamina < 20)
```

**원칙**: `needs_sleep()`, `sleep_recovery()` 같은 인터페이스만 고정하고, 내부 구현은 체력 시스템에 맞춰 진화시킨다.

### 수면 상태의 구조

```python
class SleepState:
    is_sleeping: bool = False
    sleep_ticks_remaining: int = 0
    sleep_location: tuple  # 어디서 자기 시작했나
    safety_at_sleep_start: float  # 자기 시작할 때의 안전도
    
class Agent:
    def enter_sleep(self):
        """수면 진입"""
        self.sleep_state.is_sleeping = True
        self.sleep_state.sleep_location = self.position
        self.vision = None  # 시야 차단
        # 수면 중 감지 능력 감소 (완전 차단은 너무 위험)
    
    def during_sleep(self):
        """매 틱 수면 중 처리"""
        # 1. 신체 회복 (현재는 health만, 추후 fatigue 등 추가)
        self.body.recover_during_sleep()
        
        # 2. 배고픔/목마름은 계속 누적 (깨어있는 속도의 50%로)
        self.body.hunger += HUNGER_RATE_SLEEPING
        self.body.thirst += THIRST_RATE_SLEEPING
        
        # 3. 기억 통합 (핵심 기능)
        if self.sleep_ticks % CONSOLIDATION_INTERVAL == 0:
            self.memory.consolidate()
        
        # 4. 강제 각성 조건 체크
        if self._should_force_wake():
            self.wake_up()
    
    def _should_force_wake(self) -> bool:
        # 체력이 너무 낮아짐 (예: 배고픔 극한)
        if self.body.hunger > 95 or self.body.thirst > 95:
            return True
        # 위험 감지 (근처에 HAZARD가 생성됨 등)
        # Phase 3에서 "수면 중 희미한 위험 감지" 메커니즘 추가 가능
        return False
```

### 기억 통합: 수면의 진짜 핵심

```python
def consolidate(self):
    """
    수면 중 기억 통합 (사람 뇌의 수면 중 해마 리플레이에서 영감).
    
    실행 순서:
    1. 단기 기억 중 중요한 것 선별 (valence 높은 것 우선)
    2. 장기 기억으로 이전
    3. 유사한 사건들 통합 (일반화)
    4. 중요도 낮은 단기 기억 삭제 (가지치기)
    """
    # 1. 중요도 선별
    important = sorted(
        self.short_term,
        key=lambda m: abs(m.valence),
        reverse=True
    )[:TOP_N_MEMORIES]
    
    # 2. 장기 기억 이전
    for m in important:
        self.long_term.add(m)
    
    # 3. 일반화 (Phase 3 후반)
    # "이 지역에서 3번 HAZARD 당함" → "이 지역은 위험함" 같은 패턴 추출
    self._extract_patterns()
    
    # 4. 가지치기
    self.short_term = [m for m in self.short_term 
                       if m.current_strength(self.now) > PRUNING_THRESHOLD]
```

수면이 없으면 단기 기억이 계속 쌓이기만 하고, 중요한 것과 안 중요한 것의 구분이 없어진다. **수면은 기억 시스템의 관리자 역할**을 한다.

### 생물학적 트레이드오프가 그대로 복원된다

수면을 구현하면 에이전트는 진짜 생물 같은 긴장을 마주하게 된다:

- 안 자면 → 체력 회복 못함 + 기억 통합 안 됨 → 비효율적 행동 누적
- 자면 → 배고픔/목마름 누적 + 위험 감지 약해짐 → 취약성
- 따라서 **"언제, 어디서, 얼마나 잘까?"**가 진짜 의사결정 문제가 된다

이건 사람 조상들이 10,000년 전에 마주한 문제와 구조적으로 같다. **안전한 곳을 찾아 자는 본능**이 왜 생겼는지 에이전트가 실험적으로 "재발견"할 수 있다.

### 장소 선택: "안전한 잠자리" 찾기

사람은 아무 데서나 자지 않는다. 벽에 등을 대거나, 구석진 곳을 찾는다. 이걸 에이전트에 구현한다면:

```python
def assess_sleep_safety(self, position) -> float:
    """이 위치에서 자는 것이 얼마나 안전한가?"""
    score = 1.0
    
    # 근처에 HAZARD가 있으면 감점
    nearby_hazards = self.world.count_nearby(position, 'HAZARD', radius=3)
    score -= nearby_hazards * 0.2
    
    # 벽에 등을 대고 있으면 가점 (사각지대 축소)
    walls_adjacent = self.world.count_walls_adjacent(position)
    score += walls_adjacent * 0.1
    
    # 부정 기억이 있는 지역이면 감점
    negative_memory_score = self.memory.negative_score_nearby(position)
    score -= negative_memory_score * 0.15
    
    return max(0, min(1, score))
```

이 함수가 부정 편향 기억 시스템과 **자연스럽게 통합**된다. "이전에 위험했던 곳에서는 안 잔다"는 본능이 생긴다.

### 꿈과 리플레이 (Phase 3 후반 또는 Phase 4)

사람이 자면서 꾸는 꿈은 신비한 게 아니라 **경험의 재생과 시뮬레이션**이다. 쥐 실험에서 미로를 뛰던 뉴런 패턴이 수면 중 재생되는 것이 관찰됐다. 이게 학습의 핵심이다.

에이전트에 이걸 구현한다면:

```python
def dream(self):
    """수면 중 경험 재생을 통한 학습"""
    # 최근 중요한 경험을 무작위로 선택
    experiences = self.memory.sample_recent_important()
    
    # 가상 시나리오 재생
    for exp in experiences:
        # "만약 다른 선택을 했다면?" 시뮬레이션
        alternative = self._simulate_alternative(exp)
        # 결과를 학습 신호로 사용
```

이건 **상상력의 씨앗**이다. Phase 4에서 다룰 주제에 가깝다.

### 반성(Reflection)은 수면의 하위 기능

이전 설계 노트에서 별도로 다뤘던 **반성(Reflection)** 메커니즘은 사실 **수면의 한 측면**이다:

- 기억 통합 = 어떤 기억을 보존할지 결정
- 반성 = 기억으로부터 일반화된 믿음 추출

둘은 수면이라는 하나의 상태에서 일어나는 다른 하위 기능이다. 따라서 Phase 3 구현 시 별도로 만들 필요 없이 **수면 사이클 안에 통합**한다.

### 왜 이 설계가 특별한가

일반 LLM 연구에서 "잠"은 은유에 머문다. "sleep-time compute" 같은 용어는 **백그라운드 처리**를 지칭할 뿐, 수면의 **생물학적 본질(취약성, 안전 선택, 신체 회복)**을 담지 않는다.

이 에이전트는 다르다. 체화된 존재이고 시간을 살기 때문에, **수면의 본질적 구조가 실제로 의미 있게 구현될 수 있다.** 이는 Embodied AI × Continual Learning의 교차점에 있는 드문 실험이 된다.

### 구현 우선순위

1. **수면 상태 기본 구조** (is_sleeping, 시야 차단, 체력 회복)
2. **기억 통합** (중요도 기반 선별과 이전)
3. **안전한 장소 선택** (부정 기억 시스템과 연동)
4. **강제 각성 조건** (위험 감지, 극한 배고픔)
5. **일반화 추출** (반성 기능)
6. **꿈/리플레이** (Phase 3 후반 또는 Phase 4)

각 단계는 독립적으로 실험 가능. Phase 1과 같이 실험 모드에서 통제된 비교를 통해 효과 측정.

### 체력 시스템 확장 시 업데이트할 것들

미래의 나를 위한 체크리스트. 체력 시스템이 fatigue, injury, stamina 등으로 확장되면:

- [ ] `BodyState.needs_sleep()`에 새 조건 추가
- [ ] `recover_during_sleep()`에 새 회복 로직 추가
- [ ] 각성 조건에 새 극한 상태 추가
- [ ] 안전 평가에 새 요소 반영 (예: 부상당했을 때 더 안전한 곳 필요)

이렇게 설계하면 체력 시스템이 바뀌어도 수면 메커니즘은 **인터페이스를 통해 자연스럽게 확장**된다.

---

## 설계 원칙 5: 외부 피드백 수용 구조

(저널의 "분석 과정에서 얻은 교훈"과 연결)

현재 LLM은 RLHF로 외부 피드백을 받지만, **추론 시점에는 못 받는다**. 그러나 Phase 3 에이전트는 **사용자의 개입**을 입력으로 받을 수 있어야 한다.

### 구체 구현

```python
# 키보드 입력으로 사용자가 에이전트에게 힌트 제공
if key_pressed == 'H':
    user_hint = get_user_hint()
    brain.receive_external_correction(user_hint)
```

이는 단순한 기능이 아니라 **"AI + 인간 협력"의 최소 모델**이다. Phase 3는 이 상호작용을 실험하는 장이 될 수 있다.

---

## Phase 3 구현 순서 (제안)

1. **Confidence 메커니즘 + OBSERVE 행동** (가장 단순, 기존 구조 영향 적음)
2. **기억 시스템 기본** (포지션 기반 저장/조회)
3. **부정 편향 valence** (기억에 감정 가중치)
4. **다층 루프 탐지** (기억 시스템을 활용)
5. **수면 사이클 기본** (신체 회복 + 기억 통합의 기초)
6. **안전한 수면 장소 선택** (부정 편향 기억과 통합)
7. **일반화 추출** (수면 중 패턴 형성, 반성의 핵심)
8. **외부 피드백** (사용자 상호작용)
9. **꿈/리플레이** (선택, Phase 4에 가까움)

각 단계마다 Phase 1과 같이 실험 모드에서 통제된 비교 실험 수행.

**체력 시스템 확장이 끼어드는 시점**: 5번 이후 언제든. 체력 시스템이 복잡해지면 `BodyState.needs_sleep()`과 `recover_during_sleep()`만 업데이트하면 수면 메커니즘은 자동으로 적응한다.

---

## Phase 3를 시작하기 전에 다시 읽을 것

- `DEVELOPMENT_JOURNAL.md` 전체 (특히 성찰 1, 2)
- `REFLECTIONS.md` (AI 일반에 대한 생각들)
- vgel.me의 해마 이모지 분석 글 (mechanistic interpretability 참고)
- Stanford Generative Agents 논문 (반성 메커니즘)

---

## 미래의 나에게

Phase 1에서 배운 것 중 가장 중요한 것은 **"단순한 구조의 위력"**이다. 20줄짜리 루프 탐지가 생존을 2배로 늘렸고, 15틱 목표 커밋이 생존을 4배로 늘렸다.

Phase 3에서도 복잡한 구조를 먼저 시도하지 말고, **가장 단순한 구현부터** 시작하라. Confidence 메커니즘도 처음엔 "시야에 목표가 선명히 보이면 high, 아니면 low" 같은 2단계면 충분하다.

수면 사이클도 마찬가지다. 처음부터 꿈과 리플레이까지 구현하려 하지 말고, **"체력 낮으면 자고, 자면 회복된다"** 정도의 원시적 구현부터 시작하라. 그 다음에 기억 통합, 그 다음에 안전한 장소 선택으로 하나씩 쌓아 올려라. 각 단계마다 Phase 1처럼 실험 데이터로 효과를 측정하라.

**체력 시스템을 확장할 때 주의**: 체력 시스템을 복잡하게 만들고 싶은 유혹이 있을 것이다. fatigue, injury, stamina, mental load... 하지만 그걸 추가하기 전에 **그 추가가 에이전트 행동을 어떻게 질적으로 바꿀지** 먼저 생각하라. Phase 1에서 배운 것: 단순한 메커니즘도 풍부한 행동을 만들 수 있다. 복잡성은 필요에서 와야지, 욕심에서 오면 안 된다.

그리고 **실험 모드 먼저**. 재현 가능한 환경 없이는 모든 결과가 의미 없다.

성공을 빌어. — 2026년 4월의 나

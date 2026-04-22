# Phase 2a: 1D 양안 시각 도입

## 프로젝트 목적

Phase 1 에이전트의 5×5 격자 시각을 **두 눈이 각각 1차원으로 보는 시각 시스템**으로 교체한다. 에이전트는 이제 "무엇이 있는지"뿐 아니라 **"얼마나 멀리 있는지"**도 양안 시차(binocular disparity)로 추정할 수 있다.

### 핵심 아이디어

사람은 3D 세계에서 2D 망막으로 본다. 두 망막 이미지의 차이(시차)로 깊이를 복원한다. 이 원리의 **차원 축소 버전**을 구현한다:

- **실제 세계**: 3D → 2D 망막 → 두 2D 이미지 차이 → 깊이(3번째 차원)
- **이 에이전트**: 2D → 1D "망막" → 두 1D 배열 차이 → 깊이(2번째 차원)

각 눈은 전방을 **각도 배열**로 본다. 한 각도에 해당하는 방향으로 광선을 쏴서 첫 번째로 부딪힌 물체를 기록한다 (레이캐스팅). 거리 정보는 **직접 주지 않는다**. 에이전트가 두 눈의 차이로 **스스로 계산**해야 한다.

이것이 실험의 핵심이다: **감각 정보에서 공간 구조를 복원하는 과정이 진짜로 작동하는가**.

---

## 무엇을 "유지"하는가

Phase 1의 다음 요소들은 **그대로 유지**한다. 감각만 교체한다.

- 40×30 격자 세계
- 에이전트의 행동 집합 (MOVE_FORWARD, TURN_LEFT, TURN_RIGHT, GLANCE_BACK, EAT, DRINK, REST)
- 내부 상태 (배고픔, 목마름, 체력)
- 자원 재생성 로직 (FOOD_RESPAWN_INTERVAL, WATER_RESPAWN_INTERVAL)
- 루프 탐지 메커니즘
- 목표 커밋 메커니즘
- 실험 모드 (시드 고정, 월드 리셋, life_tick)
- JSONL 로깅 형식

**에이전트의 "뇌"는 건드리지 않는다.** 시각 시스템만 바꾼다. 뇌 심화는 Phase 2b에서.

---

## 무엇을 "바꾸는가"

### 1. 시각 시스템 전체 교체

기존 `agent/senses.py`의 5×5 격자 시각 제거. 양안 1D 시각으로 교체.

### 2. 뇌의 입력 형식 변경

`brain.py`의 의사결정 로직이 새 형식의 시각 입력을 받도록 수정.

### 3. 시각화 (Renderer) 업데이트

Pygame HUD에 양쪽 눈의 1D 시각 입력을 표시. 디버깅과 관찰의 핵심.

---

## 구현 상세

### 1. 눈의 해부학적 설정

`config.py`에:

```python
# =============================================
# VISION: BINOCULAR 1D
# =============================================

# 에이전트 중심에서 각 눈까지의 상대 위치 (격자 단위)
# 에이전트가 북쪽을 보고 있을 때 기준
LEFT_EYE_OFFSET = (-0.3, 0.4)   # 중앙보다 왼쪽, 약간 앞
RIGHT_EYE_OFFSET = (+0.3, 0.4)  # 중앙보다 오른쪽, 약간 앞

# 시야 파라미터
VISION_FOV_DEGREES = 120        # 각 눈의 시야각 (전체, 좌우 60도씩)
VISION_RAYS_PER_EYE = 24        # 각 눈의 "해상도" (픽셀 수)
VISION_MAX_DISTANCE = 10        # 레이캐스팅 최대 거리 (격자 단위)
```

**해석**: 에이전트는 사람처럼 두 눈을 가지되, 간격이 몸 크기에 비해 큼 (격자 기준 0.6칸). 이는 양안 시차를 명확히 관찰할 수 있게 하는 의도적 선택. 나중에 조정 가능.

### 2. 레이캐스팅 구현

`world/grid.py`에 메서드 추가:

```python
def raycast(self, origin: tuple[float, float], angle_rad: float, 
            max_distance: float) -> tuple[str, float]:
    """
    주어진 위치에서 주어진 각도로 광선을 쏜다.
    처음 만난 비-EMPTY 셀의 종류와 거리를 반환.
    아무것도 못 만나면 ('UNKNOWN', max_distance) 반환.
    
    DDA (Digital Differential Analyzer) 알고리즘 사용.
    2.5D 게임 (Wolfenstein, Doom 초기)에서 쓰인 고전적 기법.
    """
    # 구현 힌트:
    # 1. 시작점에서 각도 방향으로 격자 경계를 하나씩 넘어가며 확인
    # 2. EMPTY가 아닌 셀을 만나면 (셀 종류, 진행 거리) 반환
    # 3. max_distance를 넘으면 ('UNKNOWN', max_distance) 반환
    pass
```

**주의**: DDA가 낯설면 단순한 선형 스텝(예: 0.1 간격으로 전진하며 체크)으로 시작해도 됨. 성능은 떨어지지만 정확. 40×30 격자에서는 문제 없음.

### 3. 시각 센서 구현

`agent/senses.py`를 전면 재작성:

```python
@dataclass
class VisionInput:
    """한쪽 눈의 시각 입력"""
    cells: list[str]       # 길이 VISION_RAYS_PER_EYE, 각 레이의 첫 충돌 셀 종류
    # 거리 정보는 "포함하지 않는다" — 에이전트가 시차로 추정해야 함

@dataclass
class Perception:
    """에이전트의 전체 감각 입력"""
    left_vision: VisionInput
    right_vision: VisionInput
    hunger: str            # "LOW", "MEDIUM", "HIGH"
    thirst: str
    health: str
    last_action_success: bool
    current_cell: str
    rear_glimpse: Optional[list] = None  # GLANCE_BACK 시에만

class VisionSystem:
    def perceive(self, agent_position, agent_facing, world) -> tuple[VisionInput, VisionInput]:
        """양쪽 눈의 시각 입력 생성"""
        left_pos = self._eye_position(agent_position, agent_facing, LEFT_EYE_OFFSET)
        right_pos = self._eye_position(agent_position, agent_facing, RIGHT_EYE_OFFSET)
        
        left_input = self._cast_rays(left_pos, agent_facing, world)
        right_input = self._cast_rays(right_pos, agent_facing, world)
        
        return left_input, right_input
    
    def _cast_rays(self, eye_pos, facing, world) -> VisionInput:
        """한쪽 눈에서 FOV 내에 N개 레이를 쏴서 1D 배열 생성"""
        cells = []
        fov_rad = math.radians(VISION_FOV_DEGREES)
        angle_step = fov_rad / VISION_RAYS_PER_EYE
        start_angle = facing_to_rad(facing) - fov_rad / 2
        
        for i in range(VISION_RAYS_PER_EYE):
            ray_angle = start_angle + i * angle_step
            cell_type, _ = world.raycast(eye_pos, ray_angle, VISION_MAX_DISTANCE)
            cells.append(cell_type)
        
        return VisionInput(cells=cells)
```

**중요**: `raycast`가 반환하는 거리 정보를 `VisionInput`에 담지 않는다. 이게 실험의 핵심. 에이전트는 **두 눈의 `cells` 배열 차이**로만 거리를 추정해야 함.

**보조 툴**: 나중에 관찰용으로 `Perception`에 **숨겨진 거리 정보**를 넣어 로그에는 남기되 뇌에는 전달하지 않는 옵션도 고려. 디버깅에 유용.

### 4. 뇌의 시각 처리 로직

`agent/brain.py`의 기존 로직을 조정. 핵심은 **양안 시차 기반 거리 추정**.

```python
def _find_closest_disparity(self, left: VisionInput, right: VisionInput, 
                             target_type: str) -> Optional[TargetInfo]:
    """
    양쪽 시야에서 target_type을 찾고, 시차로 거리를 추정.
    
    원리:
    - 왼눈의 i번째 레이에 target이 보이면, 오른눈의 어느 레이에 같은 target이 있는지 찾음
    - 두 레이의 인덱스 차이 = 시차 (disparity)
    - 시차가 클수록 가까운 물체, 작을수록 먼 물체
    - 시차가 0이면 매우 멀리 있음 (또는 무한대)
    """
    # 왼눈에서 target이 보이는 모든 레이 인덱스 수집
    left_hits = [i for i, cell in enumerate(left.cells) if cell == target_type]
    right_hits = [i for i, cell in enumerate(right.cells) if cell == target_type]
    
    if not left_hits or not right_hits:
        return None  # 한쪽에만 보이면 시차 계산 불가
    
    # 가장 중앙에 가까운 매칭 쌍 찾기
    # (실제 대응점 찾기는 어려운 문제. 일단 단순하게 가장 가까운 인덱스끼리 매칭)
    best_match = self._match_stereo(left_hits, right_hits)
    disparity = best_match.left_idx - best_match.right_idx
    
    # 시차를 거리로 변환 (기하학적 관계)
    distance = self._disparity_to_distance(disparity)
    
    # 어느 방향인지도 추정 (왼눈 레이 인덱스의 각도)
    direction_angle = self._ray_index_to_angle(best_match.left_idx, "left")
    
    return TargetInfo(type=target_type, distance=distance, direction=direction_angle)
```

**주의**: `_match_stereo`는 실제론 어려운 문제다 (stereo correspondence problem). 이 단계에서는 **단순한 heuristic**으로 시작:

- 같은 타입의 레이가 양쪽 모두 하나씩만 있으면 명백한 매칭
- 여러 개면 "가장 가까운 인덱스끼리 매칭"
- 복잡한 장면에서는 잘못 매칭될 수 있음 — **이게 연구 거리**

### 5. 의사결정 로직 수정

기존 `seeking water`, `seeking food` 로직을 새 시각 시스템에 맞게 수정:

```python
def _decide_seeking(self, perception: Perception, resource_type: str):
    target = self._find_closest_disparity(
        perception.left_vision, 
        perception.right_vision, 
        resource_type
    )
    
    if target is None:
        return None  # 보이지 않음, 탐색 모드로
    
    # 목표 커밋 로직 (기존 유지)
    if self.current_target is None:
        self.current_target = Target(
            type=resource_type,
            direction=target.direction,
            estimated_distance=target.distance,
            ttl=TARGET_COMMITMENT_TTL
        )
    
    # 방향에 따라 전진 / 회전 결정
    return self._pursue(target.direction, target.distance)
```

**핵심 변화**: 목표 추적이 **각도 기반**이 됨. Phase 1은 격자 위치 기반이었음.

### 6. 렌더링 업데이트

`world/renderer.py`에서 HUD를 확장:

**기존 HUD**:
- 5×5 격자 시각 표시
- 내부 상태 바
- 최근 행동 이유

**새 HUD**:
- **왼눈 1D 시각 바**: 길이 N픽셀의 가로 막대, 각 칸을 셀 종류별 색으로 표시
- **오른눈 1D 시각 바**: 왼눈 아래 같은 형식
- **시차 시각화**: 두 배열을 겹쳐 보여주거나, 매칭된 쌍을 선으로 연결
- **탑다운 뷰**: 기존처럼 격자 세계 보이기 (디버깅용)
- **시야 시각화**: 탑다운 뷰에 각 눈에서 나가는 레이들을 얇은 선으로 그리기

**왜 중요한가**: Phase 1에서 배운 것 — **관찰 가능성이 연구의 핵심**. 에이전트가 무엇을 보는지 내가 눈으로 확인할 수 있어야 한다. 양안 시각은 특히 시각화가 중요하다.

### 7. 로그 형식 업데이트

`perception` 필드를 새 형식으로:

```json
{
  "tick": 1523,
  "perception": {
    "left_vision": ["EMPTY", "EMPTY", "WALL", "WALL", ..., "WATER", "EMPTY"],
    "right_vision": ["EMPTY", "WALL", "WALL", "EMPTY", ..., "WATER", "EMPTY"],
    "hunger": "MEDIUM",
    "thirst": "HIGH",
    "health": "HIGH",
    "last_action_success": true,
    "current_cell": "EMPTY"
  },
  "action": "MOVE_FORWARD",
  "reasoning": "pursuing WATER target (distance~3, angle=-15deg)",
  ...
}
```

추가로, 뇌에는 전달하지 않지만 분석용으로 로그에 남기는 필드:

```json
"_debug_distance_truth": {
  "left_distances": [10.0, 10.0, 2.3, 2.3, ..., 5.7, 10.0],
  "right_distances": [10.0, 2.5, 2.5, 10.0, ..., 5.5, 10.0]
}
```

이 `_debug_` 필드로 나중에 "에이전트가 추정한 거리 vs 실제 거리"를 비교 가능.

---

## 개발 순서 (체크포인트)

Phase 1과 같은 방식. 각 체크포인트가 끝날 때마다 실제로 실행해서 눈으로 확인하고 넘어갈 것.

### ✅ Checkpoint 1: 레이캐스팅 기본

- `raycast()` 메서드 구현
- 단위 테스트: 벽 하나 놓고 특정 각도로 쏴서 거리가 맞게 나오는지 확인
- 격자 바깥으로 나가는 경우, max_distance 초과하는 경우 처리

### ✅ Checkpoint 2: 단안 1D 시각

- 한쪽 눈만 먼저 구현
- 에이전트 앞에 1D 시각 배열이 생성되는지 확인
- HUD에 왼눈 배열 표시
- **이 시점에 에이전트는 Phase 1 뇌로 작동 불가** (입력 형식이 달라서). 임시로 수동 조작 모드로 동작 확인.

### ✅ Checkpoint 3: 양안 시각

- 오른눈 추가
- HUD에 양쪽 모두 표시
- 탑다운 뷰에 양쪽 눈의 레이들 시각화
- 가까운 물체가 왼눈과 오른눈에서 **다른 위치에 보임**을 육안으로 확인

### ✅ Checkpoint 4: 뇌의 새 입력 처리

- 의사결정 로직에 양안 시각 통합
- 단순 매칭 휴리스틱으로 거리 추정
- 에이전트가 다시 자율적으로 움직이게 됨
- 기본 생존 (먹고, 마시고) 가능한지 확인

### ✅ Checkpoint 5: 실험 모드 통합

- 기존 실험 모드가 새 시각 시스템과 호환되는지 확인
- MD5 재현성 유지 (같은 시드로 두 번 실행 시 동일)
- 스냅샷 시스템도 새 perception 형식을 담도록 업데이트

### ✅ Checkpoint 6: 비교 실험 실행

- Phase 1의 5×5 격자 시각 버전과 Phase 2a 양안 시각 버전 모두 실행
- 실험 모드에서 같은 시드, 같은 환경
- 생존 시간, 자원 획득 횟수, 회전 발작 빈도 비교
- 이것이 Phase 2a의 **핵심 성공 지표**

---

## 성공 기준

다음을 모두 만족하면 Phase 2a 완료:

1. **재현성 유지**: 같은 시드 두 번 실행 시 MD5 동일
2. **비교 가능성**: Phase 1 버전과 Phase 2a 버전을 같은 실험 조건에서 실행 가능
3. **거리 추정 작동**: 에이전트가 양안 시차로 거리를 추정하고 행동에 반영
4. **시각화 완성**: HUD에서 양쪽 눈 1D 시각이 보이고, 가까운 물체의 시차가 눈에 띄게 드러남
5. **정량적 개선 또는 비교 가능한 차이**:
   - 개선이 있으면: 대각선 자원 접근 성공률 증가, 회전 발작 감소
   - 개선이 없으면: **왜 없는지** 분석 가능 (예: 매칭 휴리스틱의 한계)

5번이 특히 중요하다. **"개선됐다"보다 "무슨 일이 일어났는지 이해했다"가 더 중요**하다. 개선이 없어도 의미 있는 연구다.

---

## 분석 포인트 (실험 후)

완료 후 분석 문서 `analysis_phase2a.md`에 답할 질문들:

1. **양안 시각이 에이전트 행동을 질적으로 바꿨는가?**
2. **거리 추정이 정확한가?** (_debug_distance_truth vs 에이전트 추정 비교)
3. **스테레오 매칭이 언제 실패하는가?** (같은 타입 물체가 여러 개 있을 때?)
4. **Phase 1의 LRLR 진동이 감소했는가?** (거리감 있는 시각이 도움됐는지)
5. **새로운 이상 행동이 나타났는가?**
6. **시차가 0인 먼 물체는 어떻게 처리되는가?**

---

## 하지 말아야 할 것

- ❌ 뇌 아키텍처를 건드리지 말 것 (기억 시스템, 수면 등은 Phase 2b, 2c)
- ❌ 에이전트에게 거리 정보를 직접 주지 말 것 (실험의 핵심 훼손)
- ❌ 복잡한 스테레오 매칭 알고리즘 도입하지 말 것 (일단 단순 휴리스틱)
- ❌ 3D로 넘어가지 말 것 (Phase 2d)
- ❌ Phase 1의 실험 모드, 로그 시스템, 루프 탐지, 목표 커밋을 바꾸지 말 것 (감각만 교체)

---

## 참고할 것

- Phase 1 저장소의 `agent/senses.py`, `agent/brain.py` (기존 구조 이해)
- `DEVELOPMENT_JOURNAL.md`의 "성찰 1" (LRLR 진동의 원인 — 거리감 부재)
- Wolfenstein 3D 소스 (클래식한 레이캐스팅 구현. 참고용)
- 3Blue1Brown의 "How to solve the correspondence problem" 영상 (스테레오 비전 직관)

---

## 구현 후 보고할 것

Claude Code가 작업 완료 후 보고할 항목:

1. 모든 체크포인트가 완료됐는가
2. MD5 재현성 검증 결과
3. 새 시각 시스템이 Phase 1 대비 수치상 어떻게 다른가 (최소 한 번의 실행 비교)
4. 예상 못한 동작이 있었는가
5. `_debug_distance_truth` 필드가 로그에 기록되는가

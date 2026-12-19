# 콤마 2에 가져올 수 있는 인식 개선

2026년 12월 19일 조사. 콤마 2는 현재 개발판을 유지하고 인식 결과를 시간 순서로 검증하는 방법부터 시험하는 편이 적합하다.

## 직접 확인한 차이

각 저장소에 포함된 주행용 교환 모델의 입출력 선언을 읽었다. 기기용 변환 파일의 실행 속도나 정확도 측정은 하지 않았다.

| 소스 | 영상 입력 | 기억과 행동 입력 | 주 출력 폭 |
|---|---|---|---:|
| [현재 개발판](../../selfdrive/modeld/models/supercombo.onnx) | 1×12×128×256 두 묶음 | 직전 상태 1×512, 의도 1×8 | 6,524 |
| [당근파일럿](https://github.com/ajouatom/openpilot/blob/73cf6df94e9a5e166e65c8c78b5f44711a426e2b/openpilot/selfdrive/modeld/models/driving_supercombo.onnx) | 1×12×128×256 두 묶음 | 특징 1×24×512, 의도 1×25×8, 행동 1×2 | 2,576 |
| [오픈파일럿 최신 개발판](https://github.com/commaai/openpilot/blob/7b463c9ba4eef682ba179e5ac24da4110d65d573/openpilot/selfdrive/modeld/models/driving_supercombo.onnx) | 2×6×128×256 | 영상 2×5×6×128×256, 의도 132×1×8, 특징 128×1×512, 행동 1×2 | 2,580과 상태 출력 세 묶음 |

[콤마 2 실행부](../../selfdrive/modeld/models/driving.cc)는 전용 변환 모델과 고정 출력 구조를 사용한다. [카메라 처리](../../selfdrive/modeld/modeld.cc)에서 이 기기는 별도 광각 영상 스트림을 열지 않는다. [당근파일럿 실행부](https://github.com/ajouatom/openpilot/blob/73cf6df94e9a5e166e65c8c78b5f44711a426e2b/openpilot/selfdrive/modeld/modeld.py)와 [최신 실행부](https://github.com/commaai/openpilot/blob/7b463c9ba4eef682ba179e5ac24da4110d65d573/openpilot/selfdrive/modeld/modeld.py)는 타이니그래드 기반이다. 두 저장소 모두 실행 설정별 모델이 다를 수 있다. 입력 영상 모양이 같아도 기억 관리, 출력 해석, 카메라 보정, 변환 도구가 달라 단순 교체할 수 없다. 출력 폭으로 성능을 비교할 수도 없다.

[공식 1.0 발표](https://blog.comma.ai/1.0release/)는 가상 환경 강화 학습과 기기용 소형 모델 증류, 신호·곡선·장면에 맞춘 속도 결정을 소개했다. 이는 학습과 주행 판단의 발전이며 순정 내비의 도로 식별자나 고가 정보를 직접 읽는 기능은 아니다. [최신 변경](https://github.com/commaai/openpilot/commit/7b463c9ba4eef682ba179e5ac24da4110d65d573)은 대형 모델 파일에 한정된다. 소형 모델의 콤마 2 호환 근거는 확인되지 않았다.

## 적용 순서

1. 기존 인식기가 내보내는 차선 확률, 도로 가장자리 오차, 선행차 확률, 영상 누락률과 처리 시간을 기록에 맞춰 재생한다. 영상이 끊기면 연속 확인 횟수를 초기화하고 가로지르는 차와 실제 정지차의 오탐·미탐·확인 지연을 함께 비교한다. [당근파일럿 회전교차로 재생](https://github.com/ajouatom/openpilot/blob/73cf6df94e9a5e166e65c8c78b5f44711a426e2b/docs/carrot_radar_interrupted_vision_validation.md)도 기준 수정 후 실패 38건이 남았다. 그 수치를 이 차량의 효과로 해석하지 않는다.
2. [당근파일럿의 독립 신호 관측기](https://github.com/ajouatom/openpilot/blob/73cf6df94e9a5e166e65c8c78b5f44711a426e2b/openpilot/selfdrive/modeld/signal_shadow.py)처럼 신규 판단을 제어와 분리한다. 우선 노트북에서 순정 도로 식별자·방향·분기 변화와 영상의 곡선·가장자리 변화를 대조한다. 영상만으로 상하 도로를 확정하지 않는다. 현재 합성 검사에는 실차 영상이 없다.
3. 최신 모델 자체의 이식은 보류한다. 동일 영상 재생으로 카메라 보정과 출력 대응을 먼저 검증하고 기기에서 처리 지연, 프레임 누락, 메모리, 발열을 측정해야 한다. 운전자 감시 모델과 안전 제한은 그대로 유지한다.

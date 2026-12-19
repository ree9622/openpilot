# 콤마 2 조향 비교와 진단 1.7

## 비교한 코드

콤마 2 보관본 OPKR_C2 490b50f5와 개발판 6d908c31, [당근파일럿 개발판 34265956](https://github.com/ajouatom/openpilot/tree/342659560a68f3dbd4dcaa38c187ad31bf4c5f51)을 비교했다. 차량의 현재 설치 버전과 조향 방식은 아직 읽지 않았다.

| 항목 | 콤마 2 개발판 | 당근파일럿 개발판 |
|---|---|---|
| 조향 방식 | 현대·기아 설정은 비례·적분·미분, 증분형 역동역학, 선형 이차 조절, 토크, 혼합 중 선택한다. 각도 제어 차량은 별도 분기한다. | 각도, 비례·적분·미분, 토크 제어기로 분기한다. 차종별 예외도 있다. |
| 지연 보상 | 차량 매개변수에 설정된 조향 작동 지연을 곡률 계산에 쓴다. | 설정값이 0이면 실시간 횡방향 지연을 읽는다. 계획 경로와 평활 시간도 반영한다. |
| 토크 | 핸들 각도와 학습 보정각, 차체 기울기를 사용한다. 실시간 조향비는 별도 설정이다. | 실시간 토크 자료가 유효하고 사용 조건을 만족하면 학습값을 적용한다. 조향비 학습과 토크 학습은 별개다. |
| 비교의 한계 | 같은 차선에서도 보정 상태, 속도, 카메라 장착 위치가 영향을 준다. | 최신 코드라는 사실만으로 흔들림이 줄어든다고 결론 내릴 수 없다. |

현재 기록기의 목표는 실제 작동 방식과 치우침 후보를 같은 기록에서 확인하는 것이다. 방식 번호는 콤마 2 개발판 기준이다. 저장 설정과 작동값이 다르면 작동값을 우선 확인한다. 다른 차종의 토크 계수나 지연값을 가져오지 않는다.

근거 파일은 콤마 개발판의 selfdrive/car/hyundai/interface.py, selfdrive/controls/controlsd.py, selfdrive/controls/lib/drive_helpers.py와 [당근파일럿 제어기](https://github.com/ajouatom/openpilot/blob/342659560a68f3dbd4dcaa38c187ad31bf4c5f51/openpilot/selfdrive/controls/controlsd.py), [토크 제어](https://github.com/ajouatom/openpilot/blob/342659560a68f3dbd4dcaa38c187ad31bf4c5f51/openpilot/selfdrive/controls/lib/latcontrol_torque.py)다.

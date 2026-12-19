# 공개 주행 영상과 콤마 2 변환 시험

## 영상 비교

[유다시티 차선 인식 자료](https://github.com/udacity/CarND-Advanced-Lane-Lines/tree/91b080357290da37f533e2d0832f601c3e770d51)에서 원본 영상 세 편을 내려받았다. [직전 실험](PERCEPTION.md)의 최신 오픈파일럿 원본과 행렬 연산 두 종류만 경량화한 모델을 같은 영상으로 실행했다. 비교 대상은 최신 모델 두 버전이다. 기존 콤마 2 모델은 출력 구조가 다르다.

| 영상 | 장수 | 전체 상대 오차 | 선행차 확률 평균 차이 | 최대 차이 |
|---|---:|---:|---:|---:|
| project_video.mp4 | 1,008 | 0.327% | 0.428%p | 1.563%p |
| challenge_video.mp4 | 323 | 0.337% | 0.411%p | 0.886%p |
| harder_challenge_video.mp4 | 959 | 0.580% | 0.064%p | 1.209%p |
| 전체 | 2,290 | 0.364% | 0.273%p | 1.563%p |

각 영상의 전체 길이를 초당 20장으로 변환했다. 1,280×720 단안 영상에서 위아래를 자른 뒤 중앙 확대와 전체 시야를 두 카메라로 근사했다. 실제 차량의 카메라 보정, 속도와 조향 기록이 없어서 방향 의도는 0, 지연 입력은 0.2초와 0.3초로 고정했다. 영상마다 기억 상태를 초기화하고 이후 각 모델의 상태를 독립적으로 갱신했다. 윈도우용 중앙처리장치 실행 환경에서 두 모델을 병렬로 실행했다.

전체 상대 오차는 주 출력 차이의 유클리드 길이를 원본 출력 길이로 나눴다. 모델의 출력 구간 정의와 [공식 확률 처리](https://github.com/commaai/openpilot/blob/7b463c9ba4eef682ba179e5ac24da4110d65d573/openpilot/selfdrive/modeld/parse_model_outputs.py)에 따라 선행차 세 출력에 시그모이드를 적용했다. 50% 기준을 서로 다르게 넘은 장면은 0장이다. 기준을 넘은 정답 차량 수나 오탐률을 뜻하지 않는다. 정답 주석, 한국 도로, 야간과 악천후는 검증하지 않았다.

## 실제 기기용 형식 변환

[퀄컴 개발 도구](https://pypi.org/project/qairt-dev/0.15.0/)와 공식 개발 도구 모음 2.51.0.260929의 윈도우 변환기를 사용했다. 네 파일 모두 생성했고 같은 버전의 정보 검사기를 통과했다.

| 입력 | 기본 변환 바이트 | 16비트 변환 바이트 |
|---|---:|---:|
| 최신 원본 | 137,536,256 | 68,949,216 |
| 선택적 경량화 | 138,785,368 | 70,198,328 |

교환 모델의 저장 용량 절감은 변환 뒤 유지되지 않았다. 가장 작은 결과는 원본의 16비트 변환본이다. 기기용 후보로 채택하지 않았다.

기존 모델의 변환기 버전은 1.43.0.2307이다. [기존 가중치 판독부](../../selfdrive/modeld/thneed/weights_fixup.py)의 함수를 그대로 분리 실행해 기본 모델에서 190묶음을 읽었다. 새 파일 네 개 모두 model.params 읽기에서 Bad CRC-32 오류가 났다. 파일 손상 원인을 단정할 수 없으며 현 빌드에서는 사용할 수 없다. 무결성 검사는 유지했다. 주 출력도 2,580개로 기존 6,524개와 다르다. 기기에서 그래픽 변환이나 추론은 하지 않았다.

## 재현

직전 환경과 동일한 모델 두 개 및 위의 세 영상을 같은 폴더에 둔다. 비교기는 파일 지문을 확인한다. 영상과 모델은 저장소에 포함하지 않는다. 영상 비교에는 ffmpeg와 [직전 실험](PERCEPTION.md)의 파이썬 환경이 필요하다. 퀄컴 도구는 별도의 파이썬 3.12 환경에 설치하고 해당 개발 도구 모음의 경로를 지정한다. 새 빈 출력 폴더를 사용한다.

~~~powershell
python video_compare.py $lab
$bin = "$qroot/bin/x86_64-windows-msvc"
$env:PYTHONPATH = "$qroot/lib/python"
$env:PATH = "$bin;$qroot/lib/x86_64-windows-msvc;$env:PATH"
foreach ($n in 'dense','latest') {
  & $qpy "$bin/snpe-onnx-to-dlc" -i "$lab/$n.onnx" -o "$out/$n.dlc"
  & $qpy "$bin/snpe-onnx-to-dlc" --float_bitwidth 16 -i "$lab/$n.onnx" -o "$out/$n-half.dlc"
  & $qpy "$bin/snpe-dlc-info" -i "$out/$n.dlc"
  & $qpy "$bin/snpe-dlc-info" -i "$out/$n-half.dlc"
}
python check_dlc.py ../../selfdrive/modeld/models/supercombo.dlc "$out/latest.dlc" "$out/dense.dlc" "$out/latest-half.dlc" "$out/dense-half.dlc"
~~~

## 미탐 재검토

miss_review.py는 직전 합성 사례에만 적용한다. 위 실제 주행 영상의 측정값과 구분한다.

- 선행차 16건에서 연속 두 시점의 거리·속도·측면 위치가 강하게 일치할 때 예비 후보로 남기면 미탐 2→0건, 오탐 2→4건이다. 추적 번호가 바뀌기 직전 두 시점은 짧게 보인 실제 차량과 구분하기 어렵다. 확정 판단은 유지했다.
- 곡선 256건에서 방향과 도로가 일치하고 영상이 충분히 최근이며 신뢰도가 높을 때 두 곡률의 평균으로 경계값을 재검토했다. 오탐 14건 유지, 미탐 16→14건이다. 지연된 영상은 계속 보류한다.

## 차로 변경 위험 기록 검사

[당근파일럿의 양쪽 차선·도로 끝 처리](https://github.com/ajouatom/openpilot/blob/342659560a68f3dbd4dcaa38c187ad31bf4c5f51/openpilot/selfdrive/controls/lib/desire_helper.py#L434-L452)와 [차로 변경 중 간격 추적](https://github.com/ajouatom/openpilot/blob/342659560a68f3dbd4dcaa38c187ad31bf4c5f51/openpilot/selfdrive/carrot/radar_motion/lane_change_gap.py)을 대조했다. 후자는 대상 차량의 신원과 움직임을 추적해 가속 판단에 관여하므로 이번에는 기존 콤마 2 메시지에서 확인할 수 있는 전자를 선택했다.

차량 기록을 로컬에서 python lane_review.py 경로 로 읽는다. 한쪽 방향지시등이 켜진 동안 해당 차선 안팎과 도로 끝의 세 지점을 비교하고 사각지대 경고가 사라진 뒤 0.5초간 관찰 기록을 남긴다. 감지기 탑재 미확인, 오래된 차량 상태, 낮은 차선 신뢰도는 별도 집계한다. 여러 사유가 동시에 기록될 수 있다. 경고 없음은 차로 변경 허가를 뜻하지 않는다. 합성 기록을 실제 메시지 형식으로 저장하고 다시 읽어 검사했다. 실제 차량의 기록과 센서 동작은 미검증이다.

# 콤마 2 모델 호환성 시험

## 1. 구형 변환기

기존 주행 파일의 변환기 표기는 1.43.0.2307이다. [이전 배포 페이지](https://developer.qualcomm.com/software/qualcomm-neural-processing-sdk/tools)는 개발자 첫 화면으로 이동했다. [공식 배포 도구](https://pypi.org/project/qairt-dev/0.15.0/)의 목록은 조사 시 2.48.0부터였고 qairt-vm fetch -v 1.43.0 요청은 지원하지 않는 버전으로 종료됐다. 로컬 저장소에서도 2.51.0 변환기만 발견했다. 1.43 변환은 실행하지 못했다.

원인을 분리하기 위해 두 가지를 시험했다.

- 기존 콤마 2의 supercombo.onnx를 공식 2.51.0.260929 변환기로 다시 변환했다. 생성된 94,413,288바이트 파일도 [기존 판독기 시험](check_dlc.py)에서 model.params의 Bad CRC-32 오류가 났다. 원래 배포 파일에서는 190묶음을 읽었다. 최신 신경망 구조를 쓰지 않아도 판독 문제가 발생한다.
- 최신 모델의 연산 규격 20을 기존 규격 9로 낮추는 표준 자동 변환은 Gelu의 이전 버전이 없다는 오류로 멈췄다. 단순 버전 번호 변경과 무결성 검사 생략은 하지 않았다.

## 2. 오프라인 입출력 어댑터

[콤마 2 입력](../../selfdrive/modeld/models/commonmodel.cc)과 [출력 구조](../../selfdrive/modeld/models/driving.h), [최신 출력 처리](https://github.com/commaai/openpilot/blob/7b463c9ba4eef682ba179e5ac24da4110d65d573/openpilot/selfdrive/modeld/fill_model_msg.py)를 대조했다. io_bridge.py는 공통 영상 두 시야를 받아 각 모델의 상태를 별도로 갱신한다. 기록에는 왼쪽 바깥부터 오른쪽 바깥까지 네 차선 확률, 선행차 확률 세 개를 순서대로 저장한다.

| 항목 | 기존 콤마 2 | 최신 모델 |
|---|---|---|
| 영상 | 시야마다 이전·현재 12면 실수 | 두 시야의 현재 6면 정수 |
| 기억 | 마지막 출력 512개 | 영상·의도·특징 상태 세 묶음 |
| 주 출력 | 기억 포함 6,524개 | 2,580개와 별도 기억 |
| 차선 점수 위치 | 5484부터 2칸씩 | 529부터 2칸씩 |
| 선행차 점수 위치 | 5857~5859 | 2051~2053 |

위치는 0부터 센다. 모델 지문과 출력 길이를 검사한다. 첫 화면 전의 기억은 0으로 초기화한다. 이전 실험의 일반 도로 영상 64장과 아래 896장을 실행했다. 확률의 이름이 같아도 학습·보정 기준이 다를 수 있다. 주행 계획이나 차량 명령을 변환하지 않는다.

## 3. 추가 실제 영상

[이전 비교](ROAD_VIDEO.md)와 같은 모델을 썼다. 각 구간에서 초당 20장씩 128장을 추출했다. 단일 카메라의 중앙 확대와 넓은 시야로 두 입력을 근사했다. 영상마다 처음부터 해독하고 구간 시작 시 상태를 초기화했다. 차선과 선행차 차이는 각각 확률 4개와 3개의 절대 차이 평균이다.

| 조건 | 장수 | 최신 원본과 경량화본 전체 상대 오차 | 선행차 50% 판정 불일치 | 기존과 최신 차선 차이 | 기존과 최신 선행차 차이 |
|---|---:|---:|---:|---:|---:|
| 원주 주간 | 384 | 0.397% | 8 | 25.75%p | 18.92%p |
| 야간 | 128 | 0.490% | 0 | 40.21%p | 11.47%p |
| 야간 우천 | 384 | 0.620% | 2 | 6.45%p | 25.70%p |

세 확률 중 하나라도 50% 기준 판단이 다르면 한 장으로 셌다. 임의 비교 기준이며 실제 제동 판단이 아니다. 정답 주석이 없고 구간마다 장소와 카메라도 다르므로 오류율, 우열이나 날씨의 인과 효과로 해석할 수 없다. 한국의 야간·우천 영상은 이번 표본에 없다.

- [원주시 도로주행](https://commons.wikimedia.org/wiki/File:2020-04-16_원주시_도로주행.webm) 공개 사용 자료, 10·60·120초부터, korea.webm
- [Bolide 9-22-24](https://commons.wikimedia.org/wiki/File:Bolide_9-22-24.webm), WoodJesus, [저작자 표시 4.0](https://creativecommons.org/licenses/by/4.0/), 0초부터, bolide.webm
- [Driving under rain - Doha, Qatar](https://commons.wikimedia.org/wiki/File:Driving_under_rain_-_Doha,_Qatar.webm), Muhammad Basheer, [저작자 표시 3.0](https://creativecommons.org/licenses/by/3.0/), 10·55·120초부터, rain.webm

## 4. 대체 추론

[콤마 2 운영체제 빌드](https://github.com/commaai/eon-neos-builder/blob/46a391bf1bfff69e15e0fb13c05cfb5a2eacc0e4/devices/eon/build_android.sh)는 [빌드 목록](https://github.com/commaai/android/blob/repeatable-build-mindroid/default.xml)의 [안드로이드 6.0.1 및 규격 23](https://github.com/commaai/android_build/blob/e0e8a6ecb8746066c4fbc7a2b47f9fafc58e7c78/core/version_defaults.mk)을 사용한다. 보유 기기의 버전은 확인하지 못했다.

[안드로이드용 추론 라이브러리](https://onnxruntime.ai/docs/build/android.html)로 원주 10초부터 32장에 대해 모델마다 상태를 갱신하며 파일로 추론했다. 노트북의 같은 모델과 32×2,580개 수치를 비교했다. 안드로이드 배포 파일의 최소 규격은 [1.22.0](https://repo.maven.apache.org/maven2/com/microsoft/onnxruntime/onnxruntime-android/1.22.0/)이 24이고 [1.20.0](https://repo.maven.apache.org/maven2/com/microsoft/onnxruntime/onnxruntime-android/1.20.0/)은 21이었다.

| 가상 기기와 라이브러리 | 최신 원본 / 경량화 평균 추론 시간 | 노트북 대비 전체 상대 오차 |
|---|---:|---:|
| 규격 35, x86_64, 1.22.0 | 37.6 / 71.9밀리초 | 0.0155% / 0.0173% |
| 규격 35, ARM64 명령어 변환, 1.22.0 | 129.9 / 321.3밀리초 | 0.0155% / 0.0175% |
| 규격 23, x86_64, 1.20.0 | 44.7 / 62.7밀리초 | 0.0357% / 0.0266% |

규격 23의 ARM64 실행 파일도 연결했지만 해당 가상 기기는 x86 계열만 지원했다. 동일 운영체제 규격과 실제 ARM64 하드웨어를 함께 확인한 시험은 없다. 단발성 평균이고 영상 전처리, 기기 발열, 동시 프로세스 부하는 제외됐다. 실시간 실행이나 차량 적용 근거로 사용할 수 없다.

## 재현 절차

[기존 파이썬 환경](PERCEPTION.md)에서 위 영상과 latest.onnx, dense.onnx를 같은 자료 폴더에 준비한다. 영상과 모델은 저장소에 포함하지 않는다. 임시 출력은 전용 폴더만 사용한다.

~~~powershell
python io_bridge.py $lab "$lab/project_video.mp4" 64
python weather_compare.py $lab
python android_reference.py reference $lab
~~~

안드로이드 배포 압축을 별도 폴더에 풀고 안드로이드 개발 도구 28.2.13676358의 컴파일러로 빌드한다. 규격 23 예시다. 가상 기기 시험은 대상에 맞게 aarch64를 x86_64로, arm64-v8a를 x86_64로 바꾼다.

~~~powershell
& "$ndk/clang++.exe" --target=aarch64-linux-android23 -std=c++17 -O2 -static-libstdc++ "-I$ort/headers" android_replay.cc "-L$ort/jni/arm64-v8a" '-Wl,-rpath,$ORIGIN' -lonnxruntime -o replay
~~~

독립 시험 환경의 빈 작업 폴더에 실행 파일과 같은 구조의 libonnxruntime.so, 입력과 두 모델을 둔다. 차량 프로그램과 연결하지 않는다.

~~~sh
LD_LIBRARY_PATH=. ./replay latest.onnx input.raw latest.f32
LD_LIBRARY_PATH=. ./replay dense.onnx input.raw dense.f32
~~~

두 결과를 노트북의 참조 파일이 있는 폴더로 옮기고 python android_reference.py check 명령 뒤에 해당 폴더를 지정한다.

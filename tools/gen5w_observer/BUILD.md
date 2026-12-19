# 콤마 2 개발판 빌드

윈도우 검사는 기기용 전체 빌드의 일부다. 원본 [빌드 설정](../../SConstruct)과 [모델 변환](../../selfdrive/modeld/SConscript)은 기기 안드로이드 라이브러리, 그래픽 장치와 실행 가능한 대상 컴파일러를 요구한다. [운영체제 목록](../../selfdrive/hardware/eon/neos.json)의 내려받기 주소는 조사 시 404였다. 임의의 대체 이미지로 설치하지 않았다.

## 윈도우에서 재검사

저장소 옆 c2-build-lab 폴더에 별도 환경을 둔다. 안드로이드 개발 도구와 윈도우용 깃 기본 설치 기준이다. 아래 준비는 새 폴더에서 최초 한 번만 수행한다.

~~~powershell
$lab = Join-Path (Split-Path (Get-Location)) c2-build-lab
$py = "$lab/venv/Scripts/python.exe"
uv venv --python 3.11 "$lab/venv"
uv pip install --python $py -r tools/gen5w_observer/host-requirements.txt
git clone -b v4.3.5 --depth 1 https://github.com/zeromq/libzmq "$lab/libzmq"
$cm = "$env:LOCALAPPDATA/Android/Sdk/cmake/3.22.1/bin"
$ndk = "$env:LOCALAPPDATA/Android/Sdk/ndk/28.2.13676358"
& "$cm/cmake.exe" -G Ninja -S "$lab/libzmq" -B "$lab/zmq-build" "-DCMAKE_MAKE_PROGRAM=$cm/ninja.exe" "-DCMAKE_TOOLCHAIN_FILE=$ndk/build/cmake/android.toolchain.cmake" -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-24 -DWITH_LIBSODIUM=OFF -DBUILD_TESTS=OFF -DWITH_DOCS=OFF -DBUILD_SHARED=OFF -DBUILD_STATIC=ON -DENABLE_DRAFTS=OFF -DCMAKE_BUILD_TYPE=Release
& "$cm/cmake.exe" --build "$lab/zmq-build" --target libzmq-static -j 3
~~~

반복 검사는 저장소 루트에서 다음을 실행한다.

~~~powershell
& ../c2-build-lab/venv/Scripts/python.exe tools/gen5w_observer/check_host.py *> ../c2-build-lab/host.log
$LASTEXITCODE
~~~

커밋된 소스만 임시 폴더에 풀고 심볼릭 링크는 복사로 대체한다. 파이썬 전체 문법 검사 뒤 임시 사본만 대상 구조와 도구 경로에 맞춰 바꾼다. 그래픽 변환을 제외하고 빌드 명령 생성을 확인한다. 별도로 소스 9개를 안드로이드 64비트 ARM용으로 컴파일하고 그중 하나를 공유 라이브러리로 연결한다. 새 개발 도구와 겹치는 로그 선언은 해당 검사에서만 조정한다. 기기 호환성이나 전체 연결은 판정하지 않는다.

## 기기용 원본 전체 빌드

기기에서 검증 전이다. 정상 설치된 운영체제 20과 차량에서 분리한 정차 시험 환경이 필요하다. 깃 보관 파일을 빈 전용 폴더에 풀어 링크와 권한을 보존한다. 실행 중인 주행 프로그램 폴더는 사용하지 않는다. 기기에서 다음과 같이 실행한다.

~~~bash
cd /data/c2-build-test
bash tools/gen5w_observer/build_device.sh
~~~

기기와 정차 상태, 도구, 그래픽 장치를 확인할 수 없으면 중단한다. 기본 빌드에서 모델 변환을 켜고 화면, 주행 인식, 운전자 인식 실행 파일과 변환 모델을 검사한다. 설치, 주행 프로그램 실행, 펌웨어 기록, 재부팅은 하지 않는다.

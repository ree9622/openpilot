# 국내 K5 DL3 Gen5W 260902 도로·경로 관측

2026-12-19 공개 소스와 차량 제보를 확인했다. 대상은 국내 K5 DL3, Gen5W `DL3.KOR.S5W_M.V039.001.260902`다. 이번 확인은 차량에 접속하지 않은 상태에서 진행했다.

## 가능한 범위

| 얻으려는 값 | 확인한 근거 | 대상 차량에서 남은 확인 |
|---|---|---|
| 순정 안내 단계 | 순정 계기판 호출 및 공개 로그 수집기에 회전, 차로, 다음 회전 거리, 남은 거리·시간이 있다. | 실제 기록 여부, 단위·무효 값, 취소·재탐색 시 수명 |
| 순정 전방 도로 구간·분기 | 수집기가 ADASIS 계열의 위치·세그먼트·분기·속성 로그를 고른다. 같은 안내 범위 안에서 위치와 전방 구간을 대조할 후보가 있다. | 어떤 프레임이 나오는지, 같은 경로 인덱스와 오프셋이 어떻게 이어지는지 |
| 현재 차량이 올라선 순정 지도 도로 ID | MnSoft 엔진 내부에서 `parcel`, `link`, `direction`을 읽는 공개 구현이 있고 국내 DN8/DL3 260902용 엔진 해시도 등록돼 있다. | 대상 차량에서 엔진 해시 일치와 위치 판정 확인. 기본 계기판 로그에는 없고 아래 별도 진단 모드에서는 제공자가 게시해야 읽힌다. |
| 네이버 지도 회전·차로 안내 | Android Auto 또는 CarPlay 투영 데이터가 계기판에 전달되는 코드와 DL3 HUD 표시 제보가 있다. | 연결 방식별 앱 안내 발생, 취소·재탐색, 동시에 보이는 순정 경고의 출처 |
| 목적지까지 전체 경로 좌표열과 순서대로 이어진 도로 ID | 살펴본 계기판 로그, 투영 수신부, 현재 링크와 인접 노드를 읽는 코드에는 전체 안내 경로를 내보내는 계약이 없다. | 실차에서 부분 전방 정보 외에 별도 읽기 전용 경로가 확인되기 전까지 미확인 |

## 순정 로그

- USB 수집기는 `logcat -v time`의 `MM-DD HH:MM:SS.mmm <등급>/<태그>( <PID>): <내용>`을 받아 `tbt.txt`에 `MM-DD HH:MM:SS.mmm <종류> <내용>`을 저장한다. `S`는 순정 관찰 훅, `C`는 `ClusterService`, `N`은 `NavigationCluster`, `P`는 휴대전화 안내, `L`은 지명·위치 등, `V`는 차량 상태, `G`는 위치 계열이다. `1-passes.txt`의 버퍼 누락·시각 역행과 `0-summary.txt`의 건수·상한을 함께 본다. `tags.txt`는 태그별 건수다. [로그 분류](https://github.com/StopDragon/korea-projection/blob/84138b49dcbb11b0a085027f3c3eb3eb9d05350b/usb-tbtlog/NEMESIS.sh#L93-L106) · [회차와 출력 파일](https://github.com/StopDragon/korea-projection/blob/84138b49dcbb11b0a085027f3c3eb3eb9d05350b/usb-tbtlog/NEMESIS.sh#L367-L401)
- Korea Projection 1.8.2 무선 모드 2.4.11의 순정 훅은 `S tbt icon … side … dir … distErr … combi … unit … bar … barErr … dist …`를 만든다. `icon`은 표시 종류, `side`는 주변 갈래 비트, `dir`은 방향, `dist`는 회전까지의 거리 후보, `unit`은 거리 단위 코드, `bar`는 표시 단계다. 오류·무효 표시는 함께 해석한다. 같은 회전에서 거리만 바뀌면 이 줄을 반복하지 않고 내비 프로세스당 회전 400줄 상한이 있다. `S sub info`에는 남은 거리·시간과 형식, `S remain dis`에는 잔여 거리와 단위, `S lanes`에는 차로 프레임, `S hud list`에는 회전 목록의 짧은 머리와 길이가 있다. [한국판 순정 훅](https://github.com/StopDragon/HMG-API/blob/85263cc4db685c7142b178c8a94ae8a4f9abdee1/mods/wireless-carplay-aa/src/hmgapi/mods/wireless/StockLog.java#L24-L130) · [HMG-API 계기판 호출표](https://github.com/Open-HMG/HMG-API/blob/81d986434cd53c1859bf5d08e53b460b80e37a94/docs/hook-points.md#L95-L123)
- `G STD_POS_P`는 허용 목록의 숫자 `offset`, `pathIndex`, `positionAge`, `positionProbability`, `positionIndex`, `rangeAvgSpeed`, `currentLane`, `positionConfidence`, `relativeHeading`을 보존한다. `offset`과 `pathIndex`는 같은 전방 안내 범위의 위치·가지 연결 후보로 취급한다. `C updateSTD_SEG_E*`와 `C updateSTD_STUB_E*`는 프레임 이름과 로그에 실제 있는 이름·숫자 쌍 최대 40개를 보존한다. 문서만으로 그 쌍에 식별자가 실제 들어오거나 순정 지도 전체에서 유일하다고 판단할 수 없다. `L updateSTD_PROSHORT/PROLONG_E*`와 교차로·목적지 이름은 원문을 담을 수 있으므로 공유용 수집에서 제외한다. [숫자 필터](https://github.com/StopDragon/korea-projection/blob/84138b49dcbb11b0a085027f3c3eb3eb9d05350b/usb-tbtlog/NEMESIS.sh#L120-L131) · [프레임별 처리](https://github.com/StopDragon/korea-projection/blob/84138b49dcbb11b0a085027f3c3eb3eb9d05350b/usb-tbtlog/NEMESIS.sh#L183-L229)
- 미국 아이오닉 5 공개 조사에서 ADASIS 분기는 Android Auto 15회 회전 중 3곳에서만 인근 옆길과 대응했다. 이 결과는 제한된 로그의 분기 정보 범위를 보여 주며, 국내 K5의 정확도는 별도다. 단속 프레임에 거리 막대도 들어가므로 막대 값이나 프레임 호출만으로 카메라를 판정할 수 없다. [분기 사례](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/docs/intersections.md) · [거리 막대와 단속 프레임](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/docs/cluster-turns.md)

## MnSoft 도로 식별자

`projection-tbt` 최신 확인본 `e68c6a9`의 `NaviGraph`는 `com.mnsoft.navi`에서 현재 지도에 맞춰진 `parcel`(지도 구획 ID), `link`(구획과 함께 쓰는 도로 링크 ID), `direction`(링크의 시작점 또는 끝점 방향), 링크 내 이동 거리와 전체 길이, 고가·지하 속성을 읽는다. 인접 노드의 행에는 각 도로 링크와 첫 두 점·마지막 두 점이 있다. 공개 로그는 길이·이동 거리·각도 등으로 제한하고, 투영 쪽에 답할 때도 질문 토큰·회전 ID·갈래 비트·거리만 보낸다. 순정 내비가 자체 경로 없이 지도 위 위치를 맞추는 동안에도 이 경로를 연구했다. 지도 판이 바뀐 뒤 ID가 유지되는지, 다른 제공자의 지도 링크와 대응하는지는 확인되지 않았다. [프로필과 출력 정책](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/projection-tbt/src/hmgapi/mods/tbt/NaviGraph.java#L20-L48) · [응답 인자](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/projection-tbt/src/hmgapi/mods/tbt/NaviGraph.java#L175-L182) · [현재 링크와 노드 행](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/projection-tbt/src/hmgapi/mods/tbt/NaviGraph.java#L232-L295)

위 `projection-tbt` 연구판의 그래프 프로필은 미국 아이오닉 5 NEEV23 260507 한 개이며, 엔진 MD5가 다르면 해당 진단을 건너뛴다. 원류 `ch0iiih/HMG_Phone_Projection_TBT`에는 국내 `lx2-260902`, `dn8-dl3-260902`용 SHA-256 프로필과 `GetParcelId`, `GetLinkId`를 읽는 코드가 별도로 있다. 이는 국내 DL3 계열 구현 근거다. 대상 차량의 파일 해시와 일치하는지, 실제 유효한 현재 링크를 내는지는 관측하지 않았다. 최신 공개 연구판과 Korea Projection 1.8.2의 구성 또한 서로 다르다. [프로필 거절 조건](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/projection-tbt/src/hmgapi/mods/tbt/NaviGraph.java#L119-L129) · [국내 엔진 프로필](https://github.com/ch0iiih/HMG_Phone_Projection_TBT/blob/7364f624e5b255019bd4876631ee1ce3d9dccdff/src/EngineProfiles.java#L3-L8) · [엔진 읽기 항목](https://github.com/ch0iiih/HMG_Phone_Projection_TBT/blob/7364f624e5b255019bd4876631ee1ce3d9dccdff/navigation-api/native/abi-manifest.json) · [한국판 무선 모드 대응표](https://github.com/StopDragon/korea-projection/blob/84138b49dcbb11b0a085027f3c3eb3eb9d05350b/hmgapi-mod/README.md)

## 네이버 지도 투영

- Android Auto는 GPM의 투영 안내에서 회전 사건·방향·각도·번호를 읽는다. HMG-API의 `aa_navigation_message`에는 유형과 바이트가 있고, `0x8006`은 목적지·충전 경유지 등이 포함될 수 있는 안내 상태, `0x8007`은 다음 회전 거리·시간이다. `AaTurns`의 `turnId`는 회전이 바뀔 때 올라가는 내부 번호다. 휴대전화에서 온 안내와 순정 도로 그래프를 매칭한 결과는 출처를 따로 표시한다. [HMG-API 투영 이벤트](https://github.com/Open-HMG/HMG-API/blob/81d986434cd53c1859bf5d08e53b460b80e37a94/core/runtime/java/hmgapi/hook/ProjectionHooks.java#L13-L26) · [회전의 내부 번호](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/projection-tbt/src/hmgapi/mods/tbt/AaTurns.java#L95-L117)
- CarPlay는 iAP2 안내 알림 `120`(상태), `121`(회전), `122`(차로)를 받는다. 회전 목록의 인덱스와 ID는 해당 투영 안내의 문맥에서 쓰인다. 안내 앱 이름이나 세션 전환은 출처를 대조하는 단서다. 공개 DL3 260902 제보에는 네이버 지도 HUD 표시 성공과 다른 차량의 무선 CarPlay 연결 실패가 함께 있다. HUD 표시 성공이 네이버 지도 내부 도로 ID나 전체 경로의 수신을 입증하지는 않는다. [CarPlay 알림과 처리](https://github.com/Open-HMG/projection-tbt/blob/e68c6a9bba22cee4b2e1f160bf7412df1d5d7b1c/projection-tbt/src/hmgapi/mods/tbt/dipo/Dipo.java#L49-L51) · [HUD 표시 제보](https://github.com/StopDragon/korea-projection/issues/130#issuecomment-7282553779) · [별도 차량 연결 실패 제보](https://github.com/StopDragon/korea-projection/issues/130#issuecomment-7456364894)

## 실차 대조

1. 정차한 상태에서 차량 내비 소프트웨어와 이미 설치된 네메시스·모드 판을 확인한다. 기존 승인된 읽기 전용 수집 경로에서 준비 신호와 이벤트가 실제로 오는지 본다. 그래프 연구는 이미 허용된 방식으로 확인한 엔진 해시가 국내 프로필과 일치할 때만 다음 검증 후보로 삼는다. 해시 일치만으로 실차 작동을 확정하지 않는다.
2. 같은 짧은 공개 구간에서 안내 꺼짐, 순정 안내만, 네이버 지도 Android Auto만, 네이버 지도 CarPlay만을 가능한 연결별로 대조한다. 정차 중에 안내를 시작·취소하고 갈림길·재탐색·도착 구간은 기존 안전한 운행에서 관찰한다. 기기 조작은 정차 후에 한다. 개인 목적지, 주소, 원문, 좌표는 공유용 기록에 남기지 않는다.
3. 최소 자료는 모드, 상대 시각, 로그 종류, 함수, 허용 필드의 존재·수치, 신호가 없어진 구간이다. `pathIndex`와 `offset`은 같은 원천·안내 구간에서만 연결하고 재탐색이나 취소 전후에 재사용되는지 확인한다. 향후 내부 링크를 실측할 수 있으면 같은 지도 판에서 동일 구간 재주행과 반대 방향, 분기 전후를 대조하고 외부 공유에는 직접 ID를 빼고 세션 내 일치 횟수만 남긴다.
4. [현 관측기](NavProbe.java)는 `ClusterService`의 경고·속도·회전과 일부 휴대전화 안내 줄만 허용한다. ADASIS 및 엔진 링크는 현재 수집 범위 밖이다. 현 관측기에 유효 이벤트가 없으면 모드·타임스탬프·로그 버퍼·권한을 확인하고, 대상 기기에서 해당 데이터가 없다고 단정하지 않는다. 순정 정보와 투영 정보를 차량 제어 입력으로 사용하지 않는다.

## 120초 도로 진단

[공개 자료 발행부](https://github.com/ch0iiih/HMG_Phone_Projection_TBT/blob/7364f624e5b255019bd4876631ee1ce3d9dccdff/src/StockGraphNative.java#L137-L147)와 [필드 순서](https://github.com/ch0iiih/HMG_Phone_Projection_TBT/blob/7364f624e5b255019bd4876631ee1ce3d9dccdff/navigation-api/native/stock_graph_jni.c#L26-L28)를 기준으로 별도 판독기를 작성했다. 기존 한국형 투영 앱 단독으로 이 값을 발행한다는 근거는 없다. 교차로 요청이 있어야 자료가 생길 수 있다. 진단기는 요청을 강제하거나 다른 앱을 설치하지 않는다.

1. 정차 중 전용 빈 매체에 새 진단 압축 파일의 내용만 풀고 최상위에 빈 `ROAD-120S.txt`를 만든다. 기존 관측 표식과 함께 쓰지 않는다. 이름 변경 후 재실행하지 않으며 이미 기록이 있으면 덮어쓰지 않는다.
2. 네메시스가 실행하면 [RoadProbe.java](RoadProbe.java)가 약 2초 간격으로 최대 120초 동안 공개 설정 한 개를 읽고 매체의 `road.csv`에만 기록한다. 별도 수신기와 무선망은 필요 없다. 도로 번호도 동선 정보이므로 외부 공유하지 않는다.
3. ok 행은 시작 후 발행된 2.5초 이내의 표본이다. 지도 구획·도로 번호·방향·고가·하부 통과 속성·연결 개수와 연결 도로 쌍을 보존한다. 하부 통과 표시는 터널 확정값이 아니다. 연결 도로는 갈 수 있는 후보이며 안내 경로가 선택한 분기와 다르다.
4. absent는 값 없음, stale은 시작 전·미래·만료, source_error는 제공자 오류, invalid는 형식 불일치, unsupported_flags는 미확인 부호, read_error는 읽기 실패다. 빈 기록을 일반도로로 해석하지 않는다. 실차의 제공자 설치 여부, 읽기 권한, 엔진 일치 및 신호 유효성은 미검증이다.

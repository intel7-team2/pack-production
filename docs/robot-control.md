# 배터리 팩 라인 로봇 제어 작업 목록

Dec 3, 2026 · @James

## 개요

로봇 3대가 해야 할 일은 모두 6단계 시퀀스로 정해져 있어요. PLC가 단계 번호를 D201(R1), D251(R2), D301(측정·R3)에 올리고, HMI는 이 값을 보여 줘요. 로봇 프로그램은 이 단계와 PLC 신호에 맞춰 짜면 돼요.

| 로봇 | 스테이션 | 하는 일 | 단계 번지 | 상태 번지 |
| --- | --- | --- | --- | --- |
| R1 | 셀 투입 (HMI 01) | +/− 트레이에서 셀 4개를 집어 하우징 슬롯 A\~D에 번갈아 넣기 | D201 | D152 |
| R2 | 뚜껑 덮기 (HMI 02) | 매거진에서 자석 뚜껑을 집어 방향을 맞춰 하우징에 덮기 | D251 | D154 |
| R3 | 측정 후 분류 (HMI 03) | 전압 판정에 따라 끝단의 팩을 OK 또는 NG 트레이로 옮기기 | D301 | D157 |

- 기준 자료: `docs/process.md`, `docs/pack-line-report.html`, `hmi/HMI_IO_LIST_NORMAL.xlsx`, `hmi/HMI_IO_GXWorks2_DeviceComment_*.csv`, `3d-housing/README.md`.
- HMI와 3D 하우징은 **4셀 팩**(슬롯 A+, B−, C+, D−)으로 만들어져 있어요. `process.md`의 6셀 팩은 아직 반영되지 않았어요.
- 전압 검사는 HMI 기준으로 **안 A**(라인 위 측정 실린더와 아두이노)로 되어 있어요. 그래서 R2는 측정 스테이션으로 옮기는 일을 하지 않아요.
- 로봇 프로젝트 디바이스 대역은 0\~1999예요. HMI가 쓰는 M100\~M315, D100\~D609는 이 안에 있어요.

## PLC↔로봇 공통 인터페이스

로봇 3대는 모두 같은 규칙을 따라야 해요. 그런데 PLC와 로봇이 실제로 주고받는 핸드셰이크 신호(X/Y 번지)는 HMI 목록에 아직 없어요. 그래서 이 신호부터 정해야 해요.

**HMI에 이미 있는 공통 번지**

| 번지 | 이름 | 로봇 쪽에서 할 일 |
| --- | --- | --- |
| M110 | 로봇 R1\~R3 준비 | 로봇 3대가 모두 서보 ON, 원점, 자동 모드일 때 1이 되게 하기. 0이면 알람 M301 |
| M106 / M107 | 라인 운전 시작 / 정지 | 시작하면 로봇 자동 시퀀스 시작. 정지하면 지금 하던 사이클을 끝내고 대기 |
| M101 | 운전 중 | 로봇은 이 값이 1일 때만 자동 사이클 진행 |
| M300 | 비상정지(EMG) | 로봇 즉시 정지. 해제 후 리셋(M141)이 들어와야 재시작 |
| M141 | 알람 리셋 | 로봇 쪽 에러도 함께 해제 |
| M102 | 알람 발생 | 1이면 새 사이클을 시작하지 않기 |

**새로 정해야 할 핸드셰이크 (로봇마다 한 벌씩)**

| 방향 | 신호 | 뜻 |
| --- | --- | --- |
| 로봇 → PLC | READY | 서보 ON, 원점, 자동 모드 (M110의 재료) |
| PLC → 로봇 | START + 작업 번호 | 하우징이 스토퍼에 섰고 이 작업을 시작해도 됨 |
| 로봇 → PLC | BUSY | 동작 중 |
| 로봇 → PLC | 단계 번호 또는 단계 완료 | D201 / D251 / D301 값을 올리는 데 사용 |
| 로봇 → PLC | DONE | 작업 끝, 로봇이 컨베이어 밖으로 빠짐. 이 신호가 와야 스토퍼 하강 |
| 로봇 → PLC | ERROR + 에러 코드 | 파지 불량, 타임아웃 같은 알람의 원인 |
| PLC → 로봇 | 그리퍼 열기 / 닫기, 복구 위치 이동 | HMI 수동 버튼(M222\~M227 등)을 로봇에 전달 |

- 연결은 CC-Link로 할 예정이에요. 이 핸드셰이크 신호를 CC-Link 링크 디바이스(RX/RY, RWr/RWw) 중 어디에 둘지 함께 정해야 해요.
- 스토퍼 하강 인터록(M204)과 그리퍼 개방 안전 인터록(M245)은 로봇이 "하우징 밖으로 빠짐"을 알려 줘야 만들 수 있어요.

## R1 셀 투입

R1은 하우징 1개마다 셀 4개를 + 트레이와 − 트레이에서 번갈아 집어 슬롯 A(+), B(−), C(+), D(−)에 넣어요. 그러면 직렬 4S 팩이 돼요. 단계 번호는 D201에 올려요.

| 단계 (D201) | 로봇 동작 | 시작 조건 | 끝 조건 / 갱신할 번지 |
| --- | --- | --- | --- |
| 1 하우징 정지·감지 | 대기 위치에서 기다림 | M200 하우징 감지 = 1, M202 스토퍼 상승 = 1 | D200 하우징 번호 기록 |
| 2 A ← + 트레이 | + 트레이 D210번 칸에서 집어 슬롯 A에 넣기 | D208 + 잔량 > 0 | M201 파지 확인 후 놓기. D202 = 2, D208 −1, D212 비트 끄기 |
| 3 B ← − 트레이 | − 트레이 D211번 칸에서 집어 슬롯 B에 넣기 | D209 − 잔량 > 0 | D203 = 2, D209 −1, D213 비트 끄기 |
| 4 C ← + 트레이 | + 트레이에서 슬롯 C | D208 > 0 | D204 = 2 |
| 5 D ← − 트레이 | − 트레이에서 슬롯 D | D209 > 0 | D205 = 2, D206 투입 수량 = 4 |
| 6 송출 → Vision 1 | 대기 위치로 빠지고 DONE | 로봇이 하우징 밖으로 빠짐 | 스토퍼 하강 허용(M204), M230 R1 공정 완료 |

- 슬롯 상태(D202\~D205): 0 = 빈 칸, 1 = 넣는 중, 2 = 완료, 3 = 이상(!).
- 트레이는 + / − 각각 12칸이에요. 다음에 집을 칸은 D210 / D211, 남은 칸은 D212 / D213 비트맵으로 관리해요. 로봇에 칸 번호별 픽업 좌표 12개가 필요해요.
- 셀 구멍은 Ø19.0이고 입구에 C0.5 모따기가 있어요. 18650 셀은 최대 Ø18.6이라 틈이 0.2 mm 정도밖에 없어요. 넣는 위치를 정밀하게 티칭하고, 천천히 내려 넣어야 해요.
- 극성: A·C는 + 단자가 위, B·D는 − 단자가 위예요. 그래서 트레이마다 셀 방향이 정해져 있어야 해요.
- 그 다음 Vision 1이 4셀 유무(M210), 극성 패턴(M211), 들뜸·높이(M212)를 봐요. 종합 판정은 D216이에요. NG면 R2는 뚜껑을 덮지 않고 그냥 통과시켜요.

**R1 관련 알람**

| 알람 | 내용 | 로봇 쪽에서 할 일 |
| --- | --- | --- |
| M302 / M303 | + / − 트레이 잔량 없음 | 집기 전에 잔량 확인. 교체 확인 M220 / M221이 오면 D210·D211을 1로 초기화 |
| M304 | 하우징 정지 타임아웃 | 로봇 쪽은 없음 (컨베이어·센서) |
| M305 | 그리퍼 파지 불량 | 집은 뒤 M201 확인. 실패하면 재시도 횟수를 정하고 ERROR |
| M306 | Vision 1 극성 NG | 트레이 방향과 티칭 위치 점검 |

## R2 뚜껑 덮기

R2는 Vision 1이 PASS를 준 하우징에만 자석 뚜껑을 덮어요. 뚜껑은 측정 포켓 A+ / D−가 슬롯 A·D 위에 오도록 방향을 맞춰야 해요. NG 하우징은 덮지 않고 통과시켜요. 단계 번호는 D251에 올려요.

| 단계 (D251) | 로봇 동작 | 시작 조건 | 끝 조건 / 갱신할 번지 |
| --- | --- | --- | --- |
| 1 하우징 정지·감지 | 대기 | 하우징이 R2 스토퍼에 섬 | D250 하우징 번호 |
| 2 NG 표시 확인 (V1 PASS) | 동작 없음. NG면 6단계로 건너뜀 | M121 / D216 확인 | NG면 D154 = 2(통과) |
| 3 뚜껑 픽업 (매거진) | 매거진에서 뚜껑 집기 | D159 매거진 잔량 > 0 | M240 파지 확인, D253 = 1(뚜껑 보유), D159 −1 |
| 4 방향 맞춤 (A+ / D− 포켓) | 뚜껑을 하우징 위로 가져가 방향 맞추기 | — | M241 방향 일치, M242 위치 정렬 |
| 5 올려놓기·자석 체결 | 수직으로 내려 놓고 그리퍼 열기 | M245 그리퍼 개방 허용 | M243 4코너 자석 안착, D252 = 2(체결 완료), D253 = 0 |
| 6 송출 → Vision 2 | 대기 위치로 빠지고 DONE | — | M256 R2 공정 완료, 스토퍼 하강 |

- 뚜껑은 54 × 54 × 25 mm이고, 셀 윗부분을 18.7 mm 깊이로 덮어요. 그래서 기울어지게 내리면 셀에 걸려요. 하우징 바로 위에서 수직으로 내려야 해요.
- 본체와 뚜껑 모서리에 ×8 × 3 자석이 4개씩 있어요. 마지막 몇 mm는 자석이 당기므로, 그 높이에서 그리퍼를 열어도 됩니다. 열 높이는 실물로 확인해야 해요.
- 뚜껑을 180° 돌려 놓으면 포켓이 B·C 위로 가서 전압 측정이 틀어져요. 매거진에 뚜껑을 한 방향으로만 넣게 만드는 게 가장 간단해요.
- 그 다음 Vision 2가 뚜껑 유무(M246), 방향(M247), 들뜸(M248), 기울기(M249)를 봐요. 종합 판정은 D256이에요.

**R2 관련 알람**

| 알람 | 내용 | 로봇 쪽에서 할 일 |
| --- | --- | --- |
| M307 | 뚜껑 매거진 잔량 없음 | 픽업 전에 D159 확인 |
| M308 | R2 뚜껑 파지 불량 | 집은 뒤 M240 확인. 실패하면 ERROR |
| M309 | Vision 2 들뜸·기울기 NG 연속 | 놓는 위치와 그리퍼 여는 높이 재티칭 |

## 측정 스테이션과 R3 분류

측정은 로봇이 아니라 PLC가 실린더와 아두이노로 해요. R3는 그 판정 결과를 받아 라인 끝의 팩을 OK 또는 NG 트레이로 옮기기만 하면 돼요.

**측정 스테이션 순서 (PLC, D301)** — R3가 기다리는 동안 일어나는 일

1. 하우징 정지·감지 (M260, 측정 스토퍼 M261)
2. NG 표시 확인. 앞에서 NG면 측정을 건너뛰고 D156 = 4(생략)
3. 실린더 하강·안정화 (M262, 안정화 시간 D132). 포고핀이 뚜껑 포켓 A+ / D−에 닿음
4. 아두이노 측정 요청 M263 → 완료 M264, 전압 D158
5. 0 V면 재접촉 1회 (D134, D303)
6. 실린더 상승(M123) 후 송출. 판정 결과는 D306

판정 기준은 HMI에서 입력하는 D130(하한)과 D131(상한)이에요. 값은 V × 100으로 저장해요. 4S 팩은 14.4\~16.8 V예요.

**R3 분류 동작**

| 순서 | 로봇 동작 | 조건 / 사용할 번지 |
| --- | --- | --- |
| 1 | 대기 | M267 끝단 감지 = 1이 되면 시작 |
| 2 | 판정 읽기 | D312 끝단 현재 판정 (1 = OK, 2 = NG) |
| 3 | 팩 집기 | M265 팩 파지 확인 |
| 4 | OK 또는 NG 트레이 빈 칸에 놓기 | D162 / D163 여유 칸 > 0. 놓을 칸 번호는 D160 / D161 적재 수량으로 계산 |
| 5 | 대기 위치로 복귀하고 DONE | D310 직전 하우징, D311 직전 분류 결과, D157, 적재 수량 +1, M283 측정·R3 공정 완료 |

- 트레이가 꽉 차면 M115(여유) = 0이 돼요. 이때는 로봇이 집기 전에 멈춰야 해요. 작업자가 비운 뒤 M281 / M282를 누르면 적재 수량을 0으로 돌리고 다시 시작해요.
- OK·NG 트레이마다 칸 번호별 놓는 좌표가 필요해요. 칸 수는 아직 정해지지 않았어요.
- 팩은 뚜껑을 포함해 높이 81.4 mm, 외곽 54 × 54 mm예요. 뚜껑은 자석으로만 붙어 있어서, 뚜껑만 잡으면 빠져요. **본체를 잡아야 해요.**
- NG 팩 중 뚜껑을 안 덮은 것(Vision 1 NG)도 같은 자세로 집을 수 있는지 확인해야 해요.
- 알람 M315(R3 끝단 분류 타임아웃 또는 트레이 확인)은 집기 실패나 트레이 만재일 때 나요.

## 수동 조작과 복구

로봇마다 HMI 수동·복구 화면(R1-04, R2-04, R3-04)에 같은 버튼이 있어요. 로봇 프로그램은 이 버튼을 받아 동작하고, 중간에 멈춘 단계부터 다시 시작할 수 있어야 해요. 버튼은 수동 권한이 1일 때만 동작해요.

| 기능 | R1 | R2 | R3 | 로봇이 할 일 |
| --- | --- | --- | --- | --- |
| 수동 권한 (PLC → HMI) | M203 | M244 | M266 | 자동 정지 + 로봇 정지 상태일 때 1 |
| 그리퍼 열기 / 닫기 | M222 / M223 | M250 / M251 | M274 / M275 | 그리퍼만 열고 닫기. R2 열기는 M245 인터록 필요 |
| 복구 위치 이동 | M227 | M253 | — | 하우징과 부딪히지 않는 경로로 대기 위치에 가기 |
| 뚜껑 픽업 | — | M252 | — | 3단계 동작만 단독으로 실행 |
| OK / NG 위치 이동 | — | — | M276 / M277 | 들고 있는 팩을 해당 트레이로 |
| 현재 하우징 NG 지정 | M226 | M254 | M278 | 남은 동작을 건너뛰고 통과시키기 |
| 재개 단계 확인 | M228 | M255 | M279 | D201 / D251 / D301의 단계부터 자동 재개 |
| 공정 정지 | — | M257 (SIMPLE) | M280 | 지금 동작을 끝내고 대기 |

- 버튼은 모두 모멘터리(누를 때만 1)예요. 로봇 쪽에서는 상승 엣지에서 한 번만 동작하게 해야 해요.
- 재개를 하려면 로봇이 멈춘 단계, 보유 물체(R2는 D253), 다음에 집을 칸(D210, D211)을 기억해야 해요.
- 비상정지 후에는 바로 자동 재개하지 말고, 복구 위치 이동 → 재개 단계 확인 순서로만 다시 시작하게 해요.

## 파이썬으로 로봇 움직이기

> 실제로 쓰는 코드는 [`ROBOT/common.py`](../ROBOT/common.py)와 [`ROBOT/r1.py`](../ROBOT/r1.py)가 기준이다. 아래 예시는 처음 설계안이라 함수 이름과 번지가 다를 수 있다 (R1은 .150 래더 번지 M0·X101·Y20, 결과 워드 D401, 트레이 칸 D410~D413을 쓴다).

로봇마다 파이썬 프로그램을 하나씩 돌려요. 프로그램은 PLC와 로봇 사이에서 신호를 주고받으며 로봇을 움직여요. PLC 신호는 MC 프로토콜로 읽고 써요. Q03UDE 내장 이더넷과 `pymcprotocol` 라이브러리를 써요. 로봇은 제조사 파이썬 SDK로 움직여요. 로봇은 뉴로메카 Indy7이고(아래 Indy7 연결 참고), 로봇 쪽 코드는 `Robot` 클래스 한 곳만 바꾸면 되게 나눴어요.

```
[PLC Q03UDE] ←MC 프로토콜(이더넷)→ [PC: r1.py / r2.py / r3.py] ←로봇 SDK→ [R1 / R2 / R3]
                                         ↑
                    HMI 3대도 같은 PLC 번지(M·D)를 보고 있음
```

**준비**

- PC에 `pip install pymcprotocol neuromeka`를 실행해 두 라이브러리를 설치해요.
- GX Works2 → PLC 파라미터 → 내장 이더넷 포트 → 오픈 설정에 MC 프로토콜(TCP, 바이너리) 포트를 **로봇마다 하나씩** 열어요. 예: 5010, 5011, 5012.
- 같은 탭의 "RUN 중 쓰기 허용"을 켜요.
- 파이썬이 쓰는 번지(D201, D202 같은 단계·상태 값)는 래더에서 덮어쓰지 않게 해요.

**핸드셰이크 번지 (제안)**

아직 정해지지 않은 번지라서, 로봇 프로젝트 대역(0\~1999) 안의 빈 곳(M400번대)으로 제안해요. 확정되면 코드의 `HS` 표만 바꾸면 돼요.

| 신호 | 방향 | R1 | R2 | R3 | 뜻 |
| --- | --- | --- | --- | --- | --- |
| READY | 파이썬 → PLC | M400 | M420 | M440 | 로봇 연결됨, 서보 ON, 대기 위치 |
| START | PLC → 파이썬 | M401 | M421 | M441 | 하우징이 섰으니 작업 시작 |
| BUSY | 파이썬 → PLC | M402 | M422 | M442 | 동작 중 |
| DONE | 파이썬 → PLC | M403 | M423 | M443 | 작업 끝, 로봇이 빠짐 → 스토퍼 내려도 됨 |
| ERROR | 파이썬 → PLC | M404 | M424 | M444 | 에러. 코드는 아래 워드 |
| 에러 코드 | 파이썬 → PLC | D400 | D420 | D440 | 1 = 파지 실패, 2 = 트레이/매거진 없음, 3 = 타임아웃, 9 = 로봇 에러 |

한 사이클의 순서는 이렇게 돼요.

1. PLC가 START를 켜요.
2. 파이썬이 BUSY를 켜고 동작해요.
3. 동작이 끝나면 파이썬이 BUSY를 끄고 DONE을 켜요.
4. PLC가 START를 끄면 파이썬이 DONE을 꺼요.

### 공통 코드 (common.py)

세 로봇이 같이 쓰는 부분이에요. 여기서 하는 일은 세 가지예요.

- **PLC 클래스**: M·D 번지를 읽고 써요.
- **Robot 클래스**: 로봇 SDK를 감싸요.
- **Station 클래스**: START를 기다리다가 사이클을 돌리고, 수동 버튼과 비상정지를 처리해요.

각 로봇 파일은 `cycle()`(자동 동작)과 `buttons()`(수동 버튼)만 따로 만들면 돼요.

```python
# common.py
import time
import pymcprotocol

PLC_IP = "192.168.3.39"        # Q03UDE 내장 이더넷 IP로 바꾸기


class StationError(Exception):
    """로봇 작업 실패. code는 PLC 에러 코드 워드에 씀"""
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


class EmergencyStop(Exception):
    pass


class PLC:
    def __init__(self, port):
        self.mc = pymcprotocol.Type3E(plctype="Q")
        self.mc.setaccessopt(commtype="binary")
        self.mc.connect(PLC_IP, port)

    def bit(self, dev):
        return self.mc.batchread_bitunits(headdevice=dev, readsize=1)[0] == 1

    def set_bit(self, dev, on):
        self.mc.batchwrite_bitunits(headdevice=dev, values=[1 if on else 0])

    def word(self, dev):
        return self.mc.batchread_wordunits(headdevice=dev, readsize=1)[0]

    def set_word(self, dev, value):
        self.mc.batchwrite_wordunits(headdevice=dev, values=[int(value)])

    def wait_bit(self, dev, on=True, timeout=10.0):
        """dev가 on이 될 때까지 기다림. timeout=None이면 끝없이. 비상정지면 중단"""
        end = None if timeout is None else time.time() + timeout
        while end is None or time.time() < end:
            if self.bit("M300"):                    # 비상정지(EMG)
                raise EmergencyStop()
            if self.bit(dev) == on:
                return
            time.sleep(0.05)
        raise StationError(3, f"{dev} 대기 시간 초과")


class Robot:
    """로봇 제조사 SDK에 맞춰 이 클래스만 채우면 됨.
    pose = (x, y, z, rx, ry, rz), 단위 mm / deg, 로봇 베이스 좌표계"""
    def __init__(self, ip):
        ...                                  # SDK 연결, 서보 ON

    def move_j(self, pose, speed=50):        # 빠른 이동 (관절 보간), 도착할 때까지 대기
        ...

    def move_l(self, pose, speed=50):        # 직선 이동 (집기·놓기), 도착할 때까지 대기
        ...

    def grip(self, close):                   # True = 닫기, False = 열기
        ...

    def stop(self):                          # 즉시 정지
        ...

    def ok(self):                            # 서보 ON이고 에러 없으면 True
        return True


def up(pose, dz):
    """pose에서 z만 dz mm 올린 위치"""
    x, y, z, rx, ry, rz = pose
    return (x, y, z + dz, rx, ry, rz)


def grid_pose(p0, idx, pitch, cols):
    """트레이 1번 칸 p0에서 idx번째(1부터) 칸 위치. 줄은 x, 칸은 y 방향"""
    r, c = divmod(idx - 1, cols)
    x, y, z, rx, ry, rz = p0
    return (x + r * pitch, y + c * pitch, z, rx, ry, rz)


class Station:
    perm = None          # 수동 권한 번지 (R1 M203, R2 M244, R3 M266)
    step_dev = None      # 단계 번호 번지 (R1 D201, R2 D251)

    def __init__(self, plc, robot, hs, home):
        self.plc, self.robot, self.hs, self.home = plc, robot, hs, home
        self.resume_step = 1     # 다음 사이클을 몇 단계부터 시작할지
        self.prev = {}           # 버튼 이전 상태 (누른 순간 찾기용)

    # ---------- 각 로봇 파일에서 만드는 부분 ----------
    def cycle(self, start):
        raise NotImplementedError

    def buttons(self):
        return {}

    # ---------- 공통 동작 ----------
    def step(self, n):
        if self.step_dev:
            self.plc.set_word(self.step_dev, n)

    def resume(self):            # HMI "재개 단계 확인"
        if self.step_dev:
            self.resume_step = self.plc.word(self.step_dev)

    def pressed(self, dev):      # 버튼이 눌린 순간(상승 엣지)에만 True
        now = self.plc.bit(dev)
        was = self.prev.get(dev, False)
        self.prev[dev] = now
        return now and not was

    def manual(self):
        if self.perm and self.plc.bit(self.perm):
            for dev, action in self.buttons().items():
                if self.pressed(dev):
                    action()

    def run(self):
        self.robot.move_j(self.home)
        while True:
            try:
                self.plc.set_bit(self.hs["READY"], self.robot.ok())
                if self.plc.bit("M300"):
                    raise EmergencyStop()
                self.manual()
                if self.plc.bit("M101") and self.plc.bit(self.hs["START"]):
                    self.do_cycle()
                time.sleep(0.05)
            except EmergencyStop:
                self.robot.stop()
                self.plc.set_bit(self.hs["BUSY"], False)
                self.resume()                # 멈춘 단계 기억
                time.sleep(0.2)

    def do_cycle(self):
        hs = self.hs
        self.plc.set_bit(hs["ERROR"], False)
        self.plc.set_bit(hs["BUSY"], True)
        try:
            self.cycle(self.resume_step)
            self.resume_step = 1
            self.plc.set_bit(hs["DONE"], True)
        except StationError as e:
            print("에러:", e)
            self.resume()
            self.plc.set_word(hs["CODE"], e.code)
            self.plc.set_bit(hs["ERROR"], True)
        finally:
            self.plc.set_bit(hs["BUSY"], False)
        # PLC는 DONE 또는 ERROR를 보면 START를 끈다
        self.plc.wait_bit(hs["START"], on=False, timeout=None)
        self.plc.set_bit(hs["DONE"], False)
```

- 이동 함수(`move_j`, `move_l`)는 로봇이 도착할 때까지 기다리는 방식(블로킹)으로 만들어야 해요. 그래야 아래 코드가 순서대로 동작해요.
- 그리퍼 파지 센서(M201, M240, M265)는 PLC 입력에 물려 있다고 보고 썼어요. 로봇 컨트롤러 I/O에 물려 있다면 `Robot` 클래스에서 읽게 바꿔야 해요.

### Indy7 연결 (common.py의 Robot 클래스)

로봇은 뉴로메카 Indy7이에요. 뉴로메카 파이썬 패키지(`pip install neuromeka`)의 `IndyDCP3`로 로봇을 움직여요. `common.py`의 빈 `Robot` 클래스를 아래 코드로 바꾸면, r1\~r3.py는 고칠 게 없어요.

```python
# common.py — Robot 클래스 (Indy7)
from neuromeka import IndyDCP3
from neuromeka.enums import DigitalState      # ON = 1, OFF = 0

GRIP_DO_CLOSE = 1        # 그리퍼 "닫기" 솔레노이드를 물린 컨트롤 박스 DO 번호
GRIP_DO_OPEN = 0         # "열기" DO 번호. 단동 실린더라 하나만 쓰면 None
OP_IDLE, OP_MOVING = 5, 6   # get_robot_data()["op_state"] 값. Indy7에서 확인함 (대기 5, 이동 중 6)


class Robot:
    def __init__(self, ip):
        self.indy = IndyDCP3(robot_ip=ip, index=0)

    def _wait(self, timeout=60):
        """이동 명령은 바로 돌아오므로, 도착할 때까지 직접 기다림"""
        time.sleep(0.1)
        end = time.time() + timeout
        while time.time() < end:
            m = self.indy.get_motion_data()
            if m["is_target_reached"] and not m["is_in_motion"]:
                return
            if not self.ok():
                raise StationError(9, "로봇 정지 또는 에러 상태")
            time.sleep(0.05)
        raise StationError(3, "로봇 이동 시간 초과")

    def move_j(self, pose, speed=50):
        # IndyDCP3에는 작업 좌표로 가는 관절 보간 이동이 없어서 빠른 직선 이동으로 대신
        self.indy.movel(ttarget=list(pose), vel_ratio=speed, acc_ratio=100)
        self._wait()

    def move_l(self, pose, speed=50):
        # pose = [x, y, z, u, v, w] (mm, deg), speed = vel_ratio 1~100 %
        self.indy.movel(ttarget=list(pose), vel_ratio=speed, acc_ratio=100)
        self._wait()

    def grip(self, close):
        on, off = DigitalState.ON, DigitalState.OFF
        signals = [{'address': GRIP_DO_CLOSE, 'state': on if close else off}]
        if GRIP_DO_OPEN is not None:
            signals.append({'address': GRIP_DO_OPEN, 'state': off if close else on})
        self.indy.set_do(signals)

    def stop(self):
        self.indy.stop_motion()

    def ok(self):
        return int(self.indy.get_robot_data()["op_state"]) in (OP_IDLE, OP_MOVING)
```

**쓰기 전에 확인할 것**

- **프레임워크 버전**: `IndyDCP3`는 Indy Framework 3.x(Conty 3.x)용이에요. 이 라인의 로봇은 Conty 3.3이라서 그대로 쓰면 돼요.
- **op\_state 값**: 코드가 이동 중(MOVING)을 6으로 비교하는 것은 SDK 소스에서 확인했어요. 대기(IDLE) = 5도 1단계 시험에서 확인했어요. 다른 로봇에 쓸 때만 아래처럼 다시 확인해요. 로봇이 멈춰 있을 때 `print(indy.get_robot_data())`를 한 번 찍어 보고, 나온 값으로 `OP_IDLE`을 맞춰요.
- **좌표**: `ttarget`은 로봇 베이스 기준 \[x, y, z, u, v, w\]이고, 단위는 mm와 deg예요. 이 로봇에서 툴이 아래를 향할 때 자세는 약 (u, v, w) = (180, 0, 180)이에요(1단계 시험). 예시 코드의 (180, 0, 0)은 이 값으로 바꿔요. Conty에서 툴을 아래로 향하게 한 뒤 화면에 나오는 작업 좌표를 그대로 옮겨 적어요. TCP(그리퍼 끝) 설정도 Conty에서 먼저 해 두어야 해요.
- **속도**: `vel_ratio`는 1\~100 %이고 SDK 기본값은 15 %예요. 처음에는 코드의 speed 값을 모두 10 이하로 낮춰서 돌려요.
- **그리퍼**: 공압 그리퍼이고, DO0 = 열기, DO1 = 닫기로 배선돼 있어요. 닫을 때는 DO1 ON·DO0 OFF, 열 때는 DO0 ON·DO1 OFF로 두 신호를 항상 반대로 내보내요. 컨트롤 박스 DO에 물렸다고 보고 `set_do`를 썼어요. 툴 플랜지 쪽(엔드툴) DO에 물렸다면 `set_endtool_do`로 바꿔야 하는데, 이 함수의 입력 형식은 확인하지 못했어요.
- **관절 이동**: `move_j`도 직선 이동(`movel`)으로 해요. 먼 거리를 직선으로 가다 특이점에 걸리면 로봇이 멈춰요. 그러면 중간 경유점을 넣거나, 관절 각도로 티칭해서 `movej(jtarget=[...])`를 쓰면 돼요.
- **멈춤 후 복구**: 충돌 같은 이유로 로봇이 멈추면 `indy.recover()`로 풀어요.

### R1 셀 투입 (r1.py)

R1은 슬롯마다 같은 동작을 네 번 반복해요. 트레이에서 셀을 집고, 슬롯 위에서 아주 천천히 내려 놓아요. 트레이의 어느 칸을 집을지는 PLC의 D210 / D211(다음 칸)에서 읽고, 집은 뒤 잔량과 비트맵을 갱신해요.

```python
# r1.py — R1 셀 투입
import time
from common import PLC, Robot, Station, StationError, up, grid_pose

HS = dict(READY="M400", START="M401", BUSY="M402", DONE="M403", ERROR="M404", CODE="D400")

# ---- 티칭 값 (실물에 맞게 바꾸기) ----
HOME = (250, 0, 300, 180, 0, 0)           # 대기 위치
SLOT = {                                    # 하우징 슬롯 중심, 셀을 놓는 높이
    "A": (400, -10.5, 120, 180, 0, 0),
    "B": (400,  10.5, 120, 180, 0, 0),
    "C": (421,  10.5, 120, 180, 0, 0),
    "D": (421, -10.5, 120, 180, 0, 0),
}
TRAY_P0 = (150, -150, 80, 180, 0, 0)       # + 트레이 1번 칸에서 셀을 잡는 위치
TRAY_M0 = (150,  100, 80, 180, 0, 0)       # − 트레이 1번 칸
PITCH = 21.0                               # 트레이 칸 간격 (mm)
COLS = 4                                   # 12칸 = 3줄 × 4칸
APPROACH = 60                              # 집기·놓기 전에 위에서 멈추는 높이 (mm)

TRAY = {
    "+": dict(p0=TRAY_P0, rem="D208", next="D210", bits="D212"),
    "-": dict(p0=TRAY_M0, rem="D209", next="D211", bits="D213"),
}
ORDER = [   # (단계, 슬롯, 트레이, 슬롯 상태 번지)
    (2, "A", "+", "D202"),
    (3, "B", "-", "D203"),
    (4, "C", "+", "D204"),
    (5, "D", "-", "D205"),
]


class R1(Station):
    perm = "M203"
    step_dev = "D201"

    def cycle(self, start):
        if start <= 1:
            self.step(1)
            self.plc.wait_bit("M200", timeout=3)     # 하우징 감지
            self.plc.wait_bit("M202", timeout=3)     # 스토퍼 상승 확인
            for *_, sts in ORDER:
                self.plc.set_word(sts, 0)             # 슬롯 빈 칸으로 표시
            self.plc.set_word("D206", 0)

        for n, slot, tray, sts in ORDER:
            if n < start:
                continue                              # 재개할 때 끝난 슬롯은 건너뜀
            self.step(n)
            self.plc.set_word(sts, 1)                 # 넣는 중
            self.pick_cell(TRAY[tray])
            self.place_cell(SLOT[slot])
            self.plc.set_word(sts, 2)                 # 완료
            self.plc.set_word("D206", n - 1)          # 투입 완료 수량

        self.step(6)
        self.robot.move_j(self.home)                  # 하우징 위에서 빠짐 → DONE

    def pick_cell(self, t):
        if self.plc.word(t["rem"]) <= 0:
            raise StationError(2, "셀 트레이 비었음")
        idx = self.plc.word(t["next"])               # 다음에 집을 칸 1~12
        p = grid_pose(t["p0"], idx, PITCH, COLS)

        for _ in range(2):                            # 실패하면 한 번 더
            self.robot.grip(False)
            self.robot.move_j(up(p, APPROACH))
            self.robot.move_l(p, speed=20)
            self.robot.grip(True)
            time.sleep(0.3)
            self.robot.move_l(up(p, APPROACH), speed=20)
            if self.plc.bit("M201"):                 # 그리퍼 파지 센서
                break
        else:
            raise StationError(1, "셀 파지 실패")

        self.plc.set_word(t["rem"], self.plc.word(t["rem"]) - 1)
        self.plc.set_word(t["next"], idx + 1)
        bits = self.plc.word(t["bits"])
        self.plc.set_word(t["bits"], bits & ~(1 << (idx - 1)))   # 집은 칸 비트 끄기

    def place_cell(self, s):
        self.robot.move_j(up(s, APPROACH))
        self.robot.move_l(up(s, 5), speed=30)
        self.robot.move_l(s, speed=5)                 # 틈 0.2 mm → 아주 천천히
        self.robot.grip(False)
        time.sleep(0.3)
        self.robot.move_l(up(s, APPROACH), speed=20)

    def refill(self, k):                             # 트레이 교체 확인 버튼
        t = TRAY[k]
        self.plc.set_word(t["rem"], 12)
        self.plc.set_word(t["next"], 1)
        self.plc.set_word(t["bits"], 0x0FFF)         # 12칸 모두 있음

    def set_ng(self):                                # 현재 하우징 NG 지정
        self.resume_step = 6                          # 남은 슬롯은 건너뛰고 송출

    def buttons(self):
        return {
            "M222": lambda: self.robot.grip(False),   # 그리퍼 열기
            "M223": lambda: self.robot.grip(True),    # 그리퍼 닫기
            "M227": lambda: self.robot.move_j(self.home),  # 복구 위치 이동
            "M226": self.set_ng,
            "M228": self.resume,                      # 재개 단계 확인
            "M220": lambda: self.refill("+"),
            "M221": lambda: self.refill("-"),
        }


if __name__ == "__main__":
    R1(PLC(5010), Robot("192.168.0.11"), HS, HOME).run()
```

- 슬롯 좌표 4개는 셀 간격 21 mm를 기준으로 한 예시예요. 실제로는 하우징을 놓고 슬롯마다 티칭한 값을 넣어요.
- 셀을 놓는 `move_l(s, speed=5)`가 가장 중요해요. 구멍 입구 모따기(C0.5) 덕분에 조금 빗나가도 들어가지만, 빠르게 내리면 걸려요.
- 슬롯은 A(+) → B(−) → C(+) → D(−) 순서로 넣어요. 두 트레이의 셀 방향이 다르기 때문에, 로봇은 셀을 뒤집을 필요가 없어요.

### R2 뚜껑 덮기 (r2.py)

R2는 먼저 Vision 1 판정(D216)을 보고, NG면 아무 동작 없이 끝내요. PASS면 매거진에서 뚜껑을 집어 하우징 위에서 방향과 위치를 확인해요. 그다음 자석이 당기는 높이까지 내려서 그리퍼를 열어요.

```python
# r2.py — R2 뚜껑 덮기
import time
from common import PLC, Robot, Station, StationError, up

HS = dict(READY="M420", START="M421", BUSY="M422", DONE="M423", ERROR="M424", CODE="D420")

# ---- 티칭 값 (실물에 맞게 바꾸기) ----
HOME = (250, 0, 300, 180, 0, 0)
MAG_TOP = (100, 250, 200, 180, 0, 0)   # 매거진이 가득 찼을 때 맨 위 뚜껑을 잡는 위치
MAG_MAX = 6                             # 매거진에 들어가는 뚜껑 수
LID_H = 25.0                            # 뚜껑 높이 = 한 장씩 내려가는 양 (mm)
PLACE = (410, 0, 150, 180, 0, 0)       # 뚜껑이 하우징에 완전히 앉았을 때 그리퍼 위치
RELEASE_DZ = 4.0                        # 이 높이(mm)에서 그리퍼를 열면 자석이 당겨 앉힘
APPROACH = 60


class R2(Station):
    perm = "M244"
    step_dev = "D251"

    def cycle(self, start):
        if start <= 1:
            self.step(1)
            self.plc.set_word("D252", 0)                 # 자석 체결: 대기

        if start <= 2:
            self.step(2)
            if self.plc.word("D216") != 1:              # Vision 1 NG
                self.plc.set_word("D154", 2)            # R2 상태: 통과
                self.step(6)
                return                                  # 덮지 않고 끝 (로봇은 그대로 대기 위치)

        if start <= 3:
            self.step(3)
            self.pick_lid()

        if start <= 4:
            self.step(4)
            self.robot.move_j(up(PLACE, APPROACH))      # 하우징 바로 위
            self.plc.wait_bit("M242", timeout=3)        # 하우징 위 위치 정렬
            if not self.plc.bit("M241"):               # 뚜껑 방향 (포켓 A·D 위)
                raise StationError(1, "뚜껑 방향 불일치")

        if start <= 5:
            self.step(5)
            self.plc.set_word("D252", 1)                 # 체결 진행 중
            self.robot.move_l(up(PLACE, RELEASE_DZ), speed=10)   # 수직으로 천천히
            self.plc.wait_bit("M245", timeout=3)        # 그리퍼 개방 허용
            self.robot.grip(False)
            time.sleep(0.3)
            self.robot.move_l(up(PLACE, APPROACH), speed=20)
            self.plc.set_word("D253", 0)                 # 보유 물체 없음
            self.plc.wait_bit("M243", timeout=3)        # 4코너 자석 안착
            self.plc.set_word("D252", 2)                 # 체결 완료

        self.step(6)
        self.robot.move_j(self.home)

    def pick_lid(self):
        n = self.plc.word("D159")                        # 매거진 잔량
        if n <= 0:
            raise StationError(2, "뚜껑 매거진 비었음")
        p = up(MAG_TOP, -(MAG_MAX - n) * LID_H)          # 많이 썼을수록 아래에서 집음
        self.robot.grip(False)
        self.robot.move_j(up(p, 40))
        self.robot.move_l(p, speed=20)
        self.robot.grip(True)
        time.sleep(0.3)
        self.robot.move_l(up(p, 40), speed=20)
        if not self.plc.bit("M240"):                   # 뚜껑 그리퍼 파지
            raise StationError(1, "뚜껑 파지 실패")
        self.plc.set_word("D253", 1)                     # 보유 물체: 뚜껑
        self.plc.set_word("D159", n - 1)

    def open_gripper(self):                              # 수동 열기는 인터록이 허용할 때만
        if self.plc.bit("M245"):
            self.robot.grip(False)
            self.plc.set_word("D253", 0)

    def set_ng(self):
        self.resume_step = 6

    def buttons(self):
        return {
            "M250": self.open_gripper,
            "M251": lambda: self.robot.grip(True),
            "M252": self.pick_lid,                      # 뚜껑 픽업만 따로
            "M253": lambda: self.robot.move_j(self.home),
            "M254": self.set_ng,
            "M255": self.resume,
        }


if __name__ == "__main__":
    R2(PLC(5011), Robot("192.168.0.12"), HS, HOME).run()
```

- `RELEASE_DZ`는 실물로 맞춰야 해요. 뚜껑을 손으로 천천히 내려 보고, 자석이 당기기 시작하는 높이를 재서 넣으면 돼요.
- 매거진 픽업 위치 계산은 뚜껑을 위로 쌓아 두는 구조를 가정했어요. 뚜껑이 아래로 내려오는 구조(중력식)라면 `p = MAG_TOP` 하나로 충분해요.
- 뚜껑을 놓기 전에 방향(M241)을 확인하기 때문에, 방향이 틀리면 놓지 않고 에러(코드 1)로 멈춰요.

### R3 분류 (r3.py)

R3는 단계가 하나뿐이에요. 끝단 판정(D312)을 읽고, 팩 본체를 집어 OK 또는 NG 트레이의 다음 빈 칸에 놓아요. 몇 번째 칸인지는 적재 수량(D160 / D161)으로 정해요.

```python
# r3.py — R3 OK/NG 분류
import time
from common import PLC, Robot, Station, StationError, up, grid_pose

HS = dict(READY="M440", START="M441", BUSY="M442", DONE="M443", ERROR="M444", CODE="D440")

# ---- 티칭 값 (실물에 맞게 바꾸기) ----
HOME = (250, 0, 350, 180, 0, 0)
PICK = (420, 0, 110, 180, 0, 0)     # 라인 끝에서 팩 "본체" 옆면을 잡는 위치
OK0 = (150, -250, 110, 180, 0, 0)   # OK 트레이 1번 칸에 놓는 위치
NG0 = (150,  250, 110, 180, 0, 0)   # NG 트레이 1번 칸
PITCH = 70.0                        # 팩 54 mm + 여유
COLS = 3
CAP = 9                             # 트레이 한 개에 들어가는 팩 수 (3 × 3)
LIFT = 120                          # 팩 높이 81.4 mm보다 높이 들기

DEST = {   # 판정 → (적재 수량, 여유 칸, 1번 칸 위치)
    1: ("D160", "D162", OK0),
    2: ("D161", "D163", NG0),
}


class R3(Station):
    perm = "M266"
    step_dev = None                  # 단계 번호 없음. 상태는 D157

    def cycle(self, start):
        self.plc.wait_bit("M267", timeout=3)           # 끝단 감지
        judge = self.plc.word("D312")                   # 1 = OK, 2 = NG
        if judge not in DEST:
            raise StationError(3, "끝단 판정 값 없음")
        cnt_dev, free_dev, p0 = DEST[judge]
        if self.plc.word(free_dev) <= 0 or not self.plc.bit("M115"):
            raise StationError(2, "트레이 가득 참")

        self.plc.set_word("D157", judge)                 # 상태: OK 분류 / NG 분류
        self.pick_pack()
        n = self.plc.word(cnt_dev)
        self.place_pack(grid_pose(p0, n + 1, PITCH, COLS))

        self.plc.set_word(cnt_dev, n + 1)
        self.plc.set_word(free_dev, CAP - (n + 1))
        self.plc.set_word("D311", judge)                 # 직전 분류 결과
        self.plc.set_word("D157", 0)
        self.robot.move_j(self.home)

    def pick_pack(self):
        self.robot.grip(False)
        self.robot.move_j(up(PICK, LIFT))
        self.robot.move_l(PICK, speed=20)
        self.robot.grip(True)
        time.sleep(0.3)
        if not self.plc.bit("M265"):                   # 팩 파지
            self.robot.grip(False)
            self.robot.move_l(up(PICK, LIFT), speed=20)
            raise StationError(1, "팩 파지 실패")
        self.robot.move_l(up(PICK, LIFT), speed=20)

    def place_pack(self, p):
        self.robot.move_j(up(p, LIFT))
        self.robot.move_l(p, speed=20)
        self.robot.grip(False)
        time.sleep(0.3)
        self.robot.move_l(up(p, LIFT), speed=20)

    def move_to(self, judge):                            # 수동 OK / NG 위치 이동
        cnt_dev, free_dev, p0 = DEST[judge]
        n = self.plc.word(cnt_dev)
        self.place_pack(grid_pose(p0, n + 1, PITCH, COLS))
        self.plc.set_word(cnt_dev, n + 1)
        self.plc.set_word(free_dev, CAP - (n + 1))

    def clear_tray(self, judge):                         # OK / NG 제거 확인
        cnt_dev, free_dev, _ = DEST[judge]
        self.plc.set_word(cnt_dev, 0)
        self.plc.set_word(free_dev, CAP)

    def buttons(self):
        return {
            "M274": lambda: self.robot.grip(False),
            "M275": lambda: self.robot.grip(True),
            "M276": lambda: self.move_to(1),
            "M277": lambda: self.move_to(2),
            "M281": lambda: self.clear_tray(1),
            "M282": lambda: self.clear_tray(2),
        }


if __name__ == "__main__":
    R3(PLC(5012), Robot("192.168.0.13"), HS, HOME).run()
```

- `PICK`은 본체 높이(52.4 mm) 가운데를 잡게 티칭해요. 뚜껑을 잡으면 자석이 떨어져서 본체가 빠져요.
- 뚜껑이 없는 NG 팩(Vision 1 NG)도 같은 `PICK` 위치로 잡혀요. 본체를 잡기 때문이에요.
- 트레이 크기(`CAP`, `COLS`)는 아직 정해지지 않아서 3 × 3으로 가정했어요.

### 실행과 래더에서 해 줄 것

로봇마다 터미널을 하나씩 열고 실행해요.

```
python r1.py
python r2.py
python r3.py
```

파이썬만으로는 라인이 돌지 않아요. PLC 래더에서 아래 일을 해 줘야 해요.

| 래더가 할 일 | 조건 |
| --- | --- |
| START 켜기 (M401 / M421 / M441) | 하우징이 스토퍼에 섬 + 해당 READY = 1 + 운전 중 |
| START 끄기 | DONE 또는 ERROR = 1 |
| 스토퍼 내리기 | DONE = 1 (로봇이 빠진 뒤) |
| M110 로봇 준비 | M400 · M420 · M440이 모두 1 |
| 알람 켜기 | ERROR + 코드로 M302\~M315 중 맞는 알람 (예: R1 코드 1 → M305) |
| 수동 권한 (M203 / M244 / M266) | 자동 정지 상태 + BUSY = 0 |

**처음 돌릴 때 순서**

1. `Robot` 클래스만 채운 뒤, 파이썬 콘솔에서 `move_j(HOME)`과 `grip()`을 직접 호출해 로봇이 움직이는지 확인해요.
2. `PLC` 클래스로 `plc.word("D208")` 같은 값을 읽어서 GX Works2 모니터 값과 같은지 확인해요.
3. 티칭 값을 넣고, 속도를 모두 낮춘 상태(예: speed=10)에서 한 사이클을 돌려요.
4. 이상이 없으면 속도를 올려요. 셀을 넣는 `speed=5`만은 그대로 두어요.

코드의 좌표, IP, 포트 번호, 그리퍼 DO 번호는 모두 예시예요. 실제 로봇에서 티칭하고 배선을 확인한 값으로 바꿔야 해요.

## 정해야 할 것과 작업 체크리스트

로봇 프로그램을 짜기 전에 핸드셰이크 번지와 티칭 위치부터 정해야 해요.

**먼저 정해야 할 것**

- [ ] 로봇 기종과 컨트롤러, PLC 연결 방식 (CC-Link 국 번호, 점유 국수)
- [ ] 로봇마다 READY / START / BUSY / DONE / ERROR 번지 배정 (로봇 프로젝트 대역 0\~1999 안에서)
- [ ] 6셀 팩을 이번에 할지. HMI·하우징은 4셀만 지원
- [ ] 셀 트레이 배치 (12칸 간격, 셀 방향)와 트레이 위치 고정 방법
- [ ] 뚜껑 매거진 구조와 뚜껑 방향 고정 방법
- [ ] OK / NG 트레이 칸 수와 배치
- [ ] 그리퍼: 셀용(×18.6), 뚜껑용, 팩 본체용(54 mm)을 따로 만들지, 로봇마다 어떤 그리퍼를 달지
- [ ] 빈칸 NG 하우징을 다시 R1로 돌려서 넣을지 (`process.md` 미정 항목)

**로봇 프로그램 작업**

- [ ] R1: 트레이 칸 24개(+12, −12)와 슬롯 4개 위치 티칭
- [ ] R1: 셀 집기 → 파지 확인 → 슬롯에 넣기 루틴, 재시도 횟수 정하기
- [ ] R2: 매거진 픽업 위치, 하우징 위 정렬 위치, 그리퍼 여는 높이 티칭
- [ ] R3: 끝단 픽업 위치, OK 트레이·NG 트레이 칸 위치 티칭
- [ ] 세 로봇 공통: 대기 위치, 복구 위치, 컨베이어와 부딪히지 않는 경로
- [ ] 세 로봇 공통: 단계 번호 보고, 수동 버튼 처리, 재개 단계부터 다시 시작

**확인 순서**

1. 로봇 단독으로 티칭 위치 점검 (저속)
2. PLC와 핸드셰이크만 주고받기 (로봇 동작 없이 신호만)
3. HMI 수동 버튼으로 그리퍼·복구 이동 확인
4. 하우징 1개로 한 사이클 자동 운전
5. 일부러 빈칸·뚜껑 없음·트레이 만재를 만들어 알람과 복구 확인

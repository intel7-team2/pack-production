# 배터리팩 하우징 부품 자료

## 1. 배터리 접점: Keystone Electronics (17~19mm 셀용, 18650 사용 가능)
- `Keystone_5201_5223_도면.png`: 카탈로그 17쪽에서 5201과 5223 도면 부분만 잘라낸 것
- `Keystone_스프링버튼접점_카탈로그p17.png` / `Keystone_Spring_Button_Contacts_p17.pdf`: 카탈로그 17쪽 전체

| 항목 | 5201 (−극 코일 스프링) | 5223 (+극 버튼) |
|---|---|---|
| 판 크기 (폭 × 높이 × 두께) | 11.2 × 12.0 × 0.51 mm | 11.2 × 12.0 × 0.51 mm |
| 셀 쪽으로 튀어나온 길이 | 스프링 10.5 mm (자유 길이) | 버튼 Ø6.0, 높이 1.4 mm |
| 탭 포함 전체 높이 / 탭 폭 | 18.3 / 3.0 mm | 18.3 / 3.0 mm |
| 구멍 | Ø1.70, Ø1.52 | Ø1.70, Ø1.52 |
| 재질 | 판: 강판, 니켈 도금 / 스프링: 스프링강, 니켈 도금 | 같음 |

- 구매처: [디바이스마트 5201](https://www.devicemart.co.kr/goods/view?no=8946245), [디바이스마트 5223](https://www.devicemart.co.kr/goods/view?no=8946228)
- 원본 PDF: [Keystone 카탈로그 (ChipDip 사본)](https://static.chipdip.ru/lib/458/DOC011458324.pdf)
- 카탈로그는 장착 상세를 37쪽에서 보라고 안내하지만, 그 쪽은 구하지 못했다.
- 스프링이 눌렸을 때 길이와 밀착 높이는 데이터시트에 없다. 모델은 6.0 mm까지 눌린다고 가정했다.

## 2. 네오디뮴 사라홀(접시홀) 자석 Ø8 × 3 mm
- `자석_사라홀_8x3_도면.png`: 판매처 사양을 바탕으로 직접 그린 도면. 접시 윗지름 Ø6은 추정값이다.
- `자석_사라홀_8x3_Courage_제품사진.jpg`: 제조사 제품 사진

| 항목 | 값 | 출처 |
|---|---|---|
| 외경 × 두께 | Ø8 × 3 mm | Courage, Tinytronics |
| 관통 구멍 | Ø3 (판매처에 따라 3~3.5) | Courage, Tinytronics |
| 공차 | ±0.05 mm (Tinytronics는 ±0.5) | Courage |
| 재질 / 도금 | NdFeB N35~N52 / 니켈 | Courage |
| 자화 / 최고 사용 온도 | 두께 방향 / 80℃ | Courage, Tinytronics |
| 접시 각도와 윗지름 | 90°, 약 Ø6 | 추정 (8×3 제품 도면은 어디에도 공개되어 있지 않음) |
| 나사 | M3 접시머리 (판매처에 따라 M2.5) | |

- [Courage 8x3 hole 3mm](https://www.couragemagnet.com/neodymium-countersunk-magnets/39.html)
- [Tinytronics 8x3mm countersunk](https://www.tinytronics.nl/en/tools-and-mounting/installation-and-mounting-material/magnets/neodymium-magnet-8x3mm-with-3mm-countersunk-mounting-hole)
- 참고로 국내 NS마그네트는 Ø10 이상만 판매하고, 접시 구멍을 6.5→4.2로 표기한다: [NS마그네트](https://nsmagnet.co.kr/shop/item.php?it_id=1543297274)
- **주의**: 어느 쪽 면이 N극인지는 제품마다 다르다. 뚜껑과 본체에 끼우기 전에 서로 붙는 방향을 꼭 확인할 것.

## 3. 18650 배터리 셀 (셀 구멍 지름의 기준)

18650은 지름 18 mm × 길이 65 mm 계열 원통형 리튬이온 셀입니다. 실제 크기는 제조사마다 조금씩 다릅니다 (제조사 데이터시트의 최대값 기준).

| 셀 | 지름 | 길이 | 출처 |
|---|---|---|---|
| Molicel INR18650-M35A | 최대 18.6 (공칭 18.30 ± 0.30) | 최대 65.2 | [M35A 데이터시트](https://cdn.shopify.com/s/files/1/1820/0269/files/INR18650M35A-V3-80096.pdf) |
| Molicel INR18650-P30B | 최대 18.6 | 최대 65.2 | [P30B 데이터시트](https://fsaeonline.com/content/INR-18650-P30B-80111.pdf) |
| Samsung INR18650-35E | 최대 18.55 | 최대 65.25 | [35E 데이터시트](https://git.wmi.amu.edu.pl/s442333/EmpatycznyRobot_v2/raw/branch/master/datasheets/SAMSUNG-INR18650-35E.pdf) |
| Panasonic NCR18650PF | 최대 18.5 | 65.3 | [batterydesign.net 18650 정리](https://www.batterydesign.net/battery-cell/formats/cylindrical-cells/18650-cylindrical-cells/) |
| Samsung INR18650-30Q | 최대 18.40 | 최대 65.00 | 같은 곳 |
| LG INR18650 B4 | 18.29 ± 0.11 | 65.05 이하 | 같은 곳 |

**모델에 쓴 값 (v5)**
- 셀 최대 지름 **18.6** (가장 굵은 Molicel 기준), 공칭 약 18.3
- 셀 구멍 = 18.6 + 끼움 여유 0.2 + PLA 구멍 수축 보정 0.2 = **Ø19.0**
- 공칭 셀(18.3)과의 틈은 0.7 (한쪽 0.35). 구멍 입구에 모따기 C0.5
- 셀 길이 65.2 (Samsung 35E처럼 65.25인 셀도 있으니 보유 셀을 실측할 것)
- 보호회로(PCM)가 달린 셀은 길이가 67~70 mm로 길어서 이 하우징에는 들어가지 않습니다. **보호회로 없는 셀**을 쓰세요.
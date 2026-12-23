"""웹 패널: 작업자 HMI(1층)를 브라우저 화면으로. PLC를 읽고, 정해진 버튼 비트만 쓴다.

허브(bridge/)의 PLC 엔진(core · line · drivers · mc_proto)을 그대로 쓰고, 쓰기만 이 패키지에서 연다.
설정: panel/panel.toml (버튼 · 알람 · 포트) + bridge/config/pack_line.toml (PLC 주소 · 공통 태그).
"""
__version__ = "0.4.5.3 (12/23)"

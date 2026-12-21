"""긴 손가락 3안을 아래로 더 늘린 목업 (2026-12-14, 확정 전 · 출력 파일 없음)

사용자 (12-14): "조금 더 길게 가능할까? 실측 길이 · 손가락 위로 막지 않은 부분까지 고려해서 총 길이를 넓힌 수준으로"
  · 위 끝은 그대로: 조 아랫면(판 아래 끝 위 23 ~ 25, 사진 어림)과 0.5 ~ 2.5 띄운 틈은 12-12 사용자 말대로 막지 않음.
    조(폭 약 43)가 손가락 폭(44) 전체 위를 덮고 있어 위로는 더 못 늘림 → 늘리는 건 아래쪽만.
  · 아래 한계 (실측 · 모델):
      팩 옆면은 바닥(0)까지 평평(팩 v7 s2), 받침틀 v7 높이 8(27층 × 0.3), 팩 바닥 = 팔레트 = 0
      → 손가락 아래 끝이 받침틀 위 5 이상(13 이상)이면 받침틀 · 깔때기에 닿지 않음 (그리퍼를 벌린 채 내려와도)
  · 판 아래 길이만 바꿈: 위 끝 · 두께 5.3 · 홈 · 나사 구멍 · 선반 · 고무 띠 자리 · 옆 벽 · 티칭(판 아래 끝 70.31) 모두 3안 그대로
쓰는 법: f_longer(hang) → 손가락, pad_longer(hang) → 고무 패드 (hang = 판 아래 길이, 3안 = 20)
"""
import grip_up as u

JIG_TOP = 8.0          # 받침틀 v7 높이 (jig_v7.H)
FLOOR_MARGIN = 5.0     # 받침틀 위로 남길 여유
HANG_NOW = 20.0
HANG_MAX = u.PB - (JIG_TOP + FLOOR_MARGIN)       # 57.31


def _with_bot(hang, fn, *a):
    old = u.LONG_BOT
    u.LONG_BOT = u.PB - hang
    try:
        return fn(*a)
    finally:
        u.LONG_BOT = old


def f_longer(hang):
    return _with_bot(hang, u.f3, True)


def pad_longer(hang):
    return _with_bot(hang, u.pad3, True)

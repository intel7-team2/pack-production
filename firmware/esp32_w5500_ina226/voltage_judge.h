#pragma once
// =============================================================================
// Pack Voltage Judgment Logic (4S / 6S) — Synced with src/judge.py
// =============================================================================

#include <Arduino.h>
#include <math.h>
#include "config.h"

enum VoltageNgCode : uint8_t {
  NG_CODE_GOOD       = 0,
  NG_CODE_LOW        = 1,
  NG_CODE_HIGH       = 2,
  NG_CODE_OPEN       = 3,
  NG_CODE_SENSOR_ERR = 9
};

struct VoltageJudgment {
  int cells;
  float voltageV;
  uint16_t voltageMv;
  bool isGood;
  uint8_t ngCode;
  uint16_t plcJudge;  // 1 = GOOD, 2 = NG
  const char* judgeStr;
  const char* ngLabel;
};

inline VoltageJudgment evaluatePackVoltage(int cells, float vPack, bool sensorOk = true) {
  VoltageJudgment res{};
  res.cells = (cells == 6) ? 6 : 4;

  if (!sensorOk || isnan(vPack) || isinf(vPack) || vPack < 0.0f) {
    res.voltageV = 0.0f;
    res.voltageMv = 0;
    res.isGood = false;
    res.ngCode = NG_CODE_SENSOR_ERR;
    res.plcJudge = 2;
    res.judgeStr = "NG";
    res.ngLabel = "NG_SENSOR_ERR";
    return res;
  }

  float minV = (res.cells == 6) ? PACK_6S_MIN_V : PACK_4S_MIN_V;
  float maxV = (res.cells == 6) ? PACK_6S_MAX_V : PACK_4S_MAX_V;
  long mv = lroundf(vPack * 1000.0f);
  if (mv < 0) mv = 0;
  if (mv > 65535L) mv = 65535L;

  res.voltageV = vPack;
  res.voltageMv = static_cast<uint16_t>(mv);

  if (vPack < OPEN_CONTACT_V) {
    res.isGood = false;
    res.ngCode = NG_CODE_OPEN;
    res.plcJudge = 2;
    res.judgeStr = "NG";
    res.ngLabel = "NG_OPEN";
  } else if (vPack < minV) {
    res.isGood = false;
    res.ngCode = NG_CODE_LOW;
    res.plcJudge = 2;
    res.judgeStr = "NG";
    res.ngLabel = "NG_LOW";
  } else if (vPack > maxV) {
    res.isGood = false;
    res.ngCode = NG_CODE_HIGH;
    res.plcJudge = 2;
    res.judgeStr = "NG";
    res.ngLabel = "NG_HIGH";
  } else {
    res.isGood = true;
    res.ngCode = NG_CODE_GOOD;
    res.plcJudge = 1;
    res.judgeStr = "GOOD";
    res.ngLabel = "GOOD";
  }
  return res;
}

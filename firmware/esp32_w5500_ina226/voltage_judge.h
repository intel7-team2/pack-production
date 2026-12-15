#pragma once
// =============================================================================
// 4S Pack Voltage Judgment Logic — Synced with src/judge.py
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

inline VoltageJudgment evaluatePack4SVoltage(float vPack, bool sensorOk = true) {
  VoltageJudgment res{};
  res.cells = 4;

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

  if (vPack < OPEN_CONTACT_V) {
    res.voltageV = 0.0f;
    res.voltageMv = 0;
    res.isGood = false;
    res.ngCode = NG_CODE_OPEN;
    res.plcJudge = 2;
    res.judgeStr = "NG";
    res.ngLabel = "NG_OPEN";
    return res;
  }

  long mv = lroundf(vPack * 1000.0f);
  if (mv < 0) mv = 0;
  if (mv > 65535L) mv = 65535L;

  res.voltageV = vPack;
  res.voltageMv = static_cast<uint16_t>(mv);

  if (vPack < PACK_4S_MIN_V) {
    res.isGood = false;
    res.ngCode = NG_CODE_LOW;
    res.plcJudge = 2;
    res.judgeStr = "NG";
    res.ngLabel = "NG_LOW";
  } else if (vPack > PACK_4S_MAX_V) {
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

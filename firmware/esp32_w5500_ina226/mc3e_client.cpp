#include "mc3e_client.h"

namespace {

constexpr uint16_t MC3E_CMD_READ  = 0x0401;
constexpr uint16_t MC3E_CMD_WRITE = 0x1401;
constexpr uint8_t  MC3E_DEV_D     = 0xA8;

void buildMc3eHeaderAndBodyPrefix(
    uint8_t* frame,
    uint16_t dataLen,
    uint16_t cmd,
    uint32_t headD,
    uint16_t count) {
  // Subheader (0x50, 0x00), Net (0x00), PC (0xFF), Request I/O (0x03FF -> FF 03), Station (0x00)
  frame[0] = 0x50;
  frame[1] = 0x00;
  frame[2] = 0x00;
  frame[3] = 0xFF;
  frame[4] = 0xFF;
  frame[5] = 0x03;
  frame[6] = 0x00;
  frame[7] = static_cast<uint8_t>(dataLen & 0xFF);
  frame[8] = static_cast<uint8_t>((dataLen >> 8) & 0xFF);

  // Monitoring timer (0x0010 = 16 * 250ms = 4s)
  frame[9]  = 0x10;
  frame[10] = 0x00;

  // Command (LE) + Subcommand (0x0000 = Word)
  frame[11] = static_cast<uint8_t>(cmd & 0xFF);
  frame[12] = static_cast<uint8_t>((cmd >> 8) & 0xFF);
  frame[13] = 0x00;
  frame[14] = 0x00;

  // Head device number (3-byte LE) + Device code (0xA8 = D*)
  frame[15] = static_cast<uint8_t>(headD & 0xFF);
  frame[16] = static_cast<uint8_t>((headD >> 8) & 0xFF);
  frame[17] = static_cast<uint8_t>((headD >> 16) & 0xFF);
  frame[18] = MC3E_DEV_D;

  // Device points count (2-byte LE)
  frame[19] = static_cast<uint8_t>(count & 0xFF);
  frame[20] = static_cast<uint8_t>((count >> 8) & 0xFF);
}

bool readExactBytes(Client& client, uint8_t* buf, size_t len, uint16_t timeoutMs) {
  size_t got = 0;
  unsigned long startMs = millis();
  while (got < len && (millis() - startMs) < timeoutMs) {
    if (client.available() > 0) {
      int b = client.read();
      if (b >= 0) {
        buf[got++] = static_cast<uint8_t>(b);
      }
    } else if (!client.connected()) {
      break;
    } else {
      delay(1);
    }
  }
  return (got == len);
}

void drainAvailable(Client& client) {
  while (client.available() > 0) {
    client.read();
  }
}

struct Mc3eRawResult {
  bool ok;
  uint16_t endCode;
  int16_t errorStage;
  size_t payloadLen;
};

Mc3eRawResult mc3eTransactOnce(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    const uint8_t* txFrame,
    size_t txLen,
    uint8_t* rxPayload,
    size_t maxPayload,
    uint16_t timeoutMs,
    bool keepOpen) {
  Mc3eRawResult res{false, 0xFFFF, -1, 0};
  client.setTimeout(timeoutMs);

  if (!client.connected()) {
    client.stop();
    if (!client.connect(plcIp, plcPort)) {
      res.errorStage = -1;
      return res;
    }
  }

  drainAvailable(client);

  size_t sent = client.write(txFrame, txLen);
  client.flush();
  if (sent != txLen) {
    client.stop();
    res.errorStage = -2;
    return res;
  }

  uint8_t respHead[11];
  if (!readExactBytes(client, respHead, sizeof(respHead), timeoutMs)) {
    client.stop();
    res.errorStage = -3;
    return res;
  }

  if (respHead[0] != 0xD0 || respHead[1] != 0x00) {
    client.stop();
    res.errorStage = -4;
    return res;
  }

  const uint16_t dataLen = static_cast<uint16_t>(respHead[7] | (respHead[8] << 8));
  if (dataLen < 2 || dataLen > 256) {
    client.stop();
    res.errorStage = -4;
    return res;
  }
  res.endCode = static_cast<uint16_t>(respHead[9] | (respHead[10] << 8));
  const size_t bodyRemaining = static_cast<size_t>(dataLen - 2);

  if (bodyRemaining > 0) {
    const size_t toStore = (bodyRemaining <= maxPayload) ? bodyRemaining : maxPayload;
    if (toStore > 0 && rxPayload != nullptr) {
      if (!readExactBytes(client, rxPayload, toStore, timeoutMs)) {
        client.stop();
        res.errorStage = -3;
        return res;
      }
    }
    // Discard any excess payload bytes to preserve TCP frame alignment.
    for (size_t i = toStore; i < bodyRemaining; ++i) {
      uint8_t dummy = 0;
      if (!readExactBytes(client, &dummy, 1, timeoutMs)) {
        client.stop();
        res.errorStage = -3;
        return res;
      }
    }
    res.payloadLen = toStore;
  }

  if (!keepOpen) {
    client.stop();
  }

  res.ok = (res.endCode == 0x0000);
  res.errorStage = res.ok ? 0 : -5;
  return res;
}

Mc3eRawResult mc3eTransactPersistent(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    const uint8_t* txFrame,
    size_t txLen,
    uint8_t* rxPayload,
    size_t maxPayload,
    uint16_t timeoutMs) {
  const bool wasConnected = client.connected();
  Mc3eRawResult res = mc3eTransactOnce(
      client, plcIp, plcPort, txFrame, txLen, rxPayload, maxPayload, timeoutMs, true);
  // If an existing persistent socket dropped mid-cycle, reopen once and retry.
  if (!res.ok && wasConnected && res.errorStage >= -4 && res.errorStage <= -2) {
    client.stop();
    res = mc3eTransactOnce(
        client, plcIp, plcPort, txFrame, txLen, rxPayload, maxPayload, timeoutMs, true);
  }
  return res;
}

}  // namespace

Mc3eWriteResult mc3eBatchWriteDWords(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    uint32_t headD,
    const uint16_t* values,
    uint16_t count,
    uint16_t timeoutMs) {
  Mc3eWriteResult result{false, 0xFFFF, -1};
  if (values == nullptr || count == 0 || count > 64) {
    result.errorStage = -2;
    return result;
  }

  const uint16_t dataLen = static_cast<uint16_t>(12 + 2 * count);
  const uint16_t totalLen = static_cast<uint16_t>(9 + dataLen);
  uint8_t frame[9 + 12 + 128];
  buildMc3eHeaderAndBodyPrefix(frame, dataLen, MC3E_CMD_WRITE, headD, count);
  for (uint16_t i = 0; i < count; ++i) {
    const uint16_t w = values[i];
    frame[21 + i * 2] = static_cast<uint8_t>(w & 0xFF);
    frame[22 + i * 2] = static_cast<uint8_t>((w >> 8) & 0xFF);
  }

  client.stop();
  Mc3eRawResult raw = mc3eTransactOnce(
      client, plcIp, plcPort, frame, totalLen, nullptr, 0, timeoutMs, false);
  result.ok = raw.ok;
  result.endCode = raw.endCode;
  result.errorStage = raw.errorStage;
  return result;
}

Mc3eWriteResult mc3eWriteDWordsPersistent(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    uint32_t headD,
    const uint16_t* values,
    uint16_t count,
    uint16_t timeoutMs) {
  Mc3eWriteResult result{false, 0xFFFF, -1};
  if (values == nullptr || count == 0 || count > 64) {
    result.errorStage = -2;
    return result;
  }

  const uint16_t dataLen = static_cast<uint16_t>(12 + 2 * count);
  const uint16_t totalLen = static_cast<uint16_t>(9 + dataLen);
  uint8_t frame[9 + 12 + 128];
  buildMc3eHeaderAndBodyPrefix(frame, dataLen, MC3E_CMD_WRITE, headD, count);
  for (uint16_t i = 0; i < count; ++i) {
    const uint16_t w = values[i];
    frame[21 + i * 2] = static_cast<uint8_t>(w & 0xFF);
    frame[22 + i * 2] = static_cast<uint8_t>((w >> 8) & 0xFF);
  }

  Mc3eRawResult raw = mc3eTransactPersistent(
      client, plcIp, plcPort, frame, totalLen, nullptr, 0, timeoutMs);
  result.ok = raw.ok;
  result.endCode = raw.endCode;
  result.errorStage = raw.errorStage;
  return result;
}

Mc3eReadResult mc3eReadDWordsPersistent(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    uint32_t headD,
    uint16_t* outValues,
    uint16_t count,
    uint16_t timeoutMs) {
  Mc3eReadResult result{false, 0xFFFF, -1};
  if (outValues == nullptr || count == 0 || count > 64) {
    result.errorStage = -2;
    return result;
  }

  constexpr uint16_t dataLen = 12;
  constexpr uint16_t totalLen = 21;
  uint8_t frame[totalLen];
  buildMc3eHeaderAndBodyPrefix(frame, dataLen, MC3E_CMD_READ, headD, count);

  uint8_t payload[128];
  const size_t expectedBytes = static_cast<size_t>(count) * 2;
  Mc3eRawResult raw = mc3eTransactPersistent(
      client, plcIp, plcPort, frame, totalLen, payload, expectedBytes, timeoutMs);
  result.endCode = raw.endCode;
  result.errorStage = raw.errorStage;
  if (!raw.ok || raw.payloadLen < expectedBytes) {
    if (raw.ok) {
      result.errorStage = -3;
    }
    return result;
  }

  for (uint16_t i = 0; i < count; ++i) {
    outValues[i] = static_cast<uint16_t>(payload[i * 2] | (payload[i * 2 + 1] << 8));
  }
  result.ok = true;
  result.errorStage = 0;
  return result;
}

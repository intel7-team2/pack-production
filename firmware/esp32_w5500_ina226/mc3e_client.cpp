#include "mc3e_client.h"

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

  client.setTimeout(timeoutMs);
  if (!client.connect(plcIp, plcPort)) {
    result.errorStage = -1;
    return result;
  }

  // MC 3E Binary Request Frame:
  //   9B 3E header + 2B monitoring timer + 2B cmd + 2B subcmd
  // + 3B head addr + 1B dev code (0xA8 = D*) + 2B points + (2*count)B words
  const uint16_t dataLen = static_cast<uint16_t>(12 + 2 * count);
  const uint16_t totalLen = static_cast<uint16_t>(9 + dataLen);
  uint8_t frame[9 + 12 + 128];

  // Subheader (0x50, 0x00), Network (0x00), PC (0xFF), Request I/O (0x03FF -> FF 03), Station (0x00)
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
  frame[9] = 0x10;
  frame[10] = 0x00;

  // Command: Batch Write (0x1401 LE -> 01 14), Subcommand (0x0000)
  frame[11] = 0x01;
  frame[12] = 0x14;
  frame[13] = 0x00;
  frame[14] = 0x00;

  // Head device number (3-byte LE) + Device code (0xA8 = D)
  frame[15] = static_cast<uint8_t>(headD & 0xFF);
  frame[16] = static_cast<uint8_t>((headD >> 8) & 0xFF);
  frame[17] = static_cast<uint8_t>((headD >> 16) & 0xFF);
  frame[18] = 0xA8;

  // Device points count (2-byte LE)
  frame[19] = static_cast<uint8_t>(count & 0xFF);
  frame[20] = static_cast<uint8_t>((count >> 8) & 0xFF);

  // Payload words (2-byte LE each)
  for (uint16_t i = 0; i < count; ++i) {
    const uint16_t w = values[i];
    frame[21 + i * 2] = static_cast<uint8_t>(w & 0xFF);
    frame[22 + i * 2] = static_cast<uint8_t>((w >> 8) & 0xFF);
  }

  size_t sent = client.write(frame, totalLen);
  client.flush();
  if (sent != totalLen) {
    client.stop();
    result.errorStage = -2;
    return result;
  }

  // Wait for 11-byte MC 3E response header
  uint8_t resp[11];
  size_t got = 0;
  unsigned long startMs = millis();
  while (got < sizeof(resp) && (millis() - startMs) < timeoutMs) {
    if (client.available() > 0) {
      int b = client.read();
      if (b >= 0) {
        resp[got++] = static_cast<uint8_t>(b);
      }
    } else if (!client.connected()) {
      break;
    } else {
      delay(2);
    }
  }
  client.stop();

  if (got < sizeof(resp)) {
    result.errorStage = -3;
    return result;
  }

  if (resp[0] != 0xD0 || resp[1] != 0x00) {
    result.errorStage = -4;
    return result;
  }

  result.endCode = static_cast<uint16_t>(resp[9] | (resp[10] << 8));
  result.ok = (result.endCode == 0x0000);
  result.errorStage = result.ok ? 0 : -5;
  return result;
}

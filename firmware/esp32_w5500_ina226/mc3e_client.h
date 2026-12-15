#pragma once
// =============================================================================
// MELSEC-Q MC Protocol 3E Binary TCP Client for W5500 EthernetClient
// - Batch Write D Words (Command 0x1401, Subcommand 0x0000, Device Code 0xA8)
// - Batch Read  D Words (Command 0x0401, Subcommand 0x0000, Device Code 0xA8)
// =============================================================================

#include <Arduino.h>
#include <Client.h>
#include <IPAddress.h>

struct Mc3eWriteResult {
  bool ok;
  uint16_t endCode;
  int16_t errorStage;  // 0=OK, -1=connect fail, -2=write fail, -3=timeout/short resp, -4=bad header, -5=plc endCode
};

struct Mc3eReadResult {
  bool ok;
  uint16_t endCode;
  int16_t errorStage;
};

/**
 * One-shot Batch Write: opens connection, writes `count` words at D<headD>, and closes.
 */
Mc3eWriteResult mc3eBatchWriteDWords(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    uint32_t headD,
    const uint16_t* values,
    uint16_t count,
    uint16_t timeoutMs = 2000);

/**
 * Persistent-socket Batch Write: reuses open TCP session (auto-reconnects once on drop).
 */
Mc3eWriteResult mc3eWriteDWordsPersistent(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    uint32_t headD,
    const uint16_t* values,
    uint16_t count,
    uint16_t timeoutMs = 1000);

/**
 * Persistent-socket Batch Read: reads `count` words starting at D<headD> (auto-reconnects once on drop).
 */
Mc3eReadResult mc3eReadDWordsPersistent(
    Client& client,
    const IPAddress& plcIp,
    uint16_t plcPort,
    uint32_t headD,
    uint16_t* outValues,
    uint16_t count,
    uint16_t timeoutMs = 1000);

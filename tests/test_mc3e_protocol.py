"""Tests for MC Protocol 3E Binary frame encoding/decoding and MockPlcTcpServer."""

from src.mc3e_protocol import (
    MockPlcTcpServer,
    RawMc3eTcpClient,
    build_batch_read_d_frame,
    build_batch_write_d_frame,
    parse_mc3e_response,
)


def test_mc3e_batch_write_frame_bytes():
    frame = build_batch_write_d_frame(200, [4, 1, 16000, 1])
    # 9B 3E header + 12B command header + 8B words = 29B
    assert len(frame) == 29
    # Subheader 50 00, Net 00, PC FF, IO FF 03, Station 00, DataLen 20 (0x14 0x00)
    assert frame[:9] == bytes.fromhex("50 00 00 FF FF 03 00 14 00")
    # Timer 10 00, Cmd 01 14, SubCmd 00 00
    assert frame[9:15] == bytes.fromhex("10 00 01 14 00 00")
    # Head D200 (0xC8 00 00), DevCode 0xA8, Points 4 (04 00)
    assert frame[15:21] == bytes.fromhex("C8 00 00 A8 04 00")
    # Words: 4, 1, 16000 (0x3E80 -> 80 3E), 1
    assert frame[21:] == bytes.fromhex("04 00 01 00 80 3E 01 00")


def test_mc3e_response_parser():
    ok_resp = bytes.fromhex("D0 00 00 FF FF 03 00 02 00 00 00")
    end_code, words = parse_mc3e_response(ok_resp)
    assert end_code == 0
    assert words == []

    read_frame = build_batch_read_d_frame(200, 4)
    assert read_frame[11:13] == bytes.fromhex("01 04")


def test_mock_plc_tcp_loopback_roundtrip():
    srv = MockPlcTcpServer(host="127.0.0.1", port=0)
    port = srv.start()
    try:
        cli = RawMc3eTcpClient("127.0.0.1", port, timeout=2.0)
        # Include >32767 uint16 value (35000 mV) to verify unsigned handling
        res = cli.batch_write_d(200, [6, 2, 35000, 1])
        assert res["ok"] is True
        assert res["end_code"] == 0

        words, tx_hex, rx_hex = cli.batch_read_d(200, 4)
        assert words == [6, 2, 35000, 1]
        assert tx_hex
        assert rx_hex
        assert srv.get_registers(200, 4) == {
            "D200": 6,
            "D201": 2,
            "D202": 35000,
            "D203": 1,
        }
    finally:
        srv.stop()

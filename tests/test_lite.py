import asyncio
import binascii
from itertools import product
from random import randrange
from unittest.mock import AsyncMock

import pytest
from bleak.backends.device import BLEDevice

import tion_btle.tion as tion_module
from tion_btle.lite import TionLite
from tion_btle.light_family import TionLiteFamily


def lite_packets(identical=False, *, state=None):
    """Build a synthetic Lite response and split it into BLE notifications."""
    frame = bytearray(range(71))
    frame[:6] = bytes.fromhex("49003a003112")
    if state is not None:
        frame[14:] = state
    if identical:
        frame[38:57] = frame[19:38]
    frame.extend(binascii.crc_hqx(frame, 0xFFFF).to_bytes(2, "big"))
    # split_command consumes the leading packet marker.
    packets = TionLiteFamily(mac="").split_command(bytearray([0]) + frame)
    return packets, frame[14:-2]


def collect_lite(stream):
    lite = TionLiteFamily(mac="")
    return [bytes(lite._data) for packet in stream if lite._collect_message(packet)]


@pytest.mark.parametrize("identical", [False, True])
@pytest.mark.parametrize("counts", list(product((1, 2), repeat=4)))
def test_collect_lite_repeated_fragments(identical, counts):
    parts, expected = lite_packets(identical)
    stream = [packet for packet, count in zip(parts, counts) for _ in range(count)]

    assert collect_lite(stream) == [expected]


def test_collect_lite_rejects_ambiguous_or_corrupt_fragments():
    parts, _ = lite_packets()
    first, middle, other, last = parts

    assert not collect_lite([first, middle, middle, last])
    bad = last.copy()
    bad[-1] ^= 1
    assert not collect_lite([first, middle, middle, other, other, bad])


def send_lite_state(client, powered, inlet=3):
    notify = client.start_notify.await_args.args[1]
    state = bytearray(57)
    state[:6] = bytes([0xc0 | powered, 0, 2, 20, 2, inlet])
    packets, _ = lite_packets(state=state)
    for index, packet in enumerate(packets, start=1):
        asyncio.get_running_loop().call_later(index * 0.005, notify, 1, packet)


@pytest.mark.asyncio
async def test_lite_power_off_processes_notifications_without_polling_delay(monkeypatch):
    breezer = TionLite(BLEDevice("AA:BB:CC:DD:EE:FF", "Tion", {}))
    client = AsyncMock(is_connected=True)
    monkeypatch.setattr(tion_module, "establish_connection", AsyncMock(return_value=client))

    async def write(uuid, packet, response):
        if packet[0] == 0x80:  # Read before writing.
            send_lite_state(client, True)
        elif packet[0] == 0xc0:  # Last fragment of the settings frame.
            send_lite_state(client, False, inlet=7)

    client.write_gatt_char.side_effect = write
    loop = asyncio.get_running_loop()
    start = loop.time()
    await breezer.set({"state": "off"})
    elapsed = loop.time() - start

    packets = [call.args[1] for call in client.write_gatt_char.await_args_list]
    assert [p[0] for p in packets] == [0x80, 0x00, 0xc0]
    assert packets[0][5:7] == bytes.fromhex("3212")
    assert packets[1][5:7] == bytes.fromhex("3012")
    assert packets[1][15] & 1 == 0
    assert breezer.state == "off"
    assert breezer.in_temp == 7  # Only the reply to the write reports this value.
    assert elapsed < 0.4


@pytest.mark.asyncio
@pytest.mark.parametrize("lose_confirmation", [False, True])
async def test_lite_timeout_does_not_replay_or_accept_old_session_reply(monkeypatch, lose_confirmation):
    breezer = TionLite(BLEDevice("AA:BB:CC:DD:EE:FF", "Tion", {}))
    silent = AsyncMock(is_connected=True)
    current = AsyncMock(is_connected=True)
    monkeypatch.setattr(tion_module, "establish_connection", AsyncMock(side_effect=[silent, current]))

    loop = asyncio.get_running_loop()

    async def drop_reply(uuid, packet, response):
        if lose_confirmation and packet[0] == 0x80:
            send_lite_state(silent, True)

    silent.write_gatt_char.side_effect = drop_reply
    start = loop.time()
    async with asyncio.timeout(5.8):
        with pytest.raises(tion_module.TionException, match="Could not get breezer state"):
            await breezer.set({"state": "off"})
    assert loop.time() - start >= 4.99
    expected = [0x80, 0x00, 0xc0] if lose_confirmation else [0x80]
    assert [call.args[1][0] for call in silent.write_gatt_char.await_args_list] == expected
    silent.disconnect.assert_awaited_once()

    async def write(uuid, packet, response):
        send_lite_state(silent, False)
        loop.call_later(0.04, send_lite_state, current, True)

    current.write_gatt_char.side_effect = write
    assert (await breezer.get())["state"] == "on"
    current.write_gatt_char.assert_awaited_once()


def generator(_len: int) -> bytearray:
    """Generate random bytes bytearray wit len size."""
    result = []
    for i in range(_len):
        result.append(randrange(0xFF))
    return bytearray(result)


@pytest.mark.parametrize(
    "target_length",
    [0, 1, 10, 30, 90]
)
def test_generator(target_length):
    assert len(generator(target_length)) == target_length


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(generator(10), id="len=10"),
        pytest.param(generator(20), id="len=20"),
        pytest.param(generator(30), id="len=30"),
        pytest.param(generator(40), id="len=40"),
        pytest.param(generator(50), id="len=50"),
    ]
)
def test_split_command(command: bytearray):
    tion = TionLiteFamily(mac="")
    splitted = tion.split_command(request=command.copy())
    joined = bytearray()

    for i in range(len(splitted)):
        assert len(splitted[i]) <= 20
        if i == 0:
            if len(command) <= 20:
                assert splitted[i][0] == TionLiteFamily.SINGLE_PACKET_ID
            else:
                assert splitted[i][0] == TionLiteFamily.FIRST_PACKET_ID
        elif i == len(splitted)-1:
            assert splitted[i][0] == TionLiteFamily.END_PACKET_ID
        else:
            assert splitted[i][0] == TionLiteFamily.MIDDLE_PACKET_ID
        joined += splitted[i][1:]

    assert command[1:] == joined

import binascii
from itertools import product
from random import randrange

import pytest

from tion_btle.light_family import TionLiteFamily


def lite_packets(identical=False):
    """Build a synthetic Lite response and split it into BLE notifications."""
    frame = bytearray(range(71))
    frame[:6] = bytes.fromhex("49003a003112")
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

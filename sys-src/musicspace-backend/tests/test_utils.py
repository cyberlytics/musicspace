import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))

from utils import hex_to_base62, read_varint_mmap


def test_hex_to_base62_known_value():
    assert hex_to_base62("bfe8cf67df8f46ae999a341add9f100b") == "5Q7VB5xRIqhGgp3CCsnRF1"


def test_hex_to_base62_length():
    assert len(hex_to_base62("00" * 16)) == 22
    assert len(hex_to_base62("ff" * 16)) == 22


def test_read_varint_single_byte():
    data = bytearray([42])
    val, pos = read_varint_mmap(data, 0)
    assert val == 42 and pos == 1


def test_read_varint_multi_byte():
    # 300 in LEB128 = 0xAC 0x02
    data = bytearray([0xAC, 0x02])
    val, pos = read_varint_mmap(data, 0)
    assert val == 300 and pos == 2


def test_read_varint_offset():
    data = bytearray([0x00, 0x05])
    val, pos = read_varint_mmap(data, 1)
    assert val == 5 and pos == 2

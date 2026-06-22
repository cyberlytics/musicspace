SPOTIFY_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
CHAR_TO_IDX = {c: i for i, c in enumerate(SPOTIFY_ALPHABET)}


def hex_to_base62(hex_str: str) -> str:
    """
    Convert hex to base62 with given SPOTIFY_ALPHABET
    """
    n = int(hex_str, 16)
    result = []
    while n:
        result.append(SPOTIFY_ALPHABET[n % 62])
        n //= 62
    return "".join(reversed(result)).zfill(22)


def base62_to_hex(s):
    """
    Convert base62 to hex with given SPOTIFY_ALPHABET
    """
    n = 0
    for c in s:
        n = n * 62 + CHAR_TO_IDX[c]
    return n.to_bytes(16, "big").hex()


def read_varint_mmap(mm, pos: int) -> tuple[int, int]:
    """
    Read unsigned LEB128

    Returns:
        result: number as int
        pos: position after LEB128
    """
    result, shift = 0, 0
    while True:
        byte = mm[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return result, pos
        shift += 7

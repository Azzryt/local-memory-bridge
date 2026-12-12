"""Strict, size-bounded protobuf wire reader; no tolerant-prefix recovery."""

MAX_BYTES = 16 * 1024 * 1024


def decode_fields(data: bytes) -> dict[int, list[int | bytes | tuple[int, bytes]]]:
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise ValueError("invalid_payload_size")
    pos = 0
    result = {}

    def varint():
        nonlocal pos
        number = 0
        for shift in range(0, 70, 7):
            if pos >= len(data):
                raise ValueError("truncated_varint")
            byte = data[pos]
            pos += 1
            if shift == 63 and byte > 1:
                raise ValueError("overflow_varint")
            number |= (byte & 127) << shift
            if byte < 128:
                return number
        raise ValueError("overflow_varint")

    while pos < len(data):
        tag = varint()
        number, wire = tag >> 3, tag & 7
        if not 0 < number < (1 << 29):
            raise ValueError("invalid_field")
        if wire == 0:
            value = varint()
        elif wire in (1, 2, 5):
            size = varint() if wire == 2 else (8 if wire == 1 else 4)
            if size > len(data) - pos:
                raise ValueError("truncated_field")
            value = data[pos : pos + size]
            pos += size
            if wire != 2:
                # Preserve the distinction: fixed32/fixed64 bytes are not strings/messages.
                value = (wire, value)
        else:
            raise ValueError("unsupported_wire_type")
        result.setdefault(number, []).append(value)
    return result

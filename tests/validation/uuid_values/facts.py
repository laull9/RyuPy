"""固定输出；随机值只验证结构和往返，不输出随机数据。"""

import sys
import uuid
from uuid import UUID, uuid4


def show(u):
    v = UUID(str(u))
    print(str(u), repr(u), u.urn, u.hex)
    print(u.bytes.hex(), u.bytes_le.hex(), u.fields)
    print(u.int, int(u), hash(u), hash(u.int))
    print(u.time_low, u.time_mid, u.time_hi_version, u.clock_seq_hi_variant,
          u.clock_seq_low, u.node, u.clock_seq, u.time)
    print(u.version, u.variant)
    print(type(u) is UUID, isinstance(u, UUID), u.__class__ is UUID, u is v, u == v, u != v,
          hash(u) == hash(v), len({u, v}), u.int is u.int)
    print(UUID(hex=u.hex) == u, UUID(bytes=u.bytes) == u,
          UUID(bytes_le=u.bytes_le) == u, UUID(fields=u.fields) == u, UUID(int=u.int) == u)
    d = {u: "equal"}
    print(d[v], UUID(int=0) <= u, u < UUID(int=(1 << 128) - 1))
    try:
        u.int = 0
    except Exception as e:
        print(type(e).__name__, str(e))


if "--unsupported" in sys.argv:
    for name in ("SafeUUID", "uuid1", "uuid3", "uuid5", "getnode"):
        try:
            getattr(uuid, name)
        except AttributeError:
            print("absent", name)
    try:
        UUID(int=1, is_safe=None)
    except NotImplementedError:
        print("unsupported is_safe")
    try:
        UUID(int=1).is_safe
    except NotImplementedError:
        print("unsupported is_safe property")
else:
    print(UUID is uuid.UUID, uuid4 is uuid.uuid4, UUID.__name__, UUID.__module__)
    n = 123456789123456789123456789123456789
    x = UUID(int=n)
    print(x.int is n, int(x) is n, UUID(fields=list(x.fields)) == x, x == "abc", "abc" == x)
    print(UUID(hex="0x" + "1" * 30), UUID(hex="1" * 30 + "_2"))
    for value in (uuid.NAMESPACE_DNS, uuid.NAMESPACE_URL, uuid.NAMESPACE_OID, uuid.NAMESPACE_X500):
        print(value.hex)
    for txt in (
        "550e8400-e29b-41d4-a716-446655440000", "urn:uuid:550E8400e29B41d4a716446655440000",
        "{550e8400-e29b-41d4-a716-446655440000}", "00000000000000000000000000000000",
        "ffffffffffffffffffffffffffffffff", "550e8400e29b41d4c716446655440000",
    ):
        show(UUID(txt))

    for i in range(1, 6):
        raw = UUID(int=(1 << 128) - 1, version=i)
        print(raw.hex, raw.version, raw.variant)
    for high in range(16):
        u = UUID(int=(high << 60) | (high << 76))
        print(high, u.version, u.variant)

    for operation in (
        lambda: UUID(), lambda: UUID("0" * 32, int=5), lambda: UUID("bad"),
        lambda: UUID("g" * 32), lambda: UUID(3), lambda: UUID(bytes=b"x"),
        lambda: UUID(bytes_le=b"xx"), lambda: UUID(bytes="1" * 16),
        lambda: UUID(bytes_le="abcdefghijklmnop"),
        lambda: UUID(bytes_le=bytearray(b"abcdefghijklmnop")),
        lambda: UUID(bytes=bytearray(b"abcdefghijklmnop")),
        lambda: UUID(fields=(0, 65536, 0, 0, 0, 0)),
        lambda: UUID(int=1, version="4"), lambda: UUID(hex="0" * 31 + "_"),
        lambda: UUID(foo="bar"), lambda: uuid4(x=1), lambda: x < "abc",
        lambda: UUID(fields=(1, 2)), lambda: UUID(fields=(1 << 32, 0, 0, 0, 0, 0)),
        lambda: UUID(fields=(0, 0, 0, 0, 0, -1)), lambda: UUID(int=-1),
        lambda: UUID(int=1 << 128), lambda: UUID(int=0, version=0), lambda: UUID(int=0, version=6),
    ):
        try:
            print("accepted", operation())
        except Exception as e:
            print(type(e).__name__, str(e))

    found = set()
    for i in range(128):
        u = uuid4()
        assert type(u) is UUID and isinstance(u, UUID)
        assert u.version == 4 and u.variant == uuid.RFC_4122
        assert u.bytes[6] >> 4 == 4 and u.bytes[8] >> 6 == 2
        assert str(UUID(u.hex)) == str(u) and u == UUID(bytes_le=u.bytes_le)
        found.add(u)
    print("random format", len(found))

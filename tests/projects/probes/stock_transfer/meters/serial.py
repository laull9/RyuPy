from . import series

def issue(n):
    from luhn import append, verify
    s = append(str(n))
    bad = s[:-1] + str((int(s[-1]) + 1) % 10)
    return s, verify(s), verify(bad)

def process(count):
    accepted = 0
    rejected = 0
    checksum = 0
    for i in range(count):
        serial, ok, failure = issue(series + i)
        if ok:
            accepted += 1
        if not failure:
            rejected += 1
        checksum += int(serial)
    return accepted, rejected, checksum

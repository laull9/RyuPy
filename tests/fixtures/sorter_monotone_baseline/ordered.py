# Ordered exact primitive keys: real stable result identity, key visits and input ownership.
events = []

def key(row):
    events.append(row[1])
    return row[0]

for n in (32, 33, 4096):
    for reverse in (False, True):
        for ties in (False, True):
            data = []
            for i in range(n):
                k = 100000 if ties else 100000 + ((n - 1 - i) if reverse else i) // 2
                data.append((k, i))
            events.clear()
            output = sorted(data, key=key, reverse=reverse)
            assert output is not data
            assert events == list(range(n))
            for i in range(n):
                assert output[i] is data[i]
            work = list(data)
            alias = work
            events.clear()
            work.sort(key=key, reverse=reverse)
            assert alias is work and events == list(range(n))
            for i in range(n):
                assert work[i] is data[i]
            print("ordered-key", n, reverse, ties, len(events), output[0][0], output[-1][0])
        ints = []
        for i in range(n):
            value = 100000 + ((n - 1 - i) if reverse else i) // 2
            ints.append(value)
        values = sorted(ints, reverse=reverse)
        assert values is not ints
        for i in range(n):
            assert values[i] is ints[i]
        work = list(ints)
        work.sort(reverse=reverse)
        for i in range(n):
            assert work[i] is ints[i]
        print("ordered-nokey", n, reverse, len(values), values[0], values[-1])

# Independent common-version literal reverse control; original callback_order remains unchanged.
source = [3, 1, 2]
events = []
def key(value):
    events.append(value)
    if value == 3:
        source[0] = 10
        source.append(4)
        events.append(sorted(source))
    return value
result = sorted(source, key=key, reverse=True)
print('literal', result, source, events)
result[0] = -5
source.append(17)
print('isolated', result, source)
another = [4, 1, 3, 2]
trace = []
def parity(value):
    trace.append(value)
    if value == 4:
        another[1] = -1
        another.append(99)
        print('nested', sorted(another))
    return value % 2
second = sorted(another, key=parity, reverse=False)
print('stable', second, another, trace)
second.append(40)
print('separate', second, another)

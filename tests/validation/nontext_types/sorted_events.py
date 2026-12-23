from sortedcontainers import SortedList, SortedDict, SortedSet
times = SortedList()
pending = SortedDict()
active = SortedSet()
for i in range(4096):
    t = (i * 131) % 4096
    pending[t] = i
    times.add(t)
    active.add(i)
for t in range(1000, 1010):
    active.remove(pending[t])
    del pending[t]
    times.remove(t)
print(len(times), len(pending), len(active))
print(times[1990], times[1991], times[2990])
print(active[0], active[-1])
total = 0
for t in times:
    item = pending[t]
    if item in active:
        total += item
print(total)

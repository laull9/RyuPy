"""Hourly public aggregate pageview business report, exact fixed projection."""
import sys
from sortedcontainers import SortedList

class PageTotals:
    def __init__(self):
        self.desktop = 0
        self.mobile = 0

    def record(self, device, count):
        if device == 0:
            self.desktop += count
        else:
            self.mobile += count

def report(hour):
    pages = {}
    desktop = 0
    mobile = 0
    with open("traffic-" + str(hour) + ".tsv", "r", encoding="ascii") as f:
        for line in f:
            parts = line.split("\t")
            key = int(parts[0])
            device = int(parts[1])
            count = int(parts[2])
            item = pages.get(key)
            if item is None:
                item = PageTotals()
                pages[key] = item
            item.record(device, count)
            if device == 0:
                desktop += count
            else:
                mobile += count

    # Bounded top-100 hourly report; total desc, page ID asc on ties.
    top = SortedList()
    for key in pages:
        counts = pages[key]
        item = (counts.desktop + counts.mobile, -key, counts.desktop, counts.mobile)
        if len(top) < 100:
            top.add(item)
        elif item > top[0]:
            top.pop(0)
            top.add(item)
    print("traffic", hour, len(pages), desktop, mobile)
    for i in range(len(top) - 1, -1, -1):
        total, negative_key, d, m = top[i]
        print(-negative_key, total, d, m)

for hour in range(int(sys.argv[1])):
    report(hour)

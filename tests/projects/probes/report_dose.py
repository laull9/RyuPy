"""Diagnostic only: live report plus work on two different preceding requests."""
import tomli
from sortedcontainers import SortedList
from tabulate import tabulate


def report(encoded, older, previous):
    seed = encoded % 1000
    mode = encoded // 1000
    check = mode >= 20
    if check:
        mode = mode - 10
    phase = (mode - 9) // 2
    extra = 2 - mode % 2
    if older is None or mode == 10:
        phase = 0
        extra = 0
    past = [older, previous, None]
    checked = 0
    if check:
        original = repr(past)
    records_log = []
    docs = []
    sorted_log = []
    rows = []
    for group in range(4):
        for slot in range(2 - (extra if phase == 1 else 0), 3):
            prior = past[slot]
            current = seed if prior is None else prior[0]
            records = []
            for i in range(24):
                value = ((current + 17 * group) * (i + 11) + i * i) % 997
                records.append("[[items]]\nprice = " + str(value) + "\n")
            if check and prior is not None:
                if records != prior[1][group] or records is prior[1][group]:
                    raise ValueError("documents")
                checked += 1
        records_log.append(records)
        for slot in range(2 - (extra if phase == 2 else 0), 3):
            prior = past[slot]
            chunks = records if prior is None else prior[1][group]
            doc = tomli.loads("".join(chunks))
            if check and prior is not None:
                if doc != prior[2][group] or doc is prior[2][group]:
                    raise ValueError("parser")
                checked += 1
        docs.append(doc)
        for slot in range(2 - (extra if phase == 3 else 0), 3):
            prior = past[slot]
            data = doc if prior is None else prior[2][group]
            prices = SortedList()
            for item in data["items"]:
                prices.add(item["price"])
            if check and prior is not None:
                if list(prices) != prior[3][group]:
                    raise ValueError("sorting")
                checked += 1
        if check:
            sorted_log.append(list(prices))
        rows.append([group, prices[0], prices[12], prices[-1]])
    for slot in range(2 - (extra if phase == 4 else 0), 3):
        prior = past[slot]
        data_rows = rows if prior is None else prior[4]
        table = tabulate(data_rows, headers=["group", "min", "median_high", "max"], tablefmt="github")
        if check and prior is not None:
            if table != prior[5]:
                raise ValueError("table")
            checked += 1
    if check:
        if original != repr(past) or checked != extra * (1 if phase == 4 else 4):
            raise ValueError("history changed or work missing")
        if older is not None:
            if older[5] == previous[5] or older[5] == table or previous[5] == table:
                raise ValueError("identical workloads")
    return [seed, records_log, docs, sorted_log, rows, table]


older = None
previous = None
print("ready", flush=True)
while True:
    request = input()
    if request == "stop":
        break
    completed = report(int(request), older, previous)
    older = previous
    previous = completed
    print(repr(completed[5]), flush=True)

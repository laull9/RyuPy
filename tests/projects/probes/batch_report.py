"""驻留组合对照：解析多组报价、维护有序样本、输出完整分组报表。非第 21 个项目。"""
import tomli
from sortedcontainers import SortedList
from tabulate import tabulate


def report(seed):
    rows = []
    for group in range(4):
        # 每批都生成新文档，不给反复查询同一解析结果或报表缓存计功。
        records = []
        for i in range(24):
            value = ((seed + 17 * group) * (i + 11) + i * i) % 997
            records.append("[[items]]\nprice = " + str(value) + "\n")
        doc = tomli.loads("".join(records))
        prices = SortedList()
        for item in doc["items"]:
            prices.add(item["price"])
        rows.append([group, prices[0], prices[12], prices[-1]])
    return tabulate(rows, headers=["group", "min", "median_high", "max"], tablefmt="github")


print("ready", flush=True)
while True:
    request = input()
    if request == "stop":
        break
    print(repr(report(int(request))), flush=True)

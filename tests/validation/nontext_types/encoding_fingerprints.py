# 对每个成员保留同样的 1 KiB 编码指纹输入，记录完整上游 detect 结果，不筛除未知标签或二进制。
from chardet import detect

with open("files.tsv", "r", encoding="utf-8") as stream:
    for row in stream.read().splitlines():
        name, path = row.split("\t")
        with open(path, "rb") as source:
            sample = source.read(1024)
        print(name, detect(sample))

from binaryornot.check import is_binary

with open("files.tsv", "r", encoding="utf-8") as stream:
    for row in stream.read().splitlines():
        columns = row.split("\t")
        print(columns[0], is_binary(columns[1]))

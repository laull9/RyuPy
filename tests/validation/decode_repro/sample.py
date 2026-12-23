# 从实际失败的第 427 份上游输入提取编码/前 1024 字节，独立对照两个调用。
import chardet
with open("sample.bin","rb") as fh:
    sample=fh.read(1024)
detected=chardet.detect(sample)
print(detected["encoding"], detected["confidence"])
try:
    print("pos", len(sample.decode(detected["encoding"])))
except Exception as error:
    print("pos-error",type(error).__name__,str(error))
try:
    print("kw", len(sample.decode(encoding=detected["encoding"])))
except Exception as error:
    print("kw-error",type(error).__name__,str(error))

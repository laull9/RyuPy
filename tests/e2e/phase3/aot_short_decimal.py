# 短十进制文本只在完整匹配时直接返回；边缘输入仍须保持原语法、异常与整数宽度。
for text in ["0", "00017", "999999999999999999", "1000000000000000000",
             "9223372036854775807", "9223372036854775808", "-9223372036854775809",
             "+17", "-0", " 23\t", "1_234", "１２３", "٩0"]:
    print(int(text), int(text, 10))
for text in ["", "00x", "9_", "2\x00", "1__2", "12345678901234567x"]:
    try:
        int(text)
    except ValueError as error:
        print(str(error))
print(int("17", 8), int("17", 16), int(b"17"))
try:
    int("017", 0)
except ValueError as error:
    print(str(error))

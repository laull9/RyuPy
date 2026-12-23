# 验证原生计数循环越过 i64 边界时按正常耗尽处理。
def argument(mark: int, value: int) -> int:
    print("arg", mark)
    return value

def lane(begin: int, end: int, stride: int, mode: int) -> int:
    seen = 0
    for i in range(argument(1, begin), argument(2, end), argument(3, stride)):
        print("body", i)
        i = 7
        seen += 1
        if mode == 2 or seen == 6:
            break
        if mode == 1:
            continue
    else:
        print("else", seen)
    return seen

print(lane(9223372036854775806, 9223372036854775807, 2, 0))
print(lane(9223372036854775806, 9223372036854775807, 2, 1))
print(lane(9223372036854775806, 9223372036854775807, 2, 2))
print(lane(-9223372036854775807, -9223372036854775807 - 1, -2, 1))
print(lane(-9223372036854775807 - 1, 9223372036854775807, 9223372036854775807, 0))
print(lane(9223372036854775807, -9223372036854775807 - 1, -9223372036854775807 - 1, 0))
print(lane(0, -9223372036854775807 - 1, -9223372036854775807 - 1, 0))
print(lane(4, 4, 2, 0))
print(lane(2, 4, -1, 0))
print(lane(9, -2, -3, 0))

def unit_up(begin: int, end: int) -> int:
    visits = 0
    for i in range(begin, end):
        visits += 1
    return visits

def unit_down(begin: int, end: int) -> int:
    visits = 0
    for i in range(begin, end, -1):
        visits += 1
    return visits

def fixed(begin: int, end: int) -> int:
    visits = 0
    for i in range(begin, end, 2):
        print("fixed", i)
        visits += 1
    else:
        print("fixed else")
    return visits

print(unit_up(9223372036854775806, 9223372036854775807))
print(unit_down(-9223372036854775807, -9223372036854775807 - 1))
print(fixed(9223372036854775806, 9223372036854775807))

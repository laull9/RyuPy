def one(begin, end, stride, mode):
    seen = 0
    for i in range(begin, end, stride):
        print(mode, i)
        seen += 1
        if mode == "break" or seen == 3:
            break
        if mode == "continue":
            continue
    else:
        print("else", mode)
one(9223372036854775806, 9223372036854775807, 2, "body")
one(9223372036854775806, 9223372036854775807, 2, "continue")
one(9223372036854775806, 9223372036854775807, 2, "break")
one(-9223372036854775807, -9223372036854775807 - 1, -2, "body")
one(-9223372036854775807, -9223372036854775807 - 1, -2, "continue")

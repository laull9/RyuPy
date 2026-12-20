def value():
    return 7

source = iter(value, None)
print(next(source))

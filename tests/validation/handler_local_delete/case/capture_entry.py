import subject
def single(value):
    print('called', value)
    return value

call = subject.wrap(single)
print(call(1, 2, 3))
print(call(4, 5, 6))

def provide(n):
    print("called", n)
    return [41]
def example(range):
    for i in range(3):
        print("parameter", i)
example(provide)

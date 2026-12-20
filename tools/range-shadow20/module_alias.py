def range(n):
    print("called", n)
    return [41]
alias = range
for i in alias(3):
    print("alias", i)

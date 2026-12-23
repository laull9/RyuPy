def twice(value):
    return value+value
alias=twice
def invoke():
    return alias(7)
print(invoke())

def call_alias():
    return alias()
alias = globals
def owner():
    return globals()
print(call_alias() is owner())

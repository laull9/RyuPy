import math
fallback="global"
alias="global alias"
if False:
    only_local=0
def before():
    try:
        return Owner
    except NameError:
        return "unbound"
class Owner:
    seen=before()
    import math as alias
    if True:
        import math as only_local
        import math as fallback
    elif False:
        import missing_never_execute
    else:
        import missing_never_execute
    observed=fallback.sqrt(16)
    def method(self):
        return alias, self.alias.sqrt(25)
class Other:
    if False:
        import math as fallback
        import missing_never_execute
    observed=fallback
print(Owner.seen, Owner.alias is math, Owner.observed, Owner.method(Owner()))
print(Other.observed, alias, fallback)
try:
    print(only_local)
except NameError:
    print("not leaked")

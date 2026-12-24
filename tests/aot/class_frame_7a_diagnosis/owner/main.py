import owner
print("class",owner.Factory.__module__,owner.Factory.owner)
print("collections",owner.Factory.Plain.__module__,owner.Factory.Plain(7).x)
print("typing",owner.Factory.Typed.__module__,owner.Factory.Typed(8).value)

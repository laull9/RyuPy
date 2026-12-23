import fixtures.star_self as owner
before = owner.key
print("before", before is owner.sub.key)

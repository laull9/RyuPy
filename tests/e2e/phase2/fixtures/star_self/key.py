import fixtures.star_self as owner
print("during", owner.key is owner.sub.key, owner.before is owner.key)
marker = [7]

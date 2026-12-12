import fixtures.star_self as owner
print("failing", owner.failed is owner.sub.failed)
raise ValueError("failed")

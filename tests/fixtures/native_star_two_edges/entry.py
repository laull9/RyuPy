import sys
import pulley
p = pulley.state()
print(p is pulley.__dict__, pulley.first, pulley.shared, pulley.private_alias, pulley._spare, pulley.untouched)
print(pulley.zinc is sys.modules['pulley.zinc'], pulley.amber is sys.modules['pulley.amber'])

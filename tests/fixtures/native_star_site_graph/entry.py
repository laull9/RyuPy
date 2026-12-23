import sys
import pulley
print(pulley.state() is pulley.__dict__, pulley.first, pulley.second, pulley.third, pulley.shared, pulley._spare)
print(pulley.zinc is sys.modules['pulley.zinc'], pulley.amber is sys.modules['pulley.amber'], pulley.copper is sys.modules['pulley.copper'])

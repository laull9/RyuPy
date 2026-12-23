import sys
try:
    import orchard
except AttributeError as e:
    print(type(e).__name__)
bank=sys.modules['orchard.values']
shelf=sys.modules['orchard.shelf']
print('orchard' in sys.modules,'orchard.shelf.forward' in sys.modules,shelf.label,bank.kept)
bank.missing=27
import orchard
print(orchard.kept,orchard.missing,'shelf' in orchard.__dict__,'values' in orchard.__dict__)
print(sys.modules['orchard.shelf.forward'] is shelf.forward,sys.modules['orchard.values'] is bank)

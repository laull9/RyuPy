import sys
try:
    import canal.deck
except ValueError:
    print('failed','canal' in sys.modules,'canal.marker' in sys.modules,'canal.deck' in sys.modules)
import canal.deck
print(canal.deck.total(7),canal.deck is sys.modules['canal.deck'],'marker' in canal.namespace())

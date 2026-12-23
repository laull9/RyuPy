import sys
import workshop
print(workshop.version,workshop.calls,workshop.namespace() is workshop.__dict__)
import workshop.deck
print(workshop.deck.consume(7),workshop.deck.old is workshop.deck.leaf.keep)
print(workshop.calls,workshop.namespace()['deck'] is sys.modules['workshop.deck'])

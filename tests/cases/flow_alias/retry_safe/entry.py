import sys,journal
try: import consumer
except ValueError: print('failed',journal.attempt,'origin' in sys.modules,'consumer' in sys.modules)
import consumer
print('retried',journal.attempt,consumer.provider.label)

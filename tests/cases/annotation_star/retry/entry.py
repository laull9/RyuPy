import sys,journal
try: import consumer
except ValueError: print('failed', 'origin' in sys.modules,'consumer' in sys.modules,journal.marks)
import consumer,origin
print('retried',consumer.value,consumer.final,hasattr(consumer,'withheld'),list(origin.__annotations__),journal.marks)

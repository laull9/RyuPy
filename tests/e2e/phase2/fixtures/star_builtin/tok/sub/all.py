__all__ = []
import fixtures.star_builtin.consumer as consumer
print("during", consumer.early() is consumer.saved, hasattr(consumer, "all"))

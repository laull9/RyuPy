import inspect
print(hasattr(inspect, "isroutine"), hasattr(inspect, "isgeneratorfunction"),
      hasattr(inspect, "iscoroutinefunction"), hasattr(inspect, "isasyncgenfunction"))

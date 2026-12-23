__all__ = []
import fixtures.star_builtin.retained as retained
import fixtures.star_builtin.failing as failing
retained.owner = failing
print("failing", failing.read() is failing.old)
raise ValueError("failed initialization")

# CP-only: actual subclass override and explicit built-in base descriptor.
class Derived(int):
    def bit_length(self):
        return 99
    def bit_count(self):
        return 98

value = Derived(-13)
print("subclass-length", value.bit_length(), int.bit_length(value))
print("subclass-count", value.bit_count())
try:
    print("subclass-root-count", int.bit_count(value))
except AttributeError as error:
    print("subclass-root-count", type(error).__name__, str(error))

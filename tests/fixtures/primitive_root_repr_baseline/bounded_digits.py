# Default CP decimal boundary only. 4301 decimal digits, no configuration or giant allocation.
def slots(value):
    return int.__repr__(value)
def observe(label, route, call, number):
    try:
        text = call(number)
    except (ValueError, AttributeError, OverflowError) as error:
        print("decimal", label, route, type(error).__name__, str(error))
    else:
        print("decimal", label, route, "length", len(text))
for label, number in (("within", 1 << 14284), ("over", 1 << 14285)):
    observe(label, "public-repr", repr, number)
    observe(label, "root-repr", slots, number)
    observe(label, "public-format", format, number)

import sys

def inspect_pair(label, pair, payload):
    index, value = pair
    print(label, index, type(index) is int, value is payload)

def emit(start, key):
    payload = []
    data = [payload, payload, payload]
    if key:
        cursor = enumerate(data, start=start)
    else:
        cursor = enumerate(data, start)
    inspect_pair("next", next(cursor), payload)
    inspect_pair("next", next(cursor), payload)
    inspect_pair("next", next(cursor), payload)
    print("fallback", next(cursor, "done"))
    print("again", next(cursor, "done"))
    for pair in list(enumerate(data, start)):
        inspect_pair("list", pair, payload)
    for i, v in enumerate(data, start):
        inspect_pair("for", (i, v), payload)
    rows = [(i, v) for i, v in enumerate(data, start)]
    for pair in rows:
        inspect_pair("comprehension", pair, payload)

def source(events, payload, fail):
    events.append("first")
    yield payload
    events.append("second")
    yield payload
    events.append("end")
    if fail:
        raise ValueError("source failed")

def callbacks(start, fail):
    events = []
    payload = []
    cursor = enumerate(source(events, payload, fail), start)
    print("before", events)
    inspect_pair("callback", next(cursor), payload)
    print("after1", events)
    inspect_pair("callback", next(cursor), payload)
    print("after2", events)
    try:
        print("end", next(cursor, "done"))
    except ValueError as error:
        print("error", str(error))
    print("after3", events)
    print("again", next(cursor, "done"), events)

case = sys.argv[1]
if case == "default":
    payload = []
    cursor = enumerate([payload])
    inspect_pair("default", next(cursor), payload)
    print("fallback", next(cursor, "done"))
    print("empty", next(enumerate([]), "done"))
elif case == "callbacks":
    callbacks(0, False)
    callbacks(0, True)
elif case == "boundary-callbacks":
    callbacks(9223372036854775807, False)
    callbacks(9223372036854775807, True)
else:
    starts = {
        "zero": 0, "false": False, "true": True, "negative": -5,
        "max-1": 9223372036854775806, "max": 9223372036854775807,
        "max+1": 9223372036854775808, "min-1": -9223372036854775809,
        "min": -9223372036854775808, "min-2": -9223372036854775810,
        "wide-positive": 1267650600228229401496703205376,
        "wide-negative": -1267650600228229401496703205376,
    }
    for key in (False, True):
        print("keyword", key)
        try:
            emit(starts[case], key)
        except TypeError as error:
            print("TypeError", str(error))
print("finished", case)

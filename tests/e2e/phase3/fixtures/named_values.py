import fixtures.named_state as state

state.tries += 1
if state.tries == 1:
    (delayed := ["first"])
    raise ValueError("retry")
try:
    print(delayed)
except NameError:
    print("reset")

def read():
    return cfg

if False and (cfg := 1):
    print("wrong")
try:
    print(read())
except NameError:
    print("not bound")

def observe(value):
    print("visible", value is read())
    return isinstance(value, list)

rows = {"a": {"default": []}, "b": {}, "c": {"default": [2]}}
configs = {
    name: (cfg if observe(cfg := info["default"]) else list(cfg)) if "default" in info else None
    for name, info in rows.items()
}
print(configs, read() is configs["c"])

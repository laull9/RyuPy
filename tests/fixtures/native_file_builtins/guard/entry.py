import sys
canonical = __builtins__
table = canonical.__dict__
original = table["len"]
receipt = "mutation of canonical builtins dictionary requires dynamic builtin dispatch"
def exercise(label, op):
    try:
        op()
    except NotImplementedError as exc:
        print(label, str(exc) == receipt)
    else:
        print(label, "CP")
def set_value():
    table["len"] = original
def delete_value():
    del table["len"]
    table["len"] = original
def pop_value():
    table.pop("len")
    table["len"] = original
def clear_values():
    backup = table.copy()
    table.clear()
    table.update(backup)
def update_value():
    table.update({"len": original})
def insert_default():
    table.setdefault("___guard_probe", 13)
    del table["___guard_probe"]
exercise("set", set_value)
exercise("delete", delete_value)
exercise("pop", pop_value)
exercise("clear", clear_values)
exercise("update", update_value)
exercise("setdefault", insert_default)
print("unchanged", table["len"] is original, len([1, 2, 3]), "___guard_probe" in table)
try:
    setattr(sys.modules["__main__"], "__builtins__", {})
except NotImplementedError as exc:
    print("external", str(exc) == "external script builtins replacement requires a proven frame profile")
else:
    setattr(sys.modules["__main__"], "__builtins__", canonical)
    print("external", "CP")

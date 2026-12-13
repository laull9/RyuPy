"""失败导入与成功导入后类体失败，都不应发布半成品类或覆盖同名模块槽。"""
Victim = "prior"
edge_missing_xyz = "unmodified"
try:
    class Victim:
        import edge_missing_xyz
        print("unexpected")
except ModuleNotFoundError:
    print("failed", Victim, edge_missing_xyz)


def fail():
    raise ValueError("after import")


Ready = "old"
try:
    class Ready:
        import edge_local
        fail()
except ValueError:
    print("retained", Ready)


class Complete:
    import edge_local


print("cached", Complete.edge_local.token)

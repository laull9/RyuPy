"""只有类套件引用本地依赖；同名全局不应被覆盖。"""
edge_local = "module"
enabled = False


class Skip:
    if enabled:
        import edge_local
    fallback = edge_local


print("before", Skip.fallback)
enabled = True


class Active:
    previous = edge_local
    if enabled:
        import edge_local
        during = edge_local
    after = edge_local

    def read(self, captured=edge_local):
        return self.edge_local is captured, edge_local


class Again:
    import edge_local


print(Active.previous, Active.during is Active.after, Active.after.token)
print(Active.edge_local is Again.edge_local, edge_local)
print(Active().read())

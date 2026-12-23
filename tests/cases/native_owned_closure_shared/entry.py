def read_cells(fn,peer,other,zero,root):
    try:
        cells=fn.__closure__
    except NotImplementedError as e:
        print("cell-refused",str(e))
    else:
        p=peer.__closure__
        o=other.__closure__
        print("cells",cells is fn.__closure__,cells[0] is p[0],cells[1] is p[1],cells[0] is not o[0],cells[1] is not o[1],type(cells[0]).__name__)
        cells[0].cell_contents="retuned"
        cells[1].cell_contents={"count":10}
        print("shared",fn("write"),peer(),other("control"))
        del cells[0].cell_contents
        try: print(cells[0].cell_contents)
        except ValueError: print("empty")
        try: fn("missing")
        except NameError: print("name-error")
        cells[0].cell_contents="restored"
        print("restored",peer(),fn("done"))
    for label,f in (("zero-nested",zero),("zero-root",root)):
        try: print(label,f.__closure__ is None)
        except NotImplementedError as e: print(label,"refused",str(e))
    try: fn.__closure__=()
    except AttributeError: print("assign-readonly")
    try: del fn.__closure__
    except AttributeError: print("delete-readonly")
import plugin
first,peer,zero=plugin.install("orders")
other,_,_=plugin.install("audit")
print("before",first("open"),peer(),other("open"),zero(),plugin.root_value())
print("owner",first.__globals__ is plugin.namespace,peer.__globals__ is first.__globals__,zero.__globals__ is first.__globals__)
read_cells(first,peer,other,zero,plugin.root_value)

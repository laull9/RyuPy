import keeper
try:
    import worker
except ValueError:
    print("failed")
import worker
import witness
current=worker.read
print("different",witness.old is not worker,witness.callback is not current)
print("values",witness.old.label,worker.label,witness.callback(),current())
witness.old.label="kept"
worker.read=witness.callback
print("restored",worker.read(),current(),witness.old is not worker)

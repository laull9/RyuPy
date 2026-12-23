try:
    import worker
except ValueError:
    print("failed")
import worker
print("ready",worker.value())

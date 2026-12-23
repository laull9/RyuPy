try:
    import origin
except ValueError:
    print("retry")
import origin
import peer
print(peer.snapshot,origin.n,origin.read())

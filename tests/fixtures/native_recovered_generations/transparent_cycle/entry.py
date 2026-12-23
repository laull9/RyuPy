try:
    import left
except ValueError:
    print("unexpected")
import left
print("cycle",left.right.left is left)

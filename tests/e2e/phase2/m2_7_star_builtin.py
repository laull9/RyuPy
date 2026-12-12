# No del: the builtin fallback must come from the potential import, not a deletion.
import fixtures.star_builtin.consumer
import fixtures.star_builtin.retained as retained
try:
    import fixtures.star_builtin.failing
except ValueError:
    print("preserved", retained.owner.all is retained.owner.old, retained.owner.read() is retained.owner.old)

class Owner:
    import localpkg.child, localpkg.child as leaf
    seen=localpkg.child is leaf
    answer=leaf.answer
print(Owner.seen, Owner.answer, Owner.localpkg.child is Owner.leaf)
import localpkg.child
print(localpkg.child is Owner.leaf)

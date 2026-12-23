import keeper
label="old" if keeper.attempt==0 else "new"
def read():
    return label
import relay
if keeper.attempt==0:
    keeper.attempt=1
    raise ValueError("explicit")

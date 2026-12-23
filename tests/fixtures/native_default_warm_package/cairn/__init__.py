import counter
counter.attempt+=1
from cairn import node as seen
if counter.attempt==1:
 raise ValueError('retry')

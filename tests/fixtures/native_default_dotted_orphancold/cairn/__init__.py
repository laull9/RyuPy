import counter
counter.attempt += 1
import cairn.leaf
if counter.attempt==1: raise ValueError('bad')

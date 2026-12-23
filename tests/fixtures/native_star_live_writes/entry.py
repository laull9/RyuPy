import loom
import sys
print(loom.observed())
print(loom.still is loom.old,loom.keep is loom.source.keep,loom.pick is loom.overlay.pick)
print(loom.source is sys.modules['loom.source'],loom.overlay is sys.modules['loom.overlay'])

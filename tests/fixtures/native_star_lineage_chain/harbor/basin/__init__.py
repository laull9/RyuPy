from .. import log
log.append('inner')
def namespace():
    return globals()

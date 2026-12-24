def run(parent):
    global __package__
    __package__=parent
    left=right='unchanged'
    try:
        from .side import left,right
    except ValueError:
        print('not_bound',left,right)
    else:
        print('bound',left,right)

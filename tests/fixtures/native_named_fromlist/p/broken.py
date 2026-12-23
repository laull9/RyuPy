import p
p.events.append('broken-body')
raise ValueError('broken child')

from datetime import date, datetime, timedelta, timezone

def show(label, value, fmt):
    try:
        result = value.strftime(fmt)
    except (AttributeError, TypeError, ValueError, NotImplementedError) as exc:
        print(label, 'error', type(exc).__name__, str(exc))
    else:
        print(label, 'value', repr(result))

v = datetime(2024, 2, 29, 13, 14, 15, 16, tzinfo=timezone.utc)
for label, spec in [
    ('empty', ''), ('literal', '年🐍\n'), ('percent', '%%:%Y:%%z'),
    ('nul', 'x\x00%Y'), ('surrogate', chr(0xd800)), ('unknown', '%Q'),
    ('trailing', '%'), ('width', '%4Y'), ('no-pad', '%-d'),
    ('locale', '%a|%A|%b|%B|%p|%c|%x|%X'), ('iso-week', '%G|%V|%U|%W'), ('offset-colon', '%:z'),
    ('none', None), ('integer', 17), ('bytes', b'%Y'),
]:
    show('format-'+label, v, spec)
for mode in ['omitted', 'keyword', 'extra', 'unknown-keyword']:
    try:
        if mode == 'omitted':
            result = v.strftime()
        elif mode == 'keyword':
            result = v.strftime(format='%Y-%m-%d')
        elif mode == 'extra':
            result = v.strftime('%Y', '%m')
        else:
            result = v.strftime(fmt='%Y')
    except (AttributeError, TypeError, ValueError, NotImplementedError) as exc:
        print('call-'+mode, 'error', type(exc).__name__, str(exc))
    else:
        print('call-'+mode, 'value', repr(result))
print('old-guards', v.isoformat(), v.timestamp(), v.date(), v.weekday(), v.fold,
      v.tzinfo is timezone.utc, datetime.combine(v.date(), v.timetz()).isoformat())

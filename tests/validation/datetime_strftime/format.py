from datetime import date, datetime, timedelta, timezone

def show(label, value, fmt):
    try:
        result = value.strftime(fmt)
    except (AttributeError, TypeError, ValueError) as exc:
        print(label, 'error', type(exc).__name__, str(exc))
    else:
        print(label, 'value', repr(result))

fmt = '%Y|%y|%m|%d|%H|%I|%M|%S|%f|%j|%w|%u|%%|%z|%Z'
for label, value in [
    ('date-min', date(1, 1, 1)),
    ('date-pre1000', date(999, 12, 31)),
    ('date-max', date(9999, 12, 31)),
    ('date-century', date(1900, 3, 1)),
    ('date-leap', date(2000, 2, 29)),
    ('date-leap2', date(2024, 2, 29)),
    ('date-sunday', date(2024, 3, 3)),
    ('datetime-min', datetime(1, 1, 1)),
    ('datetime-max', datetime(9999, 12, 31, 23, 59, 59, 999999)),
    ('dt-fold0', datetime(2024, 2, 29, 0, 8, 9, 42, fold=0)),
    ('dt-fold1', datetime(2024, 2, 29, 12, 8, 9, 42, fold=1)),
    ('utc', datetime(2024, 2, 29, 1, 2, 3, 4, tzinfo=timezone.utc)),
    ('plus20', datetime(2024, 2, 29, 1, 2, 3, 4, tzinfo=timezone(timedelta(hours=20)))),
    ('minus30', datetime(2024, 2, 29, 1, 2, 3, 4, tzinfo=timezone(timedelta(minutes=-30)))),
    ('plus-sec-us', datetime(2024, 2, 29, tzinfo=timezone(timedelta(seconds=31, microseconds=7)))),
    ('minus-sec-us', datetime(2024, 2, 29, tzinfo=timezone(-timedelta(hours=2, minutes=3, seconds=4, microseconds=5)))),
    ('zero-name', datetime(2024, 2, 29, tzinfo=timezone(timedelta(), 'test%中'))),
    ('offset-name', datetime(2024, 2, 29, tzinfo=timezone(timedelta(hours=2), '%Y%z中'))),
]:
    show('numeric-'+label, value, fmt)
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
    except (AttributeError, TypeError, ValueError) as exc:
        print('call-'+mode, 'error', type(exc).__name__, str(exc))
    else:
        print('call-'+mode, 'value', repr(result))
print('old-guards', v.isoformat(), v.timestamp(), v.date(), v.weekday(), v.fold,
      v.tzinfo is timezone.utc, datetime.combine(v.date(), v.timetz()).isoformat())

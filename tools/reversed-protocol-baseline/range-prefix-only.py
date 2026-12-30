# Independent direct bounded prefix-only protocol diagnostic; not an edit of old prefix.
for n in (32,16384):
    source=range(n)
    a=reversed(source)
    b=reversed(source)
    f=iter(source)
    print("constructed",n,iter(a) is a,iter(b) is b,a is b)
    print("first-two",next(a),next(a),next(b),next(b),next(f),len(source))

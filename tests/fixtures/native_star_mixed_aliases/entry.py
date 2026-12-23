import sys
import amber
print(amber.View().values(), amber.Original().read(), amber.first,amber.predecessor)
print(amber.Incoming is amber.Original, amber.facade.Token is amber.source.Token, amber.space() is amber.__dict__, amber.facade is sys.modules['amber.facade'])

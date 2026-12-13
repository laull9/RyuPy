import re


def probe(self):
        if self._re:
            return self._re

        try:
            return re.compile(self.pattern, self.flags)
        except re.error:
            raise ValueError(f"invalid pattern ({self.pattern!r}) passed to Regex")

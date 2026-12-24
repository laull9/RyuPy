import gettext
a=gettext.NullTranslations()
print(gettext.gettext("hello"),a.gettext("hello"),gettext.ngettext("file","files",2),a.ngettext("file","files",2))

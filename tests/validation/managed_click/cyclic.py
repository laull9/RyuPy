import io
import writer
import addon
print(writer.current() is addon.Alias, addon.Alias is writer.Writer, writer.Writer.__base__ is io.TextIOWrapper)

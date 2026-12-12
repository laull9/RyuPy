from toml.decoder import TomlDecoder
class Substitute:
    def __mro_entries__(self, bases):
        print("hook")
        return (dict,)

value = TomlDecoder(Substitute()).get_empty_inline_table()
print("published", isinstance(value, dict))

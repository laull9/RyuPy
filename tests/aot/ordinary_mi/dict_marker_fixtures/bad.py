from toml.decoder import TomlDecoder
value = TomlDecoder(42).get_empty_inline_table()
print("published")

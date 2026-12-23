class Meta(type):
    pass


class Combined(metaclass=Meta):
    async def method(self):
        return super()


print(type(Combined) is Meta)

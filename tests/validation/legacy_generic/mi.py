class Root:
    pass


class Other:
    pass


class Combined(Root, Other):
    async def method(self):
        return super()


print(Combined.__bases__[0] is Root)

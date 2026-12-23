class Pause:
    def __await__(self):
        return (yield "pause")

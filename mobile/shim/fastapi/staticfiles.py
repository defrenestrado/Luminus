class StaticFiles:
    """Marcador de mount estatico. O adaptador HTTP movel trata /art."""

    def __init__(self, directory="", **kwargs):
        self.directory = directory
        self.kwargs = kwargs

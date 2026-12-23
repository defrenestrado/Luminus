"""No modo celular as variaveis vem do app (SeriousPython.run), nao de .env."""


def load_dotenv(*args, **kwargs):
    return False


def dotenv_values(*args, **kwargs):
    return {}


def find_dotenv(*args, **kwargs):
    return ""

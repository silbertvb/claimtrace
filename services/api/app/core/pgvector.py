"""Utilidades de pgvector, sin nada del dominio."""


def vector_to_text(vector: list[float]) -> str:
    """Vector en el formato de texto de pgvector: '[x1,x2,...]'.

    repr da el float mas corto que se lee de vuelta con el mismo valor, asi
    que no se pierde precision. Se usa con %s::vector.
    """
    return "[" + ",".join(repr(x) for x in vector) + "]"

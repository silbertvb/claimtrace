"""Adaptador de OpenAI para el puerto EmbeddingProvider.

Es la unica pieza que habla con el sistema externo (D5). La clave se lee de la
variable de entorno LLM_API_KEY al crear el objeto; nunca se imprime.
"""

import os

from openai import OpenAI

from app.core.embeddings import EmbeddingProvider, ErrorEmbeddings

# El SDK usa por defecto 600 s y 2 reintentos. TIMEOUT_SEGUNDOS es un valor
# de partida, sin medir. Con 2 reintentos (unos 1,5 s de espera en total)
# fallaron de forma esporadica las primeras llamadas tras un rato sin uso por
# un fallo de resolucion de DNS que dura mas que eso. Con 4 reintentos se
# cubren unos 7 s.
TIMEOUT_SEGUNDOS = 30
MAX_REINTENTOS = 4


class OpenAIEmbeddings(EmbeddingProvider):
    modelo = "text-embedding-3-small"
    dimensiones = 1536

    def __init__(self) -> None:
        clave = os.environ.get("LLM_API_KEY", "")
        if not clave.strip():
            raise ErrorEmbeddings("LLM_API_KEY falta o esta vacia")
        # La clave se pasa de forma explicita: el SDK no lee LLM_API_KEY solo.
        self._cliente = OpenAI(
            api_key=clave,
            timeout=TIMEOUT_SEGUNDOS,
            max_retries=MAX_REINTENTOS,
        )

    def embed(self, textos: list[str]) -> list[list[float]]:
        if not textos:
            raise ErrorEmbeddings("la lista de textos esta vacia")
        # No basta con 'not texto': un texto de solo espacios pasaria y se
        # pagaria un vector sin sentido. isinstance va primero porque
        # .strip() fallaria con AttributeError si llega None o un numero.
        if any(
            not isinstance(texto, str) or not texto.strip()
            for texto in textos
        ):
            raise ErrorEmbeddings("hay un texto vacio o en blanco en la lista")

        try:
            respuesta = self._cliente.embeddings.create(
                model=self.modelo,
                input=textos,
            )
        except Exception as error:
            # Cualquier fallo, no solo OpenAIError: el SDK lanza ValueError
            # ante una respuesta sin datos.
            # Mensaje propio: no se copia el del SDK. El original queda
            # encadenado con `from` para poder depurarlo.
            raise ErrorEmbeddings(
                f"fallo al llamar al proveedor de embeddings ({type(error).__name__})"
            ) from error

        try:
            return self._read_vectors(respuesta, textos)
        except (TypeError, AttributeError) as error:
            raise ErrorEmbeddings(
                "no se pudo procesar la respuesta del proveedor"
                f" ({type(error).__name__})"
            ) from error

    def _read_vectors(
        self, respuesta, textos: list[str]
    ) -> list[list[float]]:
        """Vectores en el orden de `textos`, comprobados."""
        elementos = respuesta.data
        if len(elementos) != len(textos):
            raise ErrorEmbeddings(
                f"el proveedor devolvio {len(elementos)} vectores para {len(textos)} textos"
            )

        # No se confia en el orden de llegada: se coloca cada vector por su `index`.
        if sorted(elemento.index for elemento in elementos) != list(range(len(textos))):
            raise ErrorEmbeddings("los indices de la respuesta no son 0..n-1")
        vectores: list[list[float]] = [[] for _ in textos]
        for elemento in elementos:
            vectores[elemento.index] = elemento.embedding

        for vector in vectores:
            if len(vector) != self.dimensiones:
                raise ErrorEmbeddings(
                    f"un vector mide {len(vector)} dimensiones, se esperaban {self.dimensiones}"
                )
        return vectores

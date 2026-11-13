-- 002-indexaciones.sql
-- Bitacora de indexaciones: una fila por cada pasada del indexador que
-- termina (ADR-004, D3). embebidas y eliminadas son las filas escritas y
-- borradas en la pasada.
-- No incluir BEGIN/COMMIT/ROLLBACK: el ejecutor ya abre la transaccion
-- y un COMMIT aqui rompe la atomicidad con la fila de "migrations".

CREATE TABLE indexaciones (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hash_corpus     text        NOT NULL,
    recuento_corpus integer     NOT NULL,
    modelo          text        NOT NULL,
    dimensiones     integer     NOT NULL,
    embebidas       integer     NOT NULL,
    eliminadas      integer     NOT NULL,
    indexada_en     timestamptz NOT NULL
);
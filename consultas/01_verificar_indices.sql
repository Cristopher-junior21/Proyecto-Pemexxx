-- Solo consulta. No modifica las tablas ni los datos.
USE sistema_capacitacion_cangrejera;
SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, COLUMN_NAME
FROM information_schema.STATISTICS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME IN ('trabajadores', 'cursos')
  AND COLUMN_NAME IN ('numero_ficha', 'clave_evento')
ORDER BY TABLE_NAME, INDEX_NAME;

-- Debe existir un indice con NON_UNIQUE=0 para:
--   trabajadores.numero_ficha
--   cursos.clave_evento
-- En cursos, los eventos historicos con clave NULL pueden conservarse hasta actualizarse.

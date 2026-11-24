-- Ejecutar UNA vez (idempotente) después de la migración de roles v0.6.
-- No elimina usuarios ni modifica contraseñas existentes.
USE sistema_capacitacion_cangrejera;

CREATE TABLE IF NOT EXISTS recuperaciones_contrasena (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    usuario_id BIGINT UNSIGNED NOT NULL,
    codigo_hash VARCHAR(255) NOT NULL,
    creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expira_en DATETIME NOT NULL,
    intentos TINYINT UNSIGNED NOT NULL DEFAULT 0,
    usado_en DATETIME NULL,
    PRIMARY KEY (id),
    INDEX ix_recuperacion_usuario (usuario_id, usado_en, expira_en),
    CONSTRAINT fk_recuperacion_usuario FOREIGN KEY (usuario_id)
       REFERENCES usuarios(id) ON DELETE CASCADE,
    CONSTRAINT chk_recuperacion_intentos CHECK (intentos <= 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SELECT COUNT(*) AS total_recuperaciones FROM recuperaciones_contrasena;

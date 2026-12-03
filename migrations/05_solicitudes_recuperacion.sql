-- v3.0: bandeja de solicitudes para el administrador.
-- Ejecutar tras migrations/04_recuperacion_credenciales.sql.
-- Idempotente: no borra información ni cambia contraseñas.
USE sistema_capacitacion_cangrejera;
CREATE TABLE IF NOT EXISTS solicitudes_recuperacion (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    usuario_id BIGINT UNSIGNED NOT NULL,
    estado ENUM('PENDIENTE','APROBADA','RECHAZADA','COMPLETADA') NOT NULL DEFAULT 'PENDIENTE',
    solicitado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atendido_en DATETIME NULL,
    atendido_por BIGINT UNSIGNED NULL,
    INDEX ix_solicitudes_estado_fecha (estado, solicitado_en),
    INDEX ix_solicitudes_usuario_estado (usuario_id, estado),
    CONSTRAINT fk_sol_rec_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE RESTRICT,
    CONSTRAINT fk_sol_rec_admin FOREIGN KEY (atendido_por) REFERENCES usuarios(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

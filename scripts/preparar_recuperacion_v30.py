"""Preparar tablas de recuperación una sola vez. Ejecución: python -m scripts.preparar_recuperacion_v30"""
from database import conexion as db


def preparar():
    with db.connection() as conn:
        c = conn.cursor()
        try:
            c.execute('''CREATE TABLE IF NOT EXISTS recuperaciones_contrasena (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                usuario_id BIGINT UNSIGNED NOT NULL,
                codigo_hash VARCHAR(255) NOT NULL,
                creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expira_en DATETIME NOT NULL,
                intentos TINYINT UNSIGNED NOT NULL DEFAULT 0,
                usado_en DATETIME NULL,
                INDEX ix_recuperacion_usuario (usuario_id, usado_en, expira_en),
                CONSTRAINT fk_recuperacion_usuario FOREIGN KEY (usuario_id)
                  REFERENCES usuarios(id) ON DELETE CASCADE,
                CONSTRAINT chk_recuperacion_intentos CHECK (intentos <= 5)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci''')
            c.execute('''CREATE TABLE IF NOT EXISTS solicitudes_recuperacion (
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
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci''')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            c.close()

if __name__ == '__main__':
    preparar()
    print('Tablas de recuperación y solicitudes verificadas. No se modificaron usuarios ni contraseñas.')

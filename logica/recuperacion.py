"""Recuperación de acceso local por código temporal de un solo uso.

La creación de códigos está protegida por el login ADMIN, o por las
credenciales de MySQL Server en el procedimiento de emergencia local.
No se usan contraseñas en texto plano ni se solicita correo electrónico.
"""
import secrets
from argon2 import PasswordHasher, exceptions
from database import conexion as db

_hasher = PasswordHasher()
MAX_INTENTOS = 5
MIN_CONTRASENA = 12


def normalizar_codigo(codigo: str) -> str:
    """Permite pegar el código con o sin guiones o espacios."""
    return ''.join(c for c in codigo.lower() if c not in '- \t\r\n')


def generar_codigo() -> str:
    """128 bits de aleatoriedad, presentado en grupos fáciles de copiar."""
    bruto = secrets.token_hex(16)
    return '-'.join(bruto[i:i + 4] for i in range(0, len(bruto), 4))


def registrar_codigo(usuario_id: int, conexion_privilegiada=None) -> str:
    """Emitir un único código válido para un usuario previamente autorizado.

    Solo llamar desde el script administrativo que comprueba las credenciales.
    """
    codigo = generar_codigo()
    hash_codigo = _hasher.hash(normalizar_codigo(codigo))
    # En un rescate local, el admin de MySQL facilita una conexión autorizada.
    # Fuera de ese caso se usa la conexión habitual de la aplicación.
    from contextlib import nullcontext
    gestor = nullcontext(conexion_privilegiada) if conexion_privilegiada is not None else db.connection()
    with gestor as conn:
        cursor = conn.cursor()
        try:
            cursor.execute('''UPDATE recuperaciones_contrasena
                SET usado_en=UTC_TIMESTAMP()
                WHERE usuario_id=%s AND usado_en IS NULL''', (usuario_id,))
            cursor.execute('''INSERT INTO recuperaciones_contrasena
                (usuario_id, codigo_hash, expira_en)
                VALUES (%s, %s, DATE_ADD(UTC_TIMESTAMP(), INTERVAL 30 MINUTE))''',
                (usuario_id, hash_codigo))
            if conexion_privilegiada is None:
                conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    return codigo


def restablecer_con_codigo(usuario: str, codigo: str, nueva_contrasena: str) -> bool:
    """Verifica un código vigente, limita intentos y cambia el hash una sola vez.

    Devuelve False tanto para usuario inexistente como para código inválido.
    El formulario debe usar siempre un mensaje genérico de fallo.
    """
    if not usuario.strip() or not codigo or len(nueva_contrasena) < MIN_CONTRASENA:
        return False
    usuario = usuario.strip()
    if len(usuario) == 5 and usuario.isascii() and usuario.isdigit():
        usuario = 'F-' + usuario
    token = normalizar_codigo(codigo)
    if len(token) != 32 or any(c not in '0123456789abcdef' for c in token):
        return False
    with db.connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''SELECT r.id, r.codigo_hash, r.intentos, u.id AS usuario_id
                FROM recuperaciones_contrasena r
                JOIN usuarios u ON u.id=r.usuario_id
                WHERE u.nombre_usuario=%s AND u.activo=1
                  AND r.usado_en IS NULL AND r.expira_en > UTC_TIMESTAMP()
                  AND r.intentos < %s
                ORDER BY r.id DESC LIMIT 1 FOR UPDATE''',
                (usuario, MAX_INTENTOS))
            fila = cursor.fetchone()
            if not fila:
                return False
            try:
                valido = bool(_hasher.verify(fila['codigo_hash'], token))
            except (exceptions.VerificationError, exceptions.InvalidHashError):
                valido = False
            if not valido:
                cursor.execute('''UPDATE recuperaciones_contrasena
                    SET intentos=intentos+1 WHERE id=%s''', (fila['id'],))
                conn.commit()
                return False
            nuevo_hash = _hasher.hash(nueva_contrasena)
            cursor.execute('UPDATE usuarios SET password_hash=%s WHERE id=%s',
                           (nuevo_hash, fila['usuario_id']))
            cursor.execute('''UPDATE recuperaciones_contrasena
                SET usado_en=UTC_TIMESTAMP() WHERE id=%s''', (fila['id'],))
            # La nueva solicitud queda resuelta al utilizar el código.
            cursor.execute('''UPDATE solicitudes_recuperacion SET estado='COMPLETADA'
                WHERE usuario_id=%s AND estado='APROBADA' ''', (fila['usuario_id'],))
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

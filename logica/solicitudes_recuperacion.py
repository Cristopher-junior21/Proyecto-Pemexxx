"""Solicitudes internas de recuperación: Usuario -> Administrador.

No utiliza correo electrónico. El administrador ve las solicitudes en Usuarios,
autoriza la recuperación y entrega un código temporal por canal confiable.
"""
import re

from database import conexion as db
from logica.recuperacion import registrar_codigo


def _cuenta(valor):
    cuenta = (valor or '').strip()
    if re.fullmatch(r'[0-9]{5}', cuenta):
        return 'F-' + cuenta
    return cuenta


def solicitar(cuenta):
    """Crea una solicitud interna, si hay cuenta activa y no existe una pendiente.

    No revela existencia de usuarios: la pantalla siempre muestra un resultado
    genérico; devuelve True incluso si la cuenta no está registrada.
    """
    cuenta = _cuenta(cuenta)
    if not cuenta or len(cuenta) > 60:
        raise ValueError('Introduce tu ficha o nombre de usuario.')
    with db.connection() as conn:
        cur = conn.cursor(dictionary=True)
        try:
            # Bloquear al usuario mientras se revisa la solicitud evita
            # solicitudes duplicadas por dos clics simultáneos.
            cur.execute('''SELECT id FROM usuarios WHERE nombre_usuario=%s
                           AND activo=1 LIMIT 1 FOR UPDATE''', (cuenta,))
            usuario = cur.fetchone()
            if usuario:
                cur.execute('''SELECT id FROM solicitudes_recuperacion
                               WHERE usuario_id=%s AND estado IN ('PENDIENTE','APROBADA')
                               ORDER BY id DESC LIMIT 1''', (usuario['id'],))
                if cur.fetchone() is None:
                    cur.execute('''INSERT INTO solicitudes_recuperacion(usuario_id,estado)
                                   VALUES (%s,'PENDIENTE')''', (usuario['id'],))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    return True


def listar(admin):
    _asegurar_admin(admin)
    return db.fetchall('''SELECT s.id, s.usuario_id, u.nombre_completo,
                u.nombre_usuario, s.estado, s.solicitado_en, s.atendido_en
            FROM solicitudes_recuperacion s
            JOIN usuarios u ON u.id=s.usuario_id
            ORDER BY FIELD(s.estado,'PENDIENTE','APROBADA','COMPLETADA','RECHAZADA'),
                     s.solicitado_en DESC
            LIMIT 100''')


def _asegurar_admin(admin):
    if not admin or admin.get('rol') != 'ADMIN' or not admin.get('id'):
        raise PermissionError('Solo un administrador puede gestionar recuperaciones.')


def generar_para_solicitud(admin, solicitud_id):
    """Emite código de 30 minutos y marca la solicitud como aprobada.

    El código en claro se devuelve solo a la sesión ADMIN; nunca se almacena.
    """
    _asegurar_admin(admin)
    with db.connection() as conn:
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute('''SELECT s.usuario_id,s.estado,u.activo
                FROM solicitudes_recuperacion s JOIN usuarios u ON u.id=s.usuario_id
                WHERE s.id=%s FOR UPDATE''', (solicitud_id,))
            fila = cur.fetchone()
            if not fila or fila['estado'] not in ('PENDIENTE','APROBADA'):
                raise ValueError('Selecciona una solicitud pendiente o aprobada.')
            if not fila['activo']:
                raise ValueError('La cuenta está desactivada; no puede recuperar su acceso.')
            # registrar_codigo usa la MISMA conexión para no crear un token
            # sin aprobar su solicitud. Esa función realiza commit al finalizar.
            codigo = registrar_codigo(fila['usuario_id'], conexion_privilegiada=conn)
            cur.execute('''UPDATE solicitudes_recuperacion
                           SET estado='APROBADA', atendido_por=%s,
                               atendido_en=NOW() WHERE id=%s''',
                        (admin['id'], solicitud_id))
            conn.commit()
            return codigo
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()


def rechazar(admin, solicitud_id):
    _asegurar_admin(admin)
    with db.connection() as conn:
        cur = conn.cursor()
        try:
            cur.execute('''UPDATE solicitudes_recuperacion
                SET estado='RECHAZADA', atendido_por=%s, atendido_en=NOW()
                WHERE id=%s AND estado='PENDIENTE' ''',
                (admin['id'], solicitud_id))
            if cur.rowcount != 1:
                raise ValueError('Solo es posible rechazar solicitudes pendientes.')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()

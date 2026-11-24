"""Emitir códigos para recuperación local (sin correo electrónico).

Modo normal: un ADMIN autenticado emite el código de cualquier usuario activo.
Modo --rescate-admin: el administrador del SERVIDOR MySQL puede emitir un código
para una cuenta con rol ADMIN que haya perdido su contraseña.

El código solo se muestra una vez en pantalla; no se registra en archivos.
"""
import argparse
from getpass import getpass
import mysql.connector
from database import conexion as db
from logica.autenticacion import autenticar
from logica.recuperacion import registrar_codigo


def verificar_admin_sistema():
    nombre = input('Usuario administrador del sistema: ').strip()
    clave = getpass('Contraseña de administrador: ')
    try:
        persona = autenticar(nombre, clave)
    except mysql.connector.Error as exc:
        raise RuntimeError(f'No se pudo validar el acceso MySQL ({exc.errno}).') from exc
    if not persona or persona.get('rol') != 'ADMIN':
        raise PermissionError('La cuenta no tiene permisos de Administrador.')


def verificar_rescate_mysql():
    """Validación independiente con credenciales privilegiadas de MySQL Server."""
    cfg = db._config()
    cuenta = input('Usuario administrador de MySQL [root]: ').strip() or 'root'
    clave = getpass('Contraseña de ese usuario de MySQL: ')
    cn = None
    try:
        cn = mysql.connector.connect(host=cfg['host'], port=cfg['port'],
                    user=cuenta, password=clave, database=cfg['database'],
                    connection_timeout=6)
        cur = cn.cursor()
        try:
            # Requerimos privilegio de UPDATE sobre los usuarios del sistema.
            cur.execute('SELECT COUNT(*) FROM usuarios')
            cur.fetchone()
            # Un comando preparado que verifica de forma directa el privilegio
            # de UPDATE; no cambia valores ni datos de ningún usuario.
            cur.execute('UPDATE usuarios SET activo=activo WHERE id=0')
            cn.rollback()
        finally:
            cur.close()
        return cn
    except mysql.connector.Error as exc:
        if cn: cn.close()
        raise PermissionError(f'Credenciales de MySQL rechazadas o sin permisos ({exc.errno}).') from exc


def main():
    parser = argparse.ArgumentParser(description='Crear código temporal de recuperación.')
    parser.add_argument('--rescate-admin', action='store_true',
                        help='Emergencia: recuperar un administrador con acceso privilegiado a MySQL.')
    args = parser.parse_args()
    cn_priv = None
    try:
        if args.rescate_admin:
            print('RESCATE LOCAL: requiere credenciales del administrador de MySQL Server.')
            cn_priv = verificar_rescate_mysql()
        else:
            verificar_admin_sistema()
        objetivo = input('Nombre de usuario que necesita recuperación: ').strip()
        consulta = '''SELECT u.id, r.codigo AS rol
            FROM usuarios u LEFT JOIN roles r ON r.id=u.rol_id
            WHERE u.nombre_usuario=%s AND u.activo=1 LIMIT 1'''
        if cn_priv is None:
            filas = db.fetchall(consulta, (objetivo,))
        else:
            cur = cn_priv.cursor(dictionary=True)
            try:
                cur.execute(consulta, (objetivo,))
                filas = cur.fetchall()
            finally:
                cur.close()
        if not filas or (args.rescate_admin and filas[0]['rol'] != 'ADMIN'):
            print('No se puede emitir un código para esa cuenta.')
            return 1
        if input('¿Emitir un nuevo código temporal? [SI/no]: ').strip().upper() != 'SI':
            print('Operación cancelada.')
            return 1
        codigo = registrar_codigo(filas[0]['id'], conexion_privilegiada=cn_priv)
        print('\nCÓDIGO DE UN SOLO USO (30 MINUTOS):\n' + codigo)
        print('Entrégalo por un canal privado al usuario. No lo compartas en GitHub.')
        return 0
    except (PermissionError, RuntimeError, mysql.connector.Error) as exc:
        print('Error:', exc)
        return 1
    finally:
        if cn_priv is not None:
            cn_priv.close()


if __name__ == '__main__':
    raise SystemExit(main())

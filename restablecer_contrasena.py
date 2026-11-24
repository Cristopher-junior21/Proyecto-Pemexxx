r"""Restablece la contraseña de una cuenta existente del Sistema Cangrejera.

Ejecutar desde la raíz del repositorio con el entorno virtual configurado:
    .\.venv\Scripts\python.exe restablecer_contrasena.py

Requiere acceso local autorizado a la base de datos MySQL mediante .env.
No crea usuarios, no modifica roles y no imprime ni almacena contraseñas en claro.
"""
from getpass import getpass
from argon2 import PasswordHasher
from database import conexion as db


def main():
    print("=== Restablecer contraseña de Cangrejera ===")
    print("La contraseña anterior no puede recuperarse; se reemplazará su hash.")
    usuario = input("Nombre de usuario existente (ej. Admin): ").strip()
    if not usuario:
        print("No se indicó un usuario. Sin cambios.")
        return
    try:
        filas = db.fetchall(
            "SELECT id, nombre_usuario, activo FROM usuarios WHERE nombre_usuario = %s LIMIT 1",
            (usuario,),
        )
    except Exception as exc:
        print(f"No se pudo consultar MySQL: {type(exc).__name__}. Revisa tu archivo .env.")
        return
    if not filas:
        print("No se encontró esa cuenta. Sin cambios.")
        return
    if not filas[0]["activo"]:
        print("Esa cuenta está desactivada. Contacta al administrador. Sin cambios.")
        return
    print(f"Cuenta encontrada: {filas[0]['nombre_usuario']}")
    nueva = getpass("Nueva contraseña (mínimo 12 caracteres): ")
    confirma = getpass("Repite la nueva contraseña: ")
    if len(nueva) < 12:
        print("La contraseña debe tener al menos 12 caracteres. Sin cambios.")
        return
    if nueva != confirma:
        print("Las contraseñas no coinciden. Sin cambios.")
        return
    ok = input("¿Confirmar el cambio de contraseña? Escribe SI: ").strip().upper()
    if ok != "SI":
        print("Operación cancelada. Sin cambios.")
        return
    try:
        modificadas = db.execute(
            "UPDATE usuarios SET password_hash = %s WHERE id = %s AND activo = 1",
            (PasswordHasher().hash(nueva), filas[0]["id"]),
        )
    except Exception as exc:
        print(f"No se pudo actualizar la cuenta: {type(exc).__name__}.")
        return
    print("Contraseña actualizada. Ya puedes entrar en la aplicación." if modificadas == 1
          else "No se modificó ninguna cuenta. Revisa su estado.")


if __name__ == "__main__":
    main()

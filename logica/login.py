"""Inicio de sesión con recuperación segura después del primer intento fallido."""
from pathlib import Path
import mysql.connector
from PySide6.QtCore import QFile, QSize
from PySide6.QtUiTools import QUiLoader
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog, QLineEdit, QPushButton, QToolButton, QLabel, QMessageBox
)

from logica.autenticacion import autenticar
from logica.identidad_visual import aplicar_marca
from logica.recuperacion_dialogo import DialogoRecuperacion

ROOT = Path(__file__).resolve().parent.parent


class DialogoLogin:
    def __init__(self):
        archivo = QFile(str(ROOT / 'ui' / 'login.ui'))
        if not archivo.open(QFile.ReadOnly):
            raise FileNotFoundError('No se encontró ui/login.ui')
        try:
            self.dialogo = QUiLoader().load(archivo)
        finally:
            archivo.close()
        if not isinstance(self.dialogo, QDialog):
            raise RuntimeError('login.ui debe ser una ventana QDialog')
        self.dialogo.setStyleSheet((ROOT / 'ui' / 'login.qss').read_text(encoding='utf-8'))
        aplicar_marca(self.dialogo, 'login')

        self.usuario = None
        self._nombre = self.dialogo.findChild(QLineEdit, 'txtUsuario')
        self._clave = self.dialogo.findChild(QLineEdit, 'txtContrasena')
        self._error = self.dialogo.findChild(QLabel, 'lblError')
        self._recuperar = self.dialogo.findChild(QPushButton, 'btnRecuperar')
        self._ver = self.dialogo.findChild(QToolButton, 'btnMostrarClave')
        self._nombre.setPlaceholderText('Ficha de 5 dígitos o usuario existente')
        self._clave.setEchoMode(QLineEdit.Password)
        self._ver.setText('')
        self._ver.setIconSize(QSize(22, 22))
        self._actualizar_icono_clave(False)
        self._error.hide()
        self._recuperar.hide()  # Aparece tras el primer fallo de autenticación.
        self.dialogo.findChild(QPushButton, 'btnEntrar').clicked.connect(self.iniciar_sesion)
        self._ver.clicked.connect(self.mostrar_contrasena)
        self._recuperar.clicked.connect(self.recuperar_contrasena)
        self._nombre.returnPressed.connect(self._clave.setFocus)
        self._clave.returnPressed.connect(self.iniciar_sesion)
        self._nombre.setFocus()

    def _actualizar_icono_clave(self, visible):
        ruta = ROOT / 'assets' / ('eye-off.svg' if visible else 'eye.svg')
        self._ver.setIcon(QIcon(str(ruta)))
        self._ver.setToolTip('Ocultar contraseña' if visible else 'Mostrar contraseña')
        self._ver.setAccessibleName('Ocultar contraseña' if visible else 'Mostrar contraseña')

    def mostrar_contrasena(self):
        visible = self._clave.echoMode() == QLineEdit.Password
        self._clave.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)
        self._actualizar_icono_clave(visible)

    def iniciar_sesion(self):
        nombre = self._nombre.text().strip()
        clave = self._clave.text()
        if not nombre or not clave:
            self._error.setText('Escribe usuario y contraseña para continuar.')
            self._error.show()
            return
        try:
            persona = autenticar(nombre, clave)
        except mysql.connector.Error as exc:
            self._error.setText(f'No se pudo consultar MySQL (código {exc.errno}).')
            self._error.show()
            self._clave.clear()
            return
        if persona is None:
            self._clave.clear()
            self._clave.setFocus()
            self._error.setText('Usuario o contraseña incorrectos, o cuenta desactivada.')
            self._error.show()
            # Solo revela la opción. No abre ninguna ventana por sí misma.
            self._recuperar.show()
            return
        self._error.hide()
        self.usuario = persona
        self.dialogo.accept()

    def recuperar_contrasena(self):
        cuenta = self._nombre.text().strip()
        if len(cuenta) == 5 and cuenta.isascii() and cuenta.isdigit():
            cuenta = 'F-' + cuenta
        ventana = DialogoRecuperacion(cuenta)
        if ventana.ejecutar():
            self._nombre.setText(ventana.nombre.text().strip())
            self._clave.clear()
            self._error.hide()
            self._recuperar.hide()
            self._clave.setFocus()

    def ejecutar(self):
        return self.dialogo.exec() == QDialog.Accepted

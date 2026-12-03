"""Diálogo Qt Designer para restablecer acceso con un código temporal."""
from pathlib import Path
import mysql.connector
from PySide6.QtCore import QFile
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QDialog, QLineEdit, QPushButton, QLabel, QMessageBox
from logica.recuperacion import restablecer_con_codigo, MIN_CONTRASENA
from logica.solicitudes_recuperacion import solicitar
from logica.identidad_visual import aplicar_marca

ROOT = Path(__file__).resolve().parent.parent


class DialogoRecuperacion:
    def __init__(self, nombre_usuario=''):
        archivo = QFile(str(ROOT / 'ui' / 'recuperar_contrasena.ui'))
        if not archivo.open(QFile.ReadOnly):
            raise FileNotFoundError('Falta ui/recuperar_contrasena.ui')
        try:
            self.dialogo = QUiLoader().load(archivo)
        finally:
            archivo.close()
        if not isinstance(self.dialogo, QDialog):
            raise RuntimeError('recuperar_contrasena.ui debe ser QDialog')
        self.dialogo.setStyleSheet((ROOT / 'ui' / 'login.qss').read_text(encoding='utf-8'))
        aplicar_marca(self.dialogo, 'recuperacion')
        self.nombre = self._linea('txtRecuperacionUsuario')
        self.codigo = self._linea('txtCodigo')
        self.nueva = self._linea('txtNuevaClave')
        self.confirmacion = self._linea('txtConfirmarClave')
        self.nueva.setEchoMode(QLineEdit.Password)
        self.confirmacion.setEchoMode(QLineEdit.Password)
        self.aviso = self.dialogo.findChild(QLabel, 'lblEstadoRecuperacion')
        self.nombre.setText(nombre_usuario)
        self.nombre.setPlaceholderText('Ficha de 5 dígitos o nombre de usuario')
        self.dialogo.findChild(QLabel, 'lblInstrucciones').setText(
            'Primero solicita el código al administrador. Revisa con él tu solicitud. '
            'Cuando recibas el código, introduce una nueva contraseña (mínimo 12 caracteres).')
        solicitar_boton = QPushButton('Solicitar código al administrador', self.dialogo)
        solicitar_boton.setObjectName('btnSolicitarRecuperacion')
        solicitar_boton.setMinimumHeight(42)
        solicitar_boton.setStyleSheet("""QPushButton {
            background-color: #DCECE2; color: #0E4A45;
            border: 1px solid #91BCA3; border-radius: 8px;
            font-family: Rockwell; font-weight: bold;
        } QPushButton:hover { background-color: #C8E4D3; }""")
        layout = self.dialogo.layout()
        layout.insertWidget(layout.indexOf(self.nombre) + 1, solicitar_boton)
        solicitar_boton.clicked.connect(self.solicitar_codigo)
        self._btn_solicitar = solicitar_boton
        self.dialogo.findChild(QPushButton, 'btnRestablecer').clicked.connect(self.restablecer)
        self.dialogo.findChild(QPushButton, 'btnCancelar').clicked.connect(self.dialogo.reject)
        self.dialogo.findChild(QPushButton, 'btnRestablecer').setDefault(True)

    def _linea(self, nombre):
        control = self.dialogo.findChild(QLineEdit, nombre)
        if control is None:
            raise RuntimeError(f'Falta {nombre} en recuperar_contrasena.ui')
        return control

    def solicitar_codigo(self):
        self.aviso.clear()
        cuenta = self.nombre.text().strip()
        if not cuenta:
            self.aviso.setText('Introduce tu ficha o usuario para enviar la solicitud.')
            return
        try:
            solicitar(cuenta)
        except mysql.connector.Error as exc:
            self.aviso.setText(
                'No fue posible registrar la solicitud. Verifica que se haya preparado '
                f'la base de datos (MySQL {exc.errno}).')
            return
        except ValueError as exc:
            self.aviso.setText(str(exc))
            return
        self.aviso.setText(
            'Solicitud enviada. Si tu cuenta está activa, aparecerá en '
            'Usuarios → Solicitudes de recuperación. Consulta con el administrador '
            'para recibir tu código temporal.')

    def restablecer(self):
        self.aviso.clear()
        nombre = self.nombre.text().strip()
        codigo = self.codigo.text().strip()
        nueva = self.nueva.text()
        confirmacion = self.confirmacion.text()
        if not all((nombre, codigo, nueva, confirmacion)):
            self.aviso.setText('Completa todos los campos.')
            return
        if len(nueva) < MIN_CONTRASENA:
            self.aviso.setText(f'La contraseña debe tener al menos {MIN_CONTRASENA} caracteres.')
            return
        if nueva != confirmacion:
            self.aviso.setText('Las contraseñas no coinciden.')
            return
        try:
            resultado = restablecer_con_codigo(nombre, codigo, nueva)
        except mysql.connector.Error as exc:
            # No incluir credenciales ni información de servidor en el error.
            self.aviso.setText(f'No fue posible contactar a la base de datos (código {exc.errno}).')
            return
        if not resultado:
            self.aviso.setText('Código inválido, vencido o agotado. Solicita uno nuevo al administrador.')
            self.codigo.clear()
            self.codigo.setFocus()
            return
        self.nueva.clear()
        self.confirmacion.clear()
        QMessageBox.information(self.dialogo, 'Contraseña actualizada',
                                'Puedes iniciar sesión con tu nueva contraseña.')
        self.dialogo.accept()

    def ejecutar(self):
        return self.dialogo.exec() == QDialog.Accepted

"""Bandeja interna de recuperaciones dentro de Usuarios (solo ADMIN)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QAbstractItemView,
    QLineEdit, QMessageBox, QApplication,
)

from logica.solicitudes_recuperacion import listar, generar_para_solicitud, rechazar
from database import conexion as db


class BandejaRecuperacion(QDialog):
    def __init__(self, sistema):
        super().__init__(sistema.ui)
        if sistema.usuario.get('rol') != 'ADMIN':
            raise PermissionError('Solo el administrador puede atender solicitudes.')
        self.sistema = sistema
        self.setWindowTitle('Solicitudes de cambio de contraseña')
        self.setMinimumSize(770, 420)
        self.setFont(sistema.ui.font())
        caja = QVBoxLayout(self)
        titulo = QLabel('SOLICITUDES DE RECUPERACIÓN')
        titulo.setStyleSheet('font-family: Rockwell; font-weight: bold; font-size: 17px; color: #0E4A45;')
        caja.addWidget(titulo)
        ayuda = QLabel('Selecciona una solicitud pendiente. El código se mostrará solo a esta sesión administrativa y caducará en 30 minutos. Entrégalo al titular por un medio seguro.')
        ayuda.setWordWrap(True)
        caja.addWidget(ayuda)
        self.tabla = QTableWidget(0, 5)
        self.tabla.setHorizontalHeaderLabels(['N.º', 'Nombre', 'Ficha / Usuario', 'Fecha', 'Estado'])
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.verticalHeader().hide()
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.setColumnWidth(0, 55)
        self.tabla.setColumnWidth(1, 220)
        self.tabla.setColumnWidth(2, 140)
        self.tabla.setColumnWidth(3, 135)
        caja.addWidget(self.tabla, 1)
        pie = QHBoxLayout()
        self.btn_codigo = QPushButton('Generar código')
        self.btn_rechazar = QPushButton('Rechazar solicitud')
        self.btn_actualizar = QPushButton('Actualizar solicitudes')
        self.btn_cerrar = QPushButton('Cerrar')
        for boton in (self.btn_codigo, self.btn_rechazar, self.btn_actualizar, self.btn_cerrar):
            boton.setMinimumHeight(39)
            pie.addWidget(boton)
        caja.addLayout(pie)
        self.btn_codigo.clicked.connect(self.generar)
        self.btn_rechazar.clicked.connect(self.rechazar)
        self.btn_actualizar.clicked.connect(self.recargar)
        self.btn_cerrar.clicked.connect(self.accept)
        self.recargar()

    def _seleccion(self):
        fila = self.tabla.currentRow()
        if fila < 0:
            raise ValueError('Selecciona una solicitud en la tabla.')
        celda = self.tabla.item(fila, 0)
        if celda is None:
            raise ValueError('Selecciona una solicitud válida.')
        return int(celda.text())

    def recargar(self):
        try:
            rows = listar(self.sistema.usuario)
        except Exception as exc:
            QMessageBox.warning(self, 'No se pudo consultar',
                'No fue posible abrir las solicitudes. Revisa que se haya ejecutado la preparación de MySQL.\n'
                f'Detalle: {exc}')
            return
        self.tabla.setRowCount(len(rows))
        for fila, r in enumerate(rows):
            fecha = r['solicitado_en']
            valores = (r['id'], r['nombre_completo'], r['nombre_usuario'],
                       fecha.strftime('%d/%m/%Y %H:%M') if hasattr(fecha, 'strftime') else fecha,
                       r['estado'])
            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor or ''))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.tabla.setItem(fila, col, item)

    def generar(self):
        try:
            solicitud_id = self._seleccion()
            if QMessageBox.question(
                self, 'Verificar identidad',
                '¿Verificaste que esta solicitud pertenece realmente a la persona que pidió recuperar su cuenta? '
                'No entregues códigos a terceros.',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            ) != QMessageBox.Yes:
                return
            codigo = generar_para_solicitud(self.sistema.usuario, solicitud_id)
        except Exception as exc:
            QMessageBox.warning(self, 'No se pudo generar el código', str(exc))
            return
        self.recargar()
        ventana = QDialog(self)
        ventana.setWindowTitle('Código temporal para el trabajador')
        ventana.setMinimumWidth(550)
        ventana.setStyleSheet(self.styleSheet())
        layout = QVBoxLayout(ventana)
        mensaje = QLabel('Código válido durante 30 minutos y de un solo uso.\n'
                         'Comunícalo de manera privada al trabajador correspondiente.')
        mensaje.setWordWrap(True)
        layout.addWidget(mensaje)
        campo = QLineEdit(codigo, ventana)
        campo.setReadOnly(True)
        campo.setEchoMode(QLineEdit.Normal)
        campo.setMinimumHeight(43)
        layout.addWidget(campo)
        barra = QHBoxLayout()
        copiar = QPushButton('Copiar código')
        cerrar = QPushButton('Cerrar')
        barra.addWidget(copiar)
        barra.addWidget(cerrar)
        layout.addLayout(barra)
        copiar.clicked.connect(lambda: QApplication.clipboard().setText(codigo))
        cerrar.clicked.connect(ventana.accept)
        ventana.exec()
        actualizar_aviso_solicitudes(self.sistema)

    def rechazar(self):
        try:
            solicitud_id = self._seleccion()
            respuesta = QMessageBox.question(self, 'Confirmar rechazo',
                '¿Deseas rechazar esta solicitud?', QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No)
            if respuesta != QMessageBox.Yes:
                return
            rechazar(self.sistema.usuario, solicitud_id)
        except Exception as exc:
            QMessageBox.warning(self, 'No fue posible rechazar', str(exc))
            return
        self.recargar()


def instalar_bandeja_en_usuarios(sistema):
    """Agrega un acceso discreto a Usuarios sin tocar el .ui del usuario."""
    if sistema.usuario.get('rol') != 'ADMIN':
        return
    layout = sistema.ui.findChild(QVBoxLayout, 'layoutUsuarios')
    if layout is None:
        raise RuntimeError('No se encontró layoutUsuarios en ui/main.ui')
    boton = QPushButton('Solicitudes de recuperación')
    boton.setObjectName('btnSolicitudesRecuperacion')
    boton.setMinimumHeight(42)
    boton.setMaximumWidth(280)
    boton.setStyleSheet('''QPushButton {
        background-color: #E4F0E9; border: 1px solid #9ABBAC;
        border-radius: 8px; color: #0E4A45; padding: 8px 16px;
        font-family: Rockwell; font-weight: bold;
    } QPushButton:hover { background-color: #CEE3D7; }''')
    layout.insertWidget(0, boton, 0, Qt.AlignRight)
    def abrir():
        BandejaRecuperacion(sistema).exec()
        actualizar_aviso_solicitudes(sistema)
    boton.clicked.connect(lambda checked=False: abrir())
    sistema._boton_solicitudes_recuperacion = boton
    actualizar_aviso_solicitudes(sistema)


def actualizar_aviso_solicitudes(sistema):
    if sistema.usuario.get('rol') != 'ADMIN':
        return
    boton = getattr(sistema, '_boton_solicitudes_recuperacion', None)
    if boton is None:
        return
    try:
        rows = db.fetchall("SELECT COUNT(*) AS total FROM solicitudes_recuperacion WHERE estado='PENDIENTE'")
        cantidad = int(rows[0]['total']) if rows else 0
    except Exception:
        # La aplicación todavía puede iniciar antes de ejecutar la migración.
        boton.setText('Solicitudes de recuperación (configurar BD)')
        return
    boton.setText(f'Solicitudes de recuperación ({cantidad} pendientes)')

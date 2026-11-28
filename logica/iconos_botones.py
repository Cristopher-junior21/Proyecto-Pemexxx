"""Iconos selectivos: solo barra lateral y programacion de Eventos.

Mantiene las confirmaciones en espanol sin modificar el .ui ni la logica.
"""
from pathlib import Path

from PySide6.QtCore import QObject, QEvent, QTimer, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

ICONOS = Path(__file__).resolve().parent.parent / 'assets' / 'iconos_acciones'

# SOLO menu lateral y programacion de Eventos.
# Las tarjetas grandes de Eventos ya tienen sus ilustraciones dentro de main.ui
# y no deben alterarse desde este archivo.
ICONOS_PERMITIDOS = {
    'btnNavInicio', 'btnNavTrabajadores', 'btnNavCursos',
    'btnNavInscripciones', 'btnNavCedulas', 'btnNavReportes',
    'btnNavUsuarios', 'btnNavImportarExcel',
    # Programacion, consulta y gestion de eventos: conservan sus iconos.
    'btnVolverInicioListadoEventos', 'btnCrearEventoDesdeListado',
    'btnEditarEventoListado', 'btnCursoCancelar',
    'btnVolverInicioFormularioEventos', 'btnEventoAnterior',
    'btnEventoSiguiente', 'btnCursoGuardar', 'btnCursoNuevo',
    'btnBuscarIdEvento', 'btnLimpiarIdEvento',
}

ACCIONES = {
    'btnNavInicio': ('home', 'blanco'),
    'btnNavTrabajadores': ('users', 'blanco'),
    'btnNavCursos': ('calendar', 'blanco'),
    'btnNavInscripciones': ('clipboard', 'blanco'),
    'btnNavCedulas': ('file', 'blanco'),
    'btnNavReportes': ('chart', 'blanco'),
    'btnNavUsuarios': ('shield', 'blanco'),
    'btnNavImportarExcel': ('file', 'blanco'),
    'btnVolverInicioListadoEventos': ('arrow-left', 'blanco'),
    'btnCrearEventoDesdeListado': ('plus', 'blanco'),
    'btnEditarEventoListado': ('edit', 'oscuro'),
    'btnCursoCancelar': ('cancel', 'rojo'),
    'btnVolverInicioFormularioEventos': ('arrow-left', 'blanco'),
    'btnEventoAnterior': ('arrow-left', 'oscuro'),
    'btnEventoSiguiente': ('arrow-right', 'blanco'),
    'btnCursoGuardar': ('save', 'blanco'),
    'btnCursoNuevo': ('clear', 'oscuro'),
    'btnBuscarIdEvento': ('search', 'oscuro'),
    'btnLimpiarIdEvento': ('list', 'oscuro'),
}


def _icono(tipo, variante):
    ruta = ICONOS / f'{tipo}_{variante}.png'
    return QIcon(str(ruta)) if ruta.is_file() else QIcon()


class _IconosAplicacion(QObject):
    def eventFilter(self, objeto, evento):
        if evento.type() == QEvent.Type.Show:
            if isinstance(objeto, QMessageBox):
                # En el dialogo modal Qt crea los botones estandar al mostrarse.
                QTimer.singleShot(0, lambda caja=objeto: self._corregir_dialogo(caja))
            elif isinstance(objeto, QPushButton):
                self._aplicar_icono_boton(objeto)
        return False

    def _aplicar_icono_boton(self, boton):
        nombre = boton.objectName()
        # No decorar los botones normales (Trabajadores, Inscripciones,
        # Cedulas, Reportes, Usuarios, etc.). Solamente permitir los del
        # menu lateral y los de programacion de Eventos.
        if nombre not in ICONOS_PERMITIDOS:
            return
        # Las cuatro tarjetas de Eventos tienen imagenes independientes
        # en main.ui: nunca se intervienen aqui.
        if not boton.icon().isNull():
            return  # Respeta iconos de Qt Designer.
        accion = ACCIONES.get(nombre)
        if accion is None:
            return
        icono = _icono(*accion)
        if nombre.startswith('btnNav'):
            # Al seleccionar una opcion, Qt invierte el color de su icono.
            icono = QIcon()
            icono.addFile(str(ICONOS / f'{accion[0]}_blanco.png'),
                          QSize(48, 48), QIcon.Mode.Normal, QIcon.State.Off)
            icono.addFile(str(ICONOS / f'{accion[0]}_oscuro.png'),
                          QSize(48, 48), QIcon.Mode.Normal, QIcon.State.On)
        if not icono.isNull():
            boton.setIcon(icono)
            boton.setIconSize(QSize(19, 19))

    def _corregir_dialogo(self, caja):
        if not caja.isVisible():
            return
        textos = {
            QMessageBox.StandardButton.Yes: ('Sí', 'check', 'verde'),
            QMessageBox.StandardButton.No: ('No', 'close', 'rojo'),
            QMessageBox.StandardButton.Ok: ('Aceptar', 'check', 'verde'),
            QMessageBox.StandardButton.Cancel: ('Cancelar', 'close', 'rojo'),
            QMessageBox.StandardButton.Close: ('Cerrar', 'close', 'rojo'),
            QMessageBox.StandardButton.Retry: ('Reintentar', 'refresh', 'oscuro'),
            QMessageBox.StandardButton.Save: ('Guardar', 'save', 'oscuro'),
            QMessageBox.StandardButton.Discard: ('Descartar', 'clear', 'rojo'),
            QMessageBox.StandardButton.Apply: ('Aplicar', 'check', 'verde'),
            QMessageBox.StandardButton.Reset: ('Restablecer', 'refresh', 'oscuro'),
            QMessageBox.StandardButton.Help: ('Ayuda', 'clipboard', 'oscuro'),
        }
        for tipo, (etiqueta, icono, variante) in textos.items():
            boton = caja.button(tipo)
            if boton is not None:
                boton.setText(etiqueta)
                imagen = _icono(icono, variante)
                if not imagen.isNull():
                    boton.setIcon(imagen)
                    boton.setIconSize(QSize(19, 19))


def instalar_iconos_botones(app: QApplication):
    """Llamar una vez despues de crear QApplication, antes de abrir login."""
    if getattr(app, '_cangrejera_iconos_instalados', None) is not None:
        return
    filtro = _IconosAplicacion(app)
    app.installEventFilter(filtro)
    app._cangrejera_iconos_instalados = filtro


def aplicar_iconos_a_ventana(ventana):
    """Iconos solo en el menu lateral y programacion de Eventos.

    No interviene en las ilustraciones propias de las cuatro tarjetas.
    """
    filtro = _IconosAplicacion(ventana)
    for boton in ventana.findChildren(QPushButton):
        filtro._aplicar_icono_boton(boton)

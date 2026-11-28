"""Inicio del sistema y retorno seguro al login al cerrar sesión.

La ventana principal no administra contraseñas ni modifica datos de otros módulos.
"""
import sys

from PySide6.QtCore import QObject, QEvent, QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from logica.login import DialogoLogin
from logica.sistema import SistemaCapacitacion
from logica.identidad_visual import icono_aplicacion
from logica.iconos_botones import instalar_iconos_botones


class ObservadorDeCierre(QObject):
    """Detecta cuándo se ha cerrado efectivamente la ventana principal.

    Si existen cambios sin guardar, su otro filtro de cierre puede rechazar el
    evento; en ese caso no se emite Hide y seguimos en la sesión actual.
    """

    def __init__(self, ventana, ciclo):
        super().__init__(ventana)
        self._ventana = ventana
        self._ciclo = ciclo

    def eventFilter(self, objeto, evento):
        if objeto is self._ventana and evento.type() == QEvent.Hide:
            # Minimizar no equivale a cerrar: no terminar el bucle al minimizar.
            QTimer.singleShot(0, self._cerrado_realmente)
        return False

    def _cerrado_realmente(self):
        if not self._ventana.isVisible() and not (self._ventana.windowState() & Qt.WindowMinimized):
            self._ciclo.quit()


def main():
    app = QApplication(sys.argv)
    instalar_iconos_botones(app)
    # Tipografía general de widgets y diálogos creados dinámicamente.
    app.setFont(QFont("Rockwell", 10))
    app.setApplicationName('Sistema de Capacitación Cangrejera')
    app.setWindowIcon(icono_aplicacion())
    # Volver al login no debe cerrar QApplication al ocultar la ventana.
    app.setQuitOnLastWindowClosed(False)

    while True:
        acceso = DialogoLogin()
        if not acceso.ejecutar():
            break

        sistema = SistemaCapacitacion(acceso.usuario)
        ciclo = QEventLoop()
        observador = ObservadorDeCierre(sistema.ui, ciclo)
        sistema.ui.installEventFilter(observador)
        sistema.show()
        ciclo.exec()

        # Si se cerró mediante la X, termina el programa. Si pulsó el botón
        # Cerrar sesión, muestra nuevamente la pantalla de autenticación.
        if not sistema._salir_para_login:
            break
        sistema.ui.deleteLater()
        del sistema

    return 0


if __name__ == '__main__':
    sys.exit(main())

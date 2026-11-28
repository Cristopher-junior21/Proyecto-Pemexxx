"""Comportamiento visual de Eventos. No modifica las consultas ni otras pantallas."""
from pathlib import Path

from PySide6.QtCore import QObject, QEvent, QTimer, QPoint, Qt, QPropertyAnimation, QAbstractAnimation
from PySide6.QtWidgets import QLabel, QGraphicsDropShadowEffect, QVBoxLayout
from PySide6.QtGui import QPixmap, QColor

RUTA = Path(__file__).resolve().parent.parent


class _TarjetaConSalto(QObject):
    """Rebote corto con retorno exacto; no toca el layout ni las señales."""
    def __init__(self, boton):
        super().__init__(boton)
        self.boton = boton
        self.animacion = None
        self.sombra = QGraphicsDropShadowEffect(boton)
        self.sombra.setBlurRadius(20)
        self.sombra.setColor(QColor(0, 34, 31, 75))
        self.sombra.setOffset(0, 6)
        boton.setGraphicsEffect(self.sombra)
        boton.installEventFilter(self)
        for etiqueta in boton.findChildren(QLabel):
            etiqueta.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def eventFilter(self, objeto, evento):
        if evento.type() == QEvent.Enter and self.boton.isEnabled():
            if self.animacion and self.animacion.state() == QAbstractAnimation.Running:
                return False
            self.sombra.setBlurRadius(27)
            self.sombra.setOffset(0, 11)
            base = self.boton.pos()
            anim = QPropertyAnimation(self.boton, b'pos', self.boton)
            anim.setDuration(460)
            anim.setStartValue(base)
            anim.setKeyValueAt(.23, base + QPoint(0, -11))
            anim.setKeyValueAt(.52, base + QPoint(0, 4))
            anim.setKeyValueAt(.78, base + QPoint(0, -3))
            anim.setEndValue(base)
            self.animacion = anim
            anim.start()
        elif evento.type() == QEvent.Leave:
            self.sombra.setBlurRadius(20)
            self.sombra.setOffset(0, 6)
        return False


class _PizarronSuperpuesto(QObject):
    """Ancla el recurso ya aprobado al costado derecho del banner de Eventos."""
    def __init__(self, pagina, banner, etiqueta):
        super().__init__(pagina)
        self.pagina, self.banner, self.etiqueta = pagina, banner, etiqueta
        pixmap = QPixmap(str(RUTA / 'assets' / 'pizarron_eventos.png'))
        etiqueta.setStyleSheet('background: transparent; border: 0px;')
        etiqueta.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        etiqueta.setAlignment(Qt.AlignCenter)
        etiqueta.setFixedSize(180, 158)
        if not pixmap.isNull():
            etiqueta.setPixmap(pixmap.scaled(174, 158, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        pagina.installEventFilter(self)
        banner.installEventFilter(self)
        QTimer.singleShot(0, self.posicionar)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            QTimer.singleShot(0, self.posicionar)
        return False

    def posicionar(self):
        if not self.pagina.isVisible():
            return
        # Una zona libre a la derecha del texto. El pizarrón queda centrado
        # visualmente sobre el banner, con su base ligeramente sobresaliente.
        pos = self.banner.mapTo(self.pagina, QPoint(0, 0))
        x = max(pos.x()+20, pos.x() + self.banner.width() - 288)
        y = max(0, pos.y() - 43)
        self.etiqueta.move(x, y)
        self.etiqueta.raise_()
        self.etiqueta.show()


def configurar_presentacion_eventos(controlador):
    """Aplica solo imagen y rebote al menú Eventos sin modificar lógica de captura."""
    ui = controlador.ui
    controlador._animaciones_menu_eventos = []
    for nombre in ('btnAbrirRegistroEventos','btnEventosCumplidos',
                   'btnAbrirListadoEventos','btnEventosCancelados'):
        boton = ui.findChild(QObject, nombre)
        if boton is not None:
            controlador._animaciones_menu_eventos.append(_TarjetaConSalto(boton))
    for nombre, archivo in (('lblCardCrearIcono','icono_crear_evento.png'),
                            ('lblCardConsultarIcono','icono_consultar_evento.png')):
        etiqueta = ui.findChild(QLabel, nombre)
        if etiqueta is not None:
            pixmap = QPixmap(str(RUTA / 'assets' / archivo))
            if not pixmap.isNull():
                etiqueta.setPixmap(pixmap.scaled(88, 88, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    pagina = ui.findChild(QObject, 'paginaSeleccionEventos')
    banner = ui.findChild(QObject, 'bannerSelectorEventos')
    imagen = ui.findChild(QObject, 'lblPizarronEventos')
    if pagina is not None and banner is not None and imagen is not None:
        controlador._pizarron_eventos = _PizarronSuperpuesto(pagina, banner, imagen)

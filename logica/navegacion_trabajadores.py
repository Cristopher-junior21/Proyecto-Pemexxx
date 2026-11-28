"""Navegación visual de Trabajadores v2.7.

Reutiliza los controles originales del main.ui (no duplica registros ni cambia
esquema de MySQL). Mantiene las restricciones ADMIN/CAPTURA/CONSULTA.
"""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QMessageBox

from logica.estilo_eventos import _TarjetaConSalto
from logica.reglas import tiene_permiso

ROOT = Path(__file__).resolve().parent.parent

CARDAS = {
    'registrar': 'btnTrabRegistrarMenu',
    'consultar': 'btnTrabConsultarMenu',
    'modificar': 'btnTrabModificarMenu',
    'bajas': 'btnTrabBajasMenu',
}
ICONOS = {
    'lblCardTrabRegistrar': 'icono_trab_registrar.png',
    'lblCardTrabConsultar': 'icono_trab_consultar.png',
    'lblCardTrabModificar': 'icono_trab_modificar.png',
    'lblCardTrabBajas': 'icono_trab_bajas.png',
    'lblIconoBannerTrabajadores': 'icono_trab_banner.png',
}
TITULOS = {
    'registrar': 'Registrar trabajador',
    'consultar': 'Consultar trabajadores',
    'modificar': 'Modificar trabajadores',
    'bajas': 'Bajas y reactivaciones',
}
AYUDAS = {
    'registrar': 'Introduce los datos del trabajador. La ficha debe ser única, incluso si otra persona está inactiva.',
    'consultar': 'Busca por número de ficha, nombre, puesto o departamento. Esta pantalla no modifica registros.',
    'modificar': 'Busca y selecciona un trabajador en la tabla; sus datos aparecerán debajo para editarlos.',
    'bajas': 'Selecciona un trabajador de la tabla y elige Desactivar o Reactivar. No se eliminan registros.',
}


def configurar_vistas_trabajadores(sistema):
    """Prepara las cuatro opciones de Trabajadores sin tocar los otros módulos."""
    sistema._modo_vista_trabajador = 'menu'
    sistema._animaciones_trabajadores = []
    editable = tiene_permiso(sistema.usuario['rol'], 'captura')

    for modo, nombre in CARDAS.items():
        boton = sistema._w(nombre)
        if modo != 'consultar':
            boton.setVisible(editable)
            boton.setEnabled(editable)
        boton.clicked.connect(lambda checked=False, m=modo:
                             sistema._safe(lambda: mostrar_vista_trabajadores(sistema, m)))
        sistema._animaciones_trabajadores.append(_TarjetaConSalto(boton))

    sistema._w('btnVolverMenuTrabajadores').clicked.connect(
        lambda checked=False: sistema._safe(
            lambda: mostrar_vista_trabajadores(sistema, 'menu')))

    for nombre, archivo in ICONOS.items():
        etiqueta = sistema._w(nombre)
        if not isinstance(etiqueta, QLabel):
            continue
        pix = QPixmap(str(ROOT / 'assets' / archivo))
        if not pix.isNull():
            tam = (100, 100) if nombre != 'lblIconoBannerTrabajadores' else (105, 85)
            etiqueta.setPixmap(pix.scaled(*tam, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            etiqueta.setAlignment(Qt.AlignCenter)
        etiqueta.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    mostrar_vista_trabajadores(sistema, 'menu', confirmar=False)


def mostrar_vista_trabajadores(sistema, modo, confirmar=True):
    """Un solo formulario y una sola tabla con vistas independientes."""
    if modo not in (*CARDAS, 'menu'):
        raise ValueError(f'Vista de trabajadores desconocida: {modo}')

    editable = tiene_permiso(sistema.usuario['rol'], 'captura')
    if modo in ('registrar', 'modificar', 'bajas') and not editable:
        QMessageBox.warning(sistema.ui, 'Acceso restringido',
                            'Tu perfil solo puede consultar trabajadores.')
        return False

    anterior = getattr(sistema, '_modo_vista_trabajador', 'menu')
    # Al cambiar de apartado, no perder datos editados sin avisar.
    if confirmar and anterior != modo and anterior in ('registrar', 'modificar'):
        if not sistema._confirmar_descartar('trabajador'):
            return False
        # Confirmado el descarte: reiniciar la firma evita que una vista de
        # consulta vuelva a preguntar por cambios ya descartados.
        sistema.nuevo_trabajador(preguntar=False)

    sistema._modo_vista_trabajador = modo
    pagina = sistema._w('stackTrabajadores')
    if modo == 'menu':
        pagina.setCurrentIndex(0)
        # Se reinicia el editor para impedir que una selección vieja sea
        # interpretada como actualización cuando se abre Registrar.
        sistema.nuevo_trabajador(preguntar=False)
        return True

    sistema._w('lblTituloGestionTrabajadores').setText(TITULOS[modo])
    sistema._w('lblAyudaGestionTrabajadores').setText(AYUDAS[modo])
    tabla = sistema._w('tablaTrabajadores')
    tabla.blockSignals(True)
    try:
        tabla.clearSelection()
        tabla.setCurrentCell(-1, -1)
    finally:
        tabla.blockSignals(False)

    # Entrar a Registrar o Modificar SIEMPRE empieza sin selección anterior.
    if modo in ('registrar', 'modificar'):
        sistema.nuevo_trabajador(preguntar=False)

    formulario = modo in ('registrar', 'modificar') and editable
    listado = modo != 'registrar'
    sistema._w('grupoTrabajador').setVisible(formulario)
    sistema._w('panelListadoTrab').setVisible(listado)

    mostrar = {
        'btnTrabGuardar': formulario,
        'btnTrabNuevo': modo == 'registrar' and editable,
        'btnTrabDesactivar': modo == 'bajas' and editable,
        'btnTrabReactivar': modo == 'bajas' and editable,
        'btnTrabDetalle': modo == 'modificar' and editable,
    }
    for nombre, visible in mostrar.items():
        control = sistema._w(nombre)
        control.setVisible(visible)
        control.setEnabled(visible)

    sistema._w('btnTrabGuardar').setText(
        'Guardar cambios' if modo == 'modificar' else 'Guardar trabajador')
    sistema._w('tituloListadoTrab').setText(
        'Trabajadores: activos e inactivos' if modo == 'bajas'
        else 'Selecciona un trabajador para editar' if modo == 'modificar'
        else 'Personal registrado')

    pagina.setCurrentIndex(1)
    # Consulta es de lectura incluso si el usuario cambia de tabla o actualiza.
    if modo == 'consultar':
        sistema._w('grupoTrabajador').hide()
    sistema._safe(sistema.cargar_trabajadores)
    return True


def al_seleccionar_trabajador(sistema):
    """Solo carga datos en el editor cuando la vista es Modificar."""
    if (getattr(sistema, '_modo_vista_trabajador', 'menu') == 'modificar'
            and tiene_permiso(sistema.usuario['rol'], 'captura')):
        sistema.editar_trabajador_seleccionado()

"""Navegación visual de Trabajadores v2.8.

Reutiliza los controles originales del main.ui (no duplica registros ni cambia
esquema de MySQL). Mantiene las restricciones ADMIN/CAPTURA/CONSULTA.

Cambios v2.8:
- El menú de Trabajadores pasa a 3 opciones: Registrar, Consultar y Modificar.
- Las bajas/reactivaciones se integran en Modificar.
- En Modificar ya no se muestra la tabla completa; se usa búsqueda directa.
- Se agrega un panel de historial del trabajador con sus eventos.
"""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QMessageBox, QGroupBox, QVBoxLayout

from database import conexion as db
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
    'bajas': 'Modificar trabajadores',
}
AYUDAS = {
    'registrar': 'Introduce los datos del trabajador. La ficha debe ser única, incluso si otra persona está inactiva.',
    'consultar': 'Busca por ficha, nombre, puesto o departamento. Esta pantalla no modifica registros.',
    'modificar': 'Busca al trabajador por ficha o nombre. Aquí puedes actualizar sus datos, ver si está inscrito en algún evento y cambiar su estado activo/inactivo.',
    'bajas': 'Las bajas y reactivaciones ahora se realizan desde Modificar trabajadores.',
}


# ---------------------------------------------------------------------------
# Construcción visual adicional (sin pedir cambios manuales al .ui)
# ---------------------------------------------------------------------------

def _asegurar_panel_historial(sistema):
    if getattr(sistema, '_panel_historial_trab', None) is not None:
        return sistema._panel_historial_trab
    grupo = sistema._w('grupoTrabajador')
    caja = QGroupBox('Eventos del trabajador', grupo.parent())
    caja.setObjectName('grupoHistorialTrabajador')
    layout = QVBoxLayout(caja)
    layout.setContentsMargins(18, 22, 18, 16)
    layout.setSpacing(8)
    etiqueta = QLabel('Busca un trabajador para ver su historial.', caja)
    etiqueta.setObjectName('lblHistorialTrabajador')
    etiqueta.setWordWrap(True)
    etiqueta.setTextFormat(Qt.RichText)
    etiqueta.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(etiqueta)
    layout.addStretch(0)

    padre_layout = grupo.parentWidget().layout()
    indice = padre_layout.indexOf(grupo)
    padre_layout.insertWidget(indice + 1, caja)
    sistema._panel_historial_trab = caja
    sistema._lbl_historial_trab = etiqueta
    return caja


def _asegurar_etiqueta_busqueda(sistema):
    if getattr(sistema, '_lbl_estado_busqueda_trab', None) is not None:
        return sistema._lbl_estado_busqueda_trab
    panel = sistema._w('panelListadoTrab')
    layout = panel.layout()
    etiqueta = QLabel('', panel)
    etiqueta.setObjectName('lblEstadoBusquedaTrabajador')
    etiqueta.setWordWrap(True)
    idx = 1 if layout.count() >= 1 else 0
    layout.insertWidget(idx, etiqueta)
    sistema._lbl_estado_busqueda_trab = etiqueta
    return etiqueta


def _mover_menu_a_tres_tarjetas(sistema):
    """Oculta la cuarta tarjeta y hace que Modificar ocupe toda la fila."""
    btn_bajas = sistema._w('btnTrabBajasMenu')
    btn_bajas.hide()
    btn_bajas.setEnabled(False)
    # También ocultar su etiqueta interna si se ve por separado.
    try:
        sistema._w('lblTituloTrabBajas').hide()
        sistema._w('lblCardTrabBajas').hide()
    except Exception:
        pass

    btn_mod = sistema._w('btnTrabModificarMenu')
    sistema._w('lblTituloTrabModificar').setText('MODIFICAR / ESTADO')
    grid = getattr(sistema, '_grid_trab_menu', None)
    if grid is None:
        grid = btn_mod.parentWidget().layout()
        sistema._grid_trab_menu = grid
    try:
        grid.removeWidget(btn_mod)
    except Exception:
        pass
    grid.addWidget(btn_mod, 1, 0, 1, 2)


# ---------------------------------------------------------------------------
# Búsqueda directa e historial
# ---------------------------------------------------------------------------

def _buscar_trabajadores_bd(texto):
    texto = (texto or '').strip()
    if not texto:
        return []
    like = f'%{texto}%'
    exacto = texto.lower()
    rows = db.fetchall(
        '''SELECT id, numero_ficha, nombre_completo, puesto, departamento, activo
           FROM trabajadores
           WHERE numero_ficha LIKE %s OR nombre_completo LIKE %s
              OR puesto LIKE %s OR departamento LIKE %s
           ORDER BY CASE
               WHEN LOWER(numero_ficha) = %s THEN 0
               WHEN LOWER(nombre_completo) = %s THEN 1
               ELSE 2 END,
               activo DESC, nombre_completo ASC
           LIMIT 25''',
        (like, like, like, like, exacto, exacto)
    )
    return rows


def _obtener_historial_trabajador(trabajador_id):
    return db.fetchall(
        '''SELECT c.clave_evento, c.nombre, c.fecha_inicio, c.fecha_fin,
                  c.modalidad, c.estado AS estado_evento,
                  i.estado AS estado_inscripcion
           FROM inscripciones i
           INNER JOIN cursos c ON c.id = i.curso_id
           WHERE i.trabajador_id = %s
           ORDER BY c.fecha_inicio DESC, c.id DESC''',
        (trabajador_id,)
    )


def _formato_fecha(valor):
    return valor.strftime('%d/%m/%Y') if hasattr(valor, 'strftime') else str(valor or '—')


def _render_historial(rows):
    if not rows:
        return (
            '<b>Situación actual:</b> No está inscrito en eventos.<br/>'
            '<b>Historial:</b> No hay eventos registrados para este trabajador.'
        )
    activos = [r for r in rows if str(r.get('estado_inscripcion') or '').upper() == 'INSCRITO'
               and str(r.get('estado_evento') or '').upper() != 'CANCELADO']
    lineas = []
    if activos:
        actual = '<br/>'.join(
            f'• <b>{r.get("clave_evento") or "Sin clave"}</b> — {r.get("nombre") or "Sin nombre"} '
            f'({"Presencial" if r.get("modalidad") == "PRESENCIAL" else "En línea" if r.get("modalidad") == "EN_LINEA" else (r.get("modalidad") or "—")}) '
            f'[{_formato_fecha(r.get("fecha_inicio"))} a {_formato_fecha(r.get("fecha_fin"))}]'
            for r in activos
        )
        lineas.append(f'<b>Situación actual:</b> Inscrito en {len(activos)} evento(s).<br/>{actual}')
    else:
        lineas.append('<b>Situación actual:</b> No tiene inscripciones activas.')

    historial = []
    for r in rows[:12]:
        historial.append(
            f'• <b>{r.get("clave_evento") or "Sin clave"}</b> — {r.get("nombre") or "Sin nombre"} '
            f'| {_formato_fecha(r.get("fecha_inicio"))} - {_formato_fecha(r.get("fecha_fin"))} '
            f'| inscripción: {str(r.get("estado_inscripcion") or "—").title()} '
            f'| evento: {str(r.get("estado_evento") or "—").replace("_", " ").title()}'
        )
    lineas.append('<b>Historial reciente:</b><br/>' + '<br/>'.join(historial))
    return '<br/><br/>'.join(lineas)


def _cargar_trabajador_en_formulario(sistema, row):
    sistema.trabajador_id = row['id']
    sistema._w('txtFicha').setText(str(row.get('numero_ficha') or ''))
    sistema._w('txtNombre').setText(str(row.get('nombre_completo') or ''))
    sistema._w('txtPuesto').setText(str(row.get('puesto') or ''))
    sistema._w('txtDepartamento').setText(str(row.get('departamento') or ''))
    sistema._guardar_firma_formulario('trabajador')
    btn_desactivar = sistema._w('btnTrabDesactivar')
    btn_reactivar = sistema._w('btnTrabReactivar')
    activo = int(row.get('activo') or 0) == 1
    btn_desactivar.setVisible(activo)
    btn_desactivar.setEnabled(activo)
    btn_reactivar.setVisible(not activo)
    btn_reactivar.setEnabled(not activo)

    historial = _obtener_historial_trabajador(row['id'])
    _asegurar_panel_historial(sistema)
    sistema._lbl_historial_trab.setText(_render_historial(historial))


def _limpiar_panel_modificar(sistema, mensaje=None):
    sistema.trabajador_id = None
    for nombre in ('txtFicha', 'txtNombre', 'txtPuesto', 'txtDepartamento'):
        sistema._w(nombre).clear()
    _asegurar_panel_historial(sistema)
    sistema._lbl_historial_trab.setText(mensaje or 'Busca un trabajador para ver su historial.')
    sistema._guardar_firma_formulario('trabajador')
    sistema._w('btnTrabDesactivar').hide()
    sistema._w('btnTrabReactivar').hide()


def _buscar_directo_modificar(sistema):
    if getattr(sistema, '_modo_vista_trabajador', 'menu') != 'modificar':
        return
    texto = sistema._w('txtBuscarTrabajador').text().strip()
    estado = _asegurar_etiqueta_busqueda(sistema)
    if not texto:
        estado.setText('Escribe una ficha, nombre, puesto o departamento para localizar al trabajador.')
        _limpiar_panel_modificar(sistema)
        return
    rows = _buscar_trabajadores_bd(texto)
    if not rows:
        estado.setText('No se encontró ningún trabajador con ese criterio.')
        _limpiar_panel_modificar(sistema, 'No hay datos para mostrar. Ajusta la búsqueda.')
        return

    candidato = None
    texto_min = texto.lower()
    for r in rows:
        if str(r.get('numero_ficha') or '').lower() == texto_min:
            candidato = r
            break
    if candidato is None and len(rows) == 1:
        candidato = rows[0]

    if candidato is None:
        estado.setText(f'Se encontraron {len(rows)} coincidencias. Escribe la ficha completa o un criterio más específico.')
        _limpiar_panel_modificar(sistema, 'Hay varias coincidencias. Afina la búsqueda para cargar un trabajador.')
        return

    estado.setText(f'Trabajador localizado: <b>{candidato.get("numero_ficha")}</b> — {candidato.get("nombre_completo")}.')
    _cargar_trabajador_en_formulario(sistema, candidato)


def _estilizar_boton_detalle(sistema):
    boton = sistema._w('btnTrabDetalle')
    boton.setText('Ver cédula')
    boton.setMinimumSize(0, 34)
    boton.setMaximumSize(150, 36)
    boton.setToolTip('Abrir la cédula del trabajador seleccionado')


# ---------------------------------------------------------------------------
# API pública del módulo
# ---------------------------------------------------------------------------

def configurar_vistas_trabajadores(sistema):
    """Prepara las vistas de Trabajadores sin tocar los otros módulos."""
    sistema._modo_vista_trabajador = 'menu'
    sistema._animaciones_trabajadores = []
    editable = tiene_permiso(sistema.usuario['rol'], 'captura')

    _mover_menu_a_tres_tarjetas(sistema)
    _asegurar_panel_historial(sistema)
    _asegurar_etiqueta_busqueda(sistema)
    _estilizar_boton_detalle(sistema)

    for modo, nombre in CARDAS.items():
        boton = sistema._w(nombre)
        if modo == 'bajas':
            boton.hide()
            boton.setEnabled(False)
            continue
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

    sistema._w('txtBuscarTrabajador').textChanged.connect(
        lambda _=None: sistema._safe(lambda: _buscar_directo_modificar(sistema)))

    mostrar_vista_trabajadores(sistema, 'menu', confirmar=False)


def mostrar_vista_trabajadores(sistema, modo, confirmar=True):
    """Un solo formulario y una sola tabla con vistas independientes."""
    if modo == 'bajas':
        modo = 'modificar'
    if modo not in ('registrar', 'consultar', 'modificar', 'menu'):
        raise ValueError(f'Vista de trabajadores desconocida: {modo}')

    editable = tiene_permiso(sistema.usuario['rol'], 'captura')
    if modo in ('registrar', 'modificar') and not editable:
        QMessageBox.warning(sistema.ui, 'Acceso restringido',
                            'Tu perfil solo puede consultar trabajadores.')
        return False

    anterior = getattr(sistema, '_modo_vista_trabajador', 'menu')
    if confirmar and anterior != modo and anterior in ('registrar', 'modificar'):
        if not sistema._confirmar_descartar('trabajador'):
            return False
        sistema.nuevo_trabajador(preguntar=False)

    sistema._modo_vista_trabajador = modo
    pagina = sistema._w('stackTrabajadores')
    if modo == 'menu':
        pagina.setCurrentIndex(0)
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

    if modo in ('registrar', 'modificar'):
        sistema.nuevo_trabajador(preguntar=False)

    formulario = modo in ('registrar', 'modificar') and editable
    listado = modo != 'registrar'
    sistema._w('grupoTrabajador').setVisible(formulario)
    sistema._w('panelListadoTrab').setVisible(listado)

    mostrar = {
        'btnTrabGuardar': formulario,
        'btnTrabNuevo': modo == 'registrar' and editable,
        'btnTrabDesactivar': modo == 'modificar' and editable,
        'btnTrabReactivar': modo == 'modificar' and editable,
        'btnTrabDetalle': modo == 'modificar' and editable,
    }
    for nombre, visible in mostrar.items():
        control = sistema._w(nombre)
        control.setVisible(visible)
        control.setEnabled(visible)

    sistema._w('btnTrabGuardar').setText(
        'Guardar cambios' if modo == 'modificar' else 'Guardar trabajador')
    if modo == 'consultar':
        sistema._w('tituloListadoTrab').setText('Personal registrado')
    elif modo == 'modificar':
        sistema._w('tituloListadoTrab').setText('Buscar trabajador')
    else:
        sistema._w('tituloListadoTrab').setText('')

    pagina.setCurrentIndex(1)
    sistema._safe(sistema.cargar_trabajadores)

    panel_hist = _asegurar_panel_historial(sistema)
    estado_busq = _asegurar_etiqueta_busqueda(sistema)
    if modo == 'consultar':
        tabla.show()
        estado_busq.hide()
        panel_hist.hide()
        sistema._w('grupoTrabajador').hide()
    elif modo == 'modificar':
        tabla.hide()
        estado_busq.show()
        estado_busq.setText('Escribe una ficha, nombre, puesto o departamento para localizar al trabajador.')
        panel_hist.show()
        sistema._w('txtBuscarTrabajador').setPlaceholderText('Buscar trabajador por ficha, nombre, puesto o departamento')
        _limpiar_panel_modificar(sistema)
    else:  # registrar
        tabla.hide()
        estado_busq.hide()
        panel_hist.hide()

    return True


def al_seleccionar_trabajador(sistema):
    """Solo carga datos desde la tabla cuando la vista es Modificar o Consultar."""
    modo = getattr(sistema, '_modo_vista_trabajador', 'menu')
    if modo == 'modificar' and tiene_permiso(sistema.usuario['rol'], 'captura'):
        # En v2.8 la modificación es búsqueda directa, no tabla masiva.
        return
    if modo == 'consultar':
        return

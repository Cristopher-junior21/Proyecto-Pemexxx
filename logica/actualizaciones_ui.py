"""Botones Actualizar de los módulos (v3.0).

Se crean al iniciar PySide6: no reemplazan main.ui ni alteran las imágenes.
Los módulos con varias subpantallas muestran Actualizar en todas sus vistas.
"""
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout

ENCABEZADOS = (
    # (módulo, índice de tabsPrincipal, nombre del título)
    ('Trabajadores', 1, 'titleTrabajadores'),
    ('Eventos', 2, 'titleCursos'),
    ('Inscripciones', 3, 'titleInscripciones'),
    ('Cédulas', 4, 'titleCedulas'),
    ('Reportes', 5, 'titleReportes'),
    ('Usuarios', 6, 'titleUsuarios'),
    ('Importar Excel', 7, 'titleImportarExcel'),
)


def _layout_con_widget(layout, widget):
    if layout is None:
        return None, -1
    for pos in range(layout.count()):
        item = layout.itemAt(pos)
        if item.widget() is widget:
            return layout, pos
        if item.layout():
            encontrado, indice = _layout_con_widget(item.layout(), widget)
            if encontrado is not None:
                return encontrado, indice
    return None, -1


def _boton_actualizar(parent, modulo):
    boton = QPushButton('Actualizar', parent)
    nombre = modulo.replace(' ', '').replace('é', 'e')
    boton.setObjectName('btnActualizar' + nombre)
    boton.setMinimumSize(104, 32)
    boton.setMaximumSize(135, 36)
    boton.setToolTip('Recargar los registros desde MySQL sin cerrar esta pantalla')
    boton.setStyleSheet('''QPushButton {
        background: #E6F0E9; color: #0E4A45;
        border: 1px solid #A9CBB7; border-radius: 8px;
        font-family: Rockwell; font-weight: bold; padding: 6px 12px;
    } QPushButton:hover { background: #D7E9DC; }
      QPushButton:pressed { background: #BFDDC9; }''')
    return boton


def instalar_botones_actualizar(sistema):
    sistema._actualizadores_modulos = {}
    tabs = sistema._w('tabsPrincipal')
    for modulo, indice_tab, titulo_nombre in ENCABEZADOS:
        titulo = sistema._w(titulo_nombre)
        tab = tabs.widget(indice_tab)
        boton = _boton_actualizar(tab, modulo)
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addStretch(1)
        fila.addWidget(boton)
        if modulo in ('Trabajadores', 'Eventos'):
            # Los títulos de estos dos módulos solo existen en la pantalla
            # de tarjetas; el botón debe permanecer visible al entrar a
            # Consultar, Registrar, Modificar, etc.
            layout_principal = tab.layout()
            if not isinstance(layout_principal, QVBoxLayout):
                raise RuntimeError(f'No se encontró el diseño principal de {modulo}.')
            layout_principal.insertLayout(0, fila)
        else:
            # Los otros encabezados son estáticos: colocamos Actualizar a
            # su derecha, sin agregar otra fila ni alterar el espacio vertical.
            contenedor = titulo.parentWidget()
            layout, pos = _layout_con_widget(contenedor.layout(), titulo)
            if not isinstance(layout, QVBoxLayout) or pos < 0:
                raise RuntimeError(f'No se encontró el encabezado de {modulo}.')
            layout.takeAt(pos)
            fila.insertWidget(0, titulo)
            layout.insertLayout(pos, fila)
        boton.clicked.connect(lambda checked=False: sistema._safe(sistema.actualizar_todo))
        sistema._actualizadores_modulos[modulo] = boton

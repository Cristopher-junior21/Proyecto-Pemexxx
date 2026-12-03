from pathlib import Path
from xml.etree import ElementTree as ET
import ast, zipfile, re

base=Path(__file__).parent
ui=ET.parse(base/'ui/main.ui').getroot()
widgets={w.attrib.get('name') for w in ui.iter('widget')}
layout=next(w for w in ui.iter('layout') if w.attrib.get('name')=='cuadriculaMenuTrabajadores')
cards=[(i.attrib.get('row'),i.attrib.get('column'),i.find('widget').attrib.get('name')) for i in layout.findall('item')]
assert cards==[('0','0','btnTrabRegistrarMenu'),('0','1','btnTrabConsultarMenu'),('0','2','btnTrabModificarMenu')],cards
assert 'btnTrabBajasMenu' not in widgets
assert all(w in widgets for w in ('btnTrabGuardar','btnTrabDesactivar','btnTrabReactivar', 'grupoTrabajador','tablaTrabajadores','txtBuscarTrabajador'))
for file in (base/'logica/navegacion_trabajadores.py',base/'logica/trabajadores.py'):
    ast.parse(file.read_text(encoding='utf-8'))
nav=(base/'logica/navegacion_trabajadores.py').read_text(encoding='utf-8')
assert '_buscar_directo_modificar' in nav
assert '_obtener_historial_trabajador' in nav
assert 'trabajador_id' in (base/'logica/trabajadores.py').read_text(encoding='utf-8')
assert 'btnTrabBajasMenu' not in nav
print('Validación XML y sintaxis Python: OK. Tarjetas:', cards)

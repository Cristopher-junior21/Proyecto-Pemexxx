"""Pruebas sin conexión MySQL ni PySide6. Ejecutar desde raíz con python -m unittest discover -s tests -p 'test_permisos.py'"""
import ast
import importlib.util
import unittest
import os
from pathlib import Path
from xml.etree import ElementTree as etree

BASE = Path(__file__).resolve().parents[1]
SRC = BASE / 'logica'

def cargar_reglas():
    spec=importlib.util.spec_from_file_location('reglas_22', SRC / 'reglas.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

REGLAS=cargar_reglas()

class PruebaReglasRoles(unittest.TestCase):
    def test_matriz_operaciones(self):
        esperado={
          'ADMIN': {'consulta','captura','reporte','cedula','admin'},
          'CAPTURA':{'consulta','captura','cedula'},
          'CONSULTA':{'consulta','reporte'},
        }
        universo={'consulta','captura','reporte','cedula','admin'}
        for rol,permitidas in esperado.items():
            for operacion in universo:
                self.assertEqual(REGLAS.tiene_permiso(rol, operacion),operacion in permitidas,
                                 (rol,operacion))
        for op in universo:
            self.assertFalse(REGLAS.tiene_permiso('SIN_ROL',op))

    def test_matriz_paginas(self):
        for r in ('CAPTURA','CONSULTA'):
            self.assertFalse(REGLAS.puede_abrir_modulo(r,'Usuarios'))
        self.assertFalse(REGLAS.puede_abrir_modulo('CAPTURA','Reportes'))
        self.assertTrue(REGLAS.puede_abrir_modulo('CONSULTA','Reportes'))
        self.assertFalse(REGLAS.puede_abrir_modulo('CONSULTA','Cedulas'))
        for pag in ('Inicio','Trabajadores','Cursos','Inscripciones','Cedulas','Reportes','Usuarios'):
            self.assertTrue(REGLAS.puede_abrir_modulo('ADMIN',pag))

    def test_controles_compatibles_con_la_ui_v21(self):
        ui = Path(os.environ.get('CANGREJERA_TEST_UI', BASE / 'ui' / 'main.ui'))
        if not ui.exists():
            self.skipTest('La interfaz main.ui se encuentra en el repositorio existente.')
        root=etree.parse(str(ui))
        for nombre in (
            'tabsPrincipal','btnNavInicio','btnNavTrabajadores','btnNavCursos',
            'btnNavInscripciones','btnNavCedulas','btnNavReportes','btnNavUsuarios',
            'grupoTrabajador','grupoInscripcion','btnAbrirRegistroEventos',
            'btnAbrirListadoEventos','btnEventosCumplidos','btnEventosCancelados',
            'btnInscribir','btnDarBaja','btnTrabGuardar','btnCursoGuardar',
            'btnUsuarioGuardar','btnReportePdf','btnCedulaGenerar'):
            self.assertTrue(root.findall(f".//*[@name='{nombre}']"),nombre)

class Widget:
    def __init__(self):
        self.visible=True;self.enabled=True;self.text='';self.tooltip=''
    def setVisible(self,val):self.visible=val
    def setEnabled(self,val):self.enabled=val
    def hide(self):self.visible=False
    def setText(self,val):self.text=val
    def setToolTip(self,val):self.tooltip=val

class Tabs(Widget):
    def __init__(self):
        super().__init__();self.index=0;self.enabled_tabs={};self.visible_tabs={}
    def setTabEnabled(self,idx,val):self.enabled_tabs[idx]=val
    def setTabVisible(self,idx,val):self.visible_tabs[idx]=val
    def currentIndex(self):return self.index
    def setCurrentIndex(self,idx):self.index=idx

class Fake:
    def __init__(self,rol):
        self.usuario={'rol':rol}
        self.widgets={'tabsPrincipal':Tabs()}
    def _w(self,n):
        return self.widgets.setdefault(n,Widget())

# Importa el método del AST sin ejecutar los imports de PySide6.
source=(SRC/'sistema.py').read_text(encoding='utf8')
tree=ast.parse(source)
clase=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='SistemaCapacitacion')
method=next(x for x in clase.body if isinstance(x,ast.FunctionDef) and x.name=='_aplicar_permisos')
method.decorator_list=[]
module=ast.Module(body=[method],type_ignores=[])
code=compile(ast.fix_missing_locations(module),'<metodo_permisos>','exec')
namespace={'tiene_permiso':REGLAS.tiene_permiso,'puede_abrir_modulo':REGLAS.puede_abrir_modulo,
           'PAGINAS':[(x,x,x) for x in ('Inicio','Trabajadores','Cursos','Inscripciones','Cedulas','Reportes','Usuarios')]}
exec(code,namespace)
aplicar=namespace['_aplicar_permisos']

class PruebaPantallasRoles(unittest.TestCase):
    def test_admin_ve_todas_las_pantallas_y_acciones(self):
        f=Fake('ADMIN');aplicar(f)
        self.assertTrue(all(f._w('btnNav'+n).visible for n in ('Inicio','Trabajadores','Cursos','Inscripciones','Cedulas','Reportes','Usuarios')))
        self.assertTrue(f._w('btnTrabGuardar').enabled)

    def test_captura_sin_reportes_y_sin_usuarios(self):
        f=Fake('CAPTURA');aplicar(f)
        for n in ('Reportes','Usuarios'):
            self.assertFalse(f._w('btnNav'+n).visible)
        self.assertTrue(f._w('btnNavCedulas').visible)
        self.assertTrue(f._w('btnAbrirRegistroEventos').enabled)

    def test_consulta_ve_solo_listados_y_reportes(self):
        f=Fake('CONSULTA');aplicar(f)
        for n in ('Usuarios','Cedulas'):
            self.assertFalse(f._w('btnNav'+n).visible)
        self.assertTrue(f._w('btnNavReportes').visible)
        for n in ('btnTrabGuardar','btnTrabNuevo','btnTrabDesactivar','btnAbrirRegistroEventos',
                  'btnAbrirListadoEventos','btnEditarEventoListado','btnCursoCancelar',
                  'btnInscribir','btnDarBaja','btnRegistrarAscenso','btnCedulaGenerar'):
            self.assertFalse(f._w(n).visible,n)
            self.assertFalse(f._w(n).enabled,n)
        self.assertFalse(f._w('grupoTrabajador').visible)
        self.assertFalse(f._w('grupoInscripcion').visible)
        self.assertTrue(f._w('btnEventosCumplidos').visible)
        self.assertTrue(f._w('btnEventosCancelados').visible)
        self.assertEqual(f._w('btnEventosCumplidos').text,'CONSULTAR EVENTOS')

if __name__=='__main__':unittest.main()


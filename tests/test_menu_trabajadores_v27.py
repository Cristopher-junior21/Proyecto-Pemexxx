"""Comprobaciones estáticas de compatibilidad v2.7 (sin instalar PySide6 ni BD)."""
import ast
import re
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[1]

class MenuTrabajadoresV27(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ET.parse(BASE / 'ui/main.ui').getroot()
        cls.widget_names = [n.get('name') for n in cls.root.iter('widget') if n.get('name')]

    def test_nombres_widget_unicos(self):
        self.assertEqual(len(self.widget_names),len(set(self.widget_names)))

    def test_menus_existentes_no_se_pierden(self):
        mandatory=('tabsPrincipal','tabTrabajadores','tabCursos','paginaSeleccionEventos',
                   'tabInscripciones','tabCedulas','tabReportes','tabUsuarios',
                   'tabImportarExcel','btnNavTrabajadores','btnNavImportarExcel',
                   'txtFicha','txtNombre','txtPuesto','txtDepartamento',
                   'tablaTrabajadores','txtBuscarTrabajador',
                   'btnTrabGuardar','btnTrabNuevo','btnTrabDesactivar',
                   'btnTrabReactivar','btnTrabDetalle',
                   'btnAbrirRegistroEventos','btnEventosCumplidos',
                   'btnAbrirListadoEventos','btnEventosCancelados')
        for name in mandatory:
            with self.subTest(name=name):
                self.assertIn(name,self.widget_names)

    def test_tarjetas_y_paginas(self):
        names=('stackTrabajadores','paginaMenuTrabajadores','paginaGestionTrabajadores',
               'btnTrabRegistrarMenu','btnTrabConsultarMenu',
               'btnTrabModificarMenu','btnTrabBajasMenu',
               'btnVolverMenuTrabajadores','lblTituloGestionTrabajadores',
               'lblAyudaGestionTrabajadores')
        for name in names:
            with self.subTest(name=name): self.assertIn(name,self.widget_names)

    def test_trabajadores_tiene_solo_un_formulario_y_una_tabla(self):
        for name in ('grupoTrabajador','tablaTrabajadores','txtFicha','btnTrabGuardar'):
            self.assertEqual(self.widget_names.count(name),1)

    def test_assets(self):
        for f in ('icono_trab_registrar.png','icono_trab_consultar.png',
                  'icono_trab_modificar.png','icono_trab_bajas.png','icono_trab_banner.png'):
            self.assertTrue((BASE / 'assets' / f).stat().st_size>100)

    def test_python_compila(self):
        for f in ('logica/sistema.py','logica/navegacion_trabajadores.py'):
            source=(BASE / f).read_text(encoding='utf8')
            ast.parse(source,filename=f)

    def test_no_se_aplican_iconos_a_botones_internos(self):
        src=(BASE/'logica/iconos_botones.py').read_text(encoding='utf8')
        self.assertNotIn("'btnTrabGuardar'",src)
        self.assertNotIn("'btnTrabDesactivar'",src)

    def test_reglas_rol(self):
        src=(BASE/'logica/navegacion_trabajadores.py').read_text(encoding='utf8')
        self.assertIn("modo in ('registrar', 'modificar', 'bajas') and not editable",src)
        self.assertIn("modo == 'consultar'",src)
        self.assertIn("anterior != modo",src)

    def test_qss(self):
        src=(BASE/'ui/style.qss').read_text(encoding='utf8')
        self.assertEqual(src.count('{'),src.count('}'))
        for name in ('btnTrabRegistrarMenu','btnTrabConsultarMenu',
                     'btnTrabModificarMenu','btnTrabBajasMenu'):
            self.assertIn(name,src)

if __name__=='__main__':unittest.main()

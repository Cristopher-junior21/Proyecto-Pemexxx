"""Pruebas v2.6 sin conectar a MySQL; ejecutar con: python -m unittest tests.test_importacion_v26"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook
from logica import importacion_excel as imp


class ConexionSimulada:
    def __init__(self):
        self.sentencias=[]
        self.committed=False
        self.rolled_back=False

    def cursor(self): return self
    def execute(self,sql,params=()):self.sentencias.append((sql,params))
    def commit(self):self.committed=True
    def rollback(self):self.rolled_back=True
    def close(self):pass
    def __enter__(self):return self
    def __exit__(self,*args):pass


class PruebasImportacion(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ruta=Path(self.tmp.name)/'importar.xlsx'
        wb=Workbook()
        w=wb.active;w.title='Trabajadores'
        w.append(['Ficha','Nombre completo','Puesto','Departamento'])
        w.append(['00001',None,None,None])
        w.append(['00001','Repetido','Operador','Gas'])
        w.append([None,'Sin ficha','Operador','Gas'])
        v=wb.create_sheet('Eventos')
        v.append(['Clave del evento','Nombre del evento','Tipo','Clasificación','Modalidad',
                  'Fecha inicio','Fecha fin','Hora inicio','Hora fin','Lugar','Enlace virtual','Instructor'])
        v.append(['00001234',None,'Cangrejera','Contractual','Presencial',
                  '24/11/2025','25/11/2025','09:00','17:00',None,None,None])
        v.append(['00001234','Repetido','Cangrejera','Contractual','Presencial',
                  '24/11/2025','25/11/2025','09:00','17:00',None,None,None])
        v.append(['00009999','Sin fecha','Gas','Ascenso','En línea',
                  None,'25/11/2025','09:00','17:00',None,None,None])
        wb.save(self.ruta)

    def _lectura_db(self, sql, params=()):
        if 'FROM trabajadores' in sql:return [{'numero_ficha':'00009'}]
        if 'FROM cursos' in sql:return [{'clave_evento':'12345678'}]
        if 'FROM tipos_curso' in sql:return [{'id':1,'nombre':'Cangrejera'},{'id':2,'nombre':'Gas'}]
        raise AssertionError(sql)

    def test_vista_previa_sin_guardar_y_duplicados(self):
        with patch.object(imp.db, 'fetchall', self._lectura_db):
            vista=imp.preparar_excel(str(self.ruta))
        self.assertEqual((vista.listos,vista.existentes,vista.errores),(2,2,2))
        self.assertEqual(vista.filas[0].datos['nombre_completo'],'Pendiente')
        self.assertEqual(vista.filas[0].datos['puesto'],'Pendiente')
        self.assertEqual(vista.filas[3].datos['lugar'],'Pendiente')
        self.assertEqual(vista.filas[3].datos['instructor'],'Pendiente')

    def test_consulta_bloqueado_sin_sql(self):
        with self.assertRaises(PermissionError):
            imp.importar_previsualizados(imp.VistaPreviaExcel('x',[]),'CONSULTA')

    def test_importa_solo_nuevos_con_transaccion(self):
        with patch.object(imp.db,'fetchall',self._lectura_db):
            vista=imp.preparar_excel(str(self.ruta))
        conn=ConexionSimulada()
        with patch.object(imp.db, 'connection', lambda: conn):
            resumen=imp.importar_previsualizados(vista,'CAPTURA')
        self.assertTrue(conn.committed)
        self.assertFalse(conn.rolled_back)
        self.assertEqual((resumen['trabajadores'],resumen['eventos']),(1,1))
        self.assertEqual(sum('INSERT INTO' in q for q,params in conn.sentencias),2)
        self.assertFalse(any('UPDATE ' in q or 'DELETE ' in q for q,_ in conn.sentencias))


if __name__=='__main__':unittest.main()

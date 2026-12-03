"""Pruebas de solicitudes de recuperación sin servidor MySQL.

Ejecutar en el entorno del proyecto:
.\\.venv\\Scripts\\python.exe -m unittest tests.test_solicitudes_v30
"""
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from logica import solicitudes_recuperacion as svc


class CursorFalso:
    def __init__(self, datos):
        self.datos = datos
        self.fila = None
        self.rowcount = 0

    def execute(self, consulta, valores=()):
        sql = ' '.join(consulta.lower().split())
        self.rowcount = 0
        self.fila = None
        if sql.startswith('select id from usuarios'):
            if valores[0] == self.datos['cuenta']:
                self.fila = {'id': 1}
        elif sql.startswith('select id from solicitudes_recuperacion'):
            pendientes = [x for x in self.datos['solicitudes'] if x['estado'] in ('PENDIENTE','APROBADA')]
            if pendientes:
                self.fila = {'id': pendientes[-1]['id']}
        elif sql.startswith('insert into solicitudes_recuperacion'):
            self.datos['solicitudes'].append({'id': len(self.datos['solicitudes']) + 1,
                                            'usuario_id': valores[0], 'estado': 'PENDIENTE'})
            self.rowcount = 1
        elif sql.startswith('select s.usuario_id'):
            sid = valores[0]
            for r in self.datos['solicitudes']:
                if r['id'] == sid:
                    self.fila = dict(usuario_id=r['usuario_id'], estado=r['estado'], activo=1)
                    break
        elif sql.startswith('update solicitudes_recuperacion'):
            if "set estado='aprobada'" in sql:
                for r in self.datos['solicitudes']:
                    if r['id'] == valores[1]:
                        r['estado'] = 'APROBADA'; self.rowcount = 1
            elif "set estado='rechazada'" in sql:
                for r in self.datos['solicitudes']:
                    if r['id'] == valores[1] and r['estado'] == 'PENDIENTE':
                        r['estado'] = 'RECHAZADA'; self.rowcount = 1
        else:
            raise AssertionError('SQL no contemplado: ' + sql)

    def fetchone(self):
        return self.fila

    def close(self):
        pass


class ConexionFalsa:
    def __init__(self, datos):
        self.datos = datos
    def cursor(self, dictionary=False):
        return CursorFalso(self.datos)
    def commit(self):
        pass
    def rollback(self):
        pass


class PruebasSolicitudes(unittest.TestCase):
    def setUp(self):
        self.datos = {'cuenta': 'F-12345', 'solicitudes': []}
        @contextmanager
        def connection():
            yield ConexionFalsa(self.datos)
        self.p = patch.object(svc.db, 'connection', connection)
        self.p.start()
        self.admin = {'id': 99, 'rol': 'ADMIN'}

    def tearDown(self):
        self.p.stop()

    def test_crea_una_sola_solicitud_pendiente(self):
        self.assertTrue(svc.solicitar('12345'))
        self.assertTrue(svc.solicitar('F-12345'))
        self.assertEqual(len(self.datos['solicitudes']), 1)
        self.assertEqual(self.datos['solicitudes'][0]['estado'], 'PENDIENTE')

    def test_no_revela_usuario_inexistente(self):
        self.assertTrue(svc.solicitar('99999'))
        self.assertEqual(self.datos['solicitudes'], [])

    def test_rol_consulta_no_autoriza(self):
        svc.solicitar('12345')
        with self.assertRaises(PermissionError):
            svc.generar_para_solicitud({'id': 2, 'rol': 'CONSULTA'}, 1)
        with self.assertRaises(PermissionError):
            svc.rechazar({'id': 2, 'rol': 'CAPTURA'}, 1)

    def test_administrador_puede_aprobar_y_emitir_codigo(self):
        svc.solicitar('12345')
        with patch.object(svc, 'registrar_codigo', return_value='codigo-temporal') as token:
            self.assertEqual(svc.generar_para_solicitud(self.admin, 1), 'codigo-temporal')
            token.assert_called_once()
        self.assertEqual(self.datos['solicitudes'][0]['estado'], 'APROBADA')

    def test_administrador_puede_rechazar_pendientes(self):
        svc.solicitar('12345')
        svc.rechazar(self.admin, 1)
        self.assertEqual(self.datos['solicitudes'][0]['estado'], 'RECHAZADA')
        svc.solicitar('12345')
        self.assertEqual(len(self.datos['solicitudes']), 2)


if __name__ == '__main__':
    unittest.main()

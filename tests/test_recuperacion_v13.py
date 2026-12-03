"""Pruebas que no requieren MySQL Server: un conector simulado."""
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager

from logica import recuperacion


class FakeCursor:
    def __init__(self, store):
        self.store = store
        self.row = None

    def execute(self, sql, params=()):
        normalized = ' '.join(sql.split()).lower()
        if normalized.startswith('update recuperaciones_contrasena set usado_en=utc_timestamp() where usuario_id'):
            for r in self.store['codes']:
                if r['user_id'] == params[0] and not r['used']:
                    r['used'] = True
        elif normalized.startswith('insert into recuperaciones_contrasena'):
            self.store['codes'].append({'id':len(self.store['codes']) + 1,
                'user_id': params[0], 'hash': params[1], 'attempts':0,
                'used':False, 'expiry':datetime.now(timezone.utc) + timedelta(minutes=30)})
        elif normalized.startswith('select r.id, r.codigo_hash'):
            username = params[0]
            found = [r for r in reversed(self.store['codes']) if
                username=='demo' and r['user_id']==1 and not r['used']
                and r['attempts'] < params[1] and r['expiry'] > datetime.now(timezone.utc)]
            self.row = ({'id':found[0]['id'],'codigo_hash':found[0]['hash'],
                'intentos':found[0]['attempts'],'usuario_id':1} if found else None)
        elif normalized.startswith('update recuperaciones_contrasena set intentos'):
            for r in self.store['codes']:
                if r['id'] == params[0]: r['attempts'] += 1
        elif normalized.startswith('update usuarios set password_hash'):
            self.store['users'][params[1]] = params[0]
        elif normalized.startswith('update solicitudes_recuperacion set estado='):
            # Nuevas versiones cierran solicitudes internas al cambiar la clave.
            pass
        elif normalized.startswith('update recuperaciones_contrasena set usado_en=utc_timestamp() where id'):
            for r in self.store['codes']:
                if r['id']==params[0]: r['used']=True
        else:
            raise AssertionError('Consulta inesperada: ' + normalized)

    def fetchone(self): return self.row
    def close(self): pass


class FakeConnection:
    def __init__(self, store): self.store = store
    def cursor(self, dictionary=False): return FakeCursor(self.store)
    def commit(self): pass
    def rollback(self): pass


class TestsRecuperacion(unittest.TestCase):
    def setUp(self):
        self.store = {'codes':[], 'users':{}}
        @contextmanager
        def connection():
            yield FakeConnection(self.store)
        self.patch = patch.object(recuperacion.db, 'connection', connection)
        self.patch.start()

    def tearDown(self): self.patch.stop()

    def test_codigo_es_unico_y_se_normaliza(self):
        a = recuperacion.generar_codigo()
        b = recuperacion.generar_codigo()
        self.assertNotEqual(a, b)
        self.assertEqual(len(recuperacion.normalizar_codigo(a)), 32)
        self.assertEqual(recuperacion.normalizar_codigo(a.upper()), recuperacion.normalizar_codigo(a))

    def test_reset_consumo_unico(self):
        codigo=recuperacion.registrar_codigo(1)
        self.assertTrue(recuperacion.restablecer_con_codigo('demo', codigo, 'ClaveMuySegura123!'))
        self.assertFalse(recuperacion.restablecer_con_codigo('demo', codigo, 'OtraClaveSegura123!'))
        self.assertTrue(recuperacion._hasher.verify(self.store['users'][1], 'ClaveMuySegura123!'))

    def test_no_admite_contrasena_corta(self):
        codigo=recuperacion.registrar_codigo(1)
        self.assertFalse(recuperacion.restablecer_con_codigo('demo', codigo, 'corta'))
        self.assertFalse(self.store['codes'][0]['used'])

    def test_cinco_errores_bloquean_codigo(self):
        codigo=recuperacion.registrar_codigo(1)
        incorrecto='0'*32 if recuperacion.normalizar_codigo(codigo) != '0'*32 else '1'*32
        for _ in range(5):
            self.assertFalse(recuperacion.restablecer_con_codigo('demo', incorrecto, 'ClaveDePrueba1234'))
        self.assertEqual(self.store['codes'][0]['attempts'], 5)
        self.assertFalse(recuperacion.restablecer_con_codigo('demo', codigo, 'ClaveDePrueba1234'))

    def test_codigo_expirado(self):
        codigo=recuperacion.registrar_codigo(1)
        self.store['codes'][0]['expiry']=datetime.now(timezone.utc)-timedelta(seconds=1)
        self.assertFalse(recuperacion.restablecer_con_codigo('demo', codigo, 'ClaveDePrueba1234'))

if __name__=='__main__': unittest.main()

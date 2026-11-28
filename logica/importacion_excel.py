"""Importación supervisada de trabajadores y eventos desde libros Excel (.xlsx).

Separación deliberada de la UI: ninguna operación de lectura modifica MySQL.
Se insertan registros nuevos solamente; las fichas y claves existentes se omiten.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
import re
import unicodedata

from database import conexion as db
from logica.reglas import (validar_clave_evento, calcular_horas_programadas,
                          validar_duracion, estado_evento, CLASIFICACIONES,
                          tiene_permiso)

MAX_ARCHIVO = 12 * 1024 * 1024
MAX_FILAS = 5000  # límite por hoja, para no congelar la interfaz con archivos gigantes
PENDIENTE = 'Pendiente'


@dataclass
class FilaExcel:
    hoja: str
    fila: int
    clave: str
    nombre: str
    estado: str  # Listo | Existente | Error
    detalle: str
    datos: dict = field(default_factory=dict)


@dataclass
class VistaPreviaExcel:
    ruta: str
    filas: list[FilaExcel]

    @property
    def listos(self):
        return sum(f.estado == 'Listo' for f in self.filas)

    @property
    def existentes(self):
        return sum(f.estado == 'Existente' for f in self.filas)

    @property
    def errores(self):
        return sum(f.estado == 'Error' for f in self.filas)


def _normalizar(valor) -> str:
    texto = unicodedata.normalize('NFKD', str(valor or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '_', texto.lower()).strip('_')


COLUMNAS = {
    'Trabajadores': {
        'ficha': ('ficha','numero_ficha','no_ficha','num_ficha','numero_de_ficha'),
        'nombre': ('nombre_completo','nombre','trabajador','nombre_del_trabajador'),
        'puesto': ('puesto','cargo','categoria'),
        'departamento': ('departamento','area','departamento_adscripcion'),
        'activo': ('activo','estado','estatus','activo_opcional'),
    },
    'Eventos': {
        'clave': ('clave_evento','clave_del_evento','id_evento','id_del_evento','id','clave','codigo_evento'),
        'nombre': ('nombre_evento','nombre_del_evento','nombre','evento','curso','nombre_curso'),
        'tipo': ('tipo','tipo_evento','tipo_de_evento','area','tipo_curso','tipo_curso_id'),
        'clasificacion': ('clasificacion','clasificacion_evento','subtipo'),
        'modalidad': ('modalidad','forma','tipo_modalidad'),
        'inicio': ('fecha_inicio','fecha_de_inicio','inicio'),
        'fin': ('fecha_fin','fecha_de_fin','fecha_termino','termino','fin'),
        'hora_inicio': ('hora_inicio','hora_de_inicio','horario_inicio'),
        'hora_fin': ('hora_fin','hora_de_fin','horario_fin'),
        'lugar': ('lugar','sede','ubicacion'),
        'enlace': ('enlace_virtual','enlace','liga','url','link'),
        'instructor': ('instructor','nombre_instructor','facilitador'),
    },
}


def _texto(valor, *, pendiente=False) -> str:
    if valor is None or str(valor).strip() == '':
        return PENDIENTE if pendiente else ''
    if isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool):
        if float(valor).is_integer():
            return str(int(valor))
    return str(valor).strip()


def _fecha(valor) -> date:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, (int, float)):
        # Excel usa días desde 1899; openpyxl normalmente devuelve datetime si
        # la celda tiene formato de fecha, pero algunos archivos no lo tienen.
        from openpyxl.utils.datetime import from_excel
        return from_excel(valor).date()
    txt = _texto(valor)
    for patron in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%d/%m/%y'):
        try:
            return datetime.strptime(txt, patron).date()
        except ValueError:
            pass
    raise ValueError('Fecha obligatoria; utiliza DD/MM/AAAA o AAAA-MM-DD.')


def _hora(valor) -> time:
    if isinstance(valor, datetime):
        return valor.time().replace(microsecond=0)
    if isinstance(valor, time):
        return valor.replace(microsecond=0)
    if isinstance(valor, (int, float)) and 0 <= valor < 1:
        minutos = round(valor * 24 * 60)
        return time((minutos // 60) % 24, minutos % 60)
    txt = _texto(valor)
    for formato in ('%H:%M', '%H:%M:%S', '%I:%M %p', '%I:%M%p'):
        try:
            return datetime.strptime(txt, formato).time()
        except ValueError:
            pass
    raise ValueError('Hora obligatoria; utiliza HH:MM (formato de 24 horas).')


def _id_o_ficha(valor, *, longitud):
    txt = _texto(valor)
    if isinstance(valor, float) and not valor.is_integer():
        raise ValueError('La clave o ficha debe ser un número entero.')
    if not txt or txt.lower() == 'pendiente':
        raise ValueError('Falta la clave/ficha obligatoria; no puede sustituirse por Pendiente.')
    if longitud == 8:
        return validar_clave_evento(txt)
    # Fichas de trabajadores: la BD admite texto, incluidas fichas con prefijo.
    # Se conserva el valor tal cual para evitar alterar una ficha existente.
    if len(txt) > 30:
        raise ValueError('La ficha debe tener 30 caracteres como máximo.')
    return txt


def _valor(row, columnas, campo):
    posicion = columnas.get(campo)
    return row[posicion] if posicion is not None and posicion < len(row) else None


def _modalidad(valor):
    v = _normalizar(valor)
    if v in ('presencial',):
        return 'PRESENCIAL'
    if v in ('en_linea','online','virtual','enlinea'):
        return 'EN_LINEA'
    raise ValueError('Modalidad obligatoria: Presencial o En línea.')


def _clasificacion(valor):
    v = _normalizar(valor).upper()
    if v == 'CONTRACTUALES':
        v = 'CONTRACTUAL'
    if v not in CLASIFICACIONES:
        raise ValueError('Clasificación obligatoria: Contractual, Confianza o Ascenso.')
    return v


def _construir_trabajador(row, columnas):
    ficha = _id_o_ficha(_valor(row, columnas, 'ficha'), longitud=30)
    estado_texto = _normalizar(_valor(row, columnas, 'activo'))
    if estado_texto in ('', '1', 'activo', 'si', 'true'):
        activo = 1  # Altas nuevas activas cuando la columna no fue proporcionada.
    elif estado_texto in ('0', 'inactivo', 'no', 'false'):
        activo = 0
    else:
        raise ValueError('Estado de trabajador inválido: usa Activo/Inactivo, 1/0.')
    datos = {
        'numero_ficha': ficha,
        'nombre_completo': _texto(_valor(row, columnas,'nombre'), pendiente=True)[:160],
        'puesto': _texto(_valor(row, columnas,'puesto'), pendiente=True)[:120],
        'departamento': _texto(_valor(row, columnas,'departamento'), pendiente=True)[:120],
        'activo': activo,
    }
    return ficha, datos['nombre_completo'], datos


def _construir_evento(row, columnas, tipos, anio_actual):
    clave = _id_o_ficha(_valor(row, columnas, 'clave'), longitud=8)
    nombre = _texto(_valor(row, columnas,'nombre'), pendiente=True)[:200]
    tipo_texto = _texto(_valor(row, columnas,'tipo'))
    tipo_id = tipos.get(_normalizar(tipo_texto))
    if not tipo_id:
        raise ValueError(f'Tipo obligatorio no reconocido: {tipo_texto or "vacío"}. Usa un tipo activo de MySQL.')
    clas = _clasificacion(_valor(row, columnas,'clasificacion'))
    modalidad = _modalidad(_valor(row, columnas,'modalidad'))
    inicio = _fecha(_valor(row, columnas,'inicio'))
    fin = _fecha(_valor(row, columnas,'fin'))
    if inicio.year != fin.year:
        raise ValueError('El evento debe comenzar y terminar en el mismo año de gestión.')
    if inicio.year > anio_actual or fin.year > anio_actual:
        raise ValueError('No se pueden importar eventos de años futuros.')
    h_ini = _hora(_valor(row, columnas,'hora_inicio'))
    h_fin = _hora(_valor(row, columnas,'hora_fin'))
    duracion = validar_duracion(calcular_horas_programadas(inicio, fin, h_ini, h_fin))
    lugar = _texto(_valor(row, columnas,'lugar'), pendiente=modalidad == 'PRESENCIAL')[:160]
    enlace = _texto(_valor(row, columnas,'enlace'), pendiente=modalidad == 'EN_LINEA')[:500]
    instructor = _texto(_valor(row, columnas,'instructor'), pendiente=True)[:160]
    datos = {
        'clave_evento': clave, 'nombre': nombre,
        'tipo_curso_id': tipo_id, 'modalidad': modalidad,
        'clasificacion_evento': clas, 'fecha_inicio': inicio,
        'fecha_fin': fin, 'hora_inicio': h_ini, 'hora_fin': h_fin,
        'duracion_horas': duracion,
        'lugar': (lugar or None) if modalidad == 'PRESENCIAL' else None,
        'enlace_virtual': (enlace or None) if modalidad == 'EN_LINEA' else None,
        'instructor': instructor,
        'estado': estado_evento(inicio, fin, h_ini, h_fin),
    }
    return clave, nombre, datos


def preparar_excel(ruta: str) -> VistaPreviaExcel:
    """Lee y valida todas las filas sin hacer INSERT ni UPDATE."""
    from openpyxl import load_workbook
    archivo = Path(ruta)
    if archivo.suffix.lower() != '.xlsx' or not archivo.is_file():
        raise ValueError('Selecciona un archivo de Excel con extensión .xlsx.')
    if archivo.stat().st_size > MAX_ARCHIVO:
        raise ValueError('El Excel supera el límite de 12 MB.')

    existentes_trab = {str(r['numero_ficha']) for r in db.fetchall(
        'SELECT numero_ficha FROM trabajadores')}
    existentes_eventos = {str(r['clave_evento']) for r in db.fetchall(
        'SELECT clave_evento FROM cursos WHERE clave_evento IS NOT NULL')}
    tipos = {}
    for r in db.fetchall('SELECT id, nombre FROM tipos_curso WHERE activo=1'):
        tipos[_normalizar(r['nombre'])] = r['id']
        tipos[str(r['id'])] = r['id']
    import datetime as _datetime
    anio_actual = _datetime.date.today().year
    vistos = {'Trabajadores':set(), 'Eventos':set()}
    filas = []
    libro = load_workbook(str(archivo), read_only=True, data_only=True)
    try:
        nombres = {'trabajadores':'Trabajadores', 'trabajador':'Trabajadores',
                   'eventos':'Eventos', 'evento':'Eventos',
                   'cursos':'Eventos', 'curso':'Eventos'}
        procesadas = 0
        for sheet in libro.worksheets:
            categoria = nombres.get(_normalizar(sheet.title))
            if not categoria:
                # Compatible también con archivos existentes de una sola hoja
                # ("Hoja1", por ejemplo), si tienen encabezados reconocibles.
                cabecera = next(sheet.iter_rows(min_row=1,max_row=1,values_only=True), ())
                etiquetas = {_normalizar(h) for h in cabecera if h is not None}
                if etiquetas.intersection(COLUMNAS['Trabajadores']['ficha']):
                    categoria = 'Trabajadores'
                elif etiquetas.intersection(COLUMNAS['Eventos']['clave']):
                    categoria = 'Eventos'
                else:
                    continue  # instrucciones u otras hojas no importables
            procesadas += 1
            # Resolver los alias en la hoja, sin tocar el libro original.
            columnas = _encabezados_para(sheet, categoria)
            obligatorio = 'ficha' if categoria == 'Trabajadores' else 'clave'
            if obligatorio not in columnas:
                raise ValueError(f'La hoja {sheet.title} no tiene columna "{obligatorio}" en la fila 1.')
            if sheet.max_row is not None and sheet.max_row > MAX_FILAS + 1:
                raise ValueError(f'La hoja {sheet.title} tiene más de {MAX_FILAS} filas de datos.')
            for i, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), 2):
                if i > MAX_FILAS + 1:
                    raise ValueError(f'La hoja {sheet.title} supera el máximo de {MAX_FILAS} filas.')
                if not any(v is not None and str(v).strip() for v in row):
                    continue
                try:
                    if categoria == 'Trabajadores':
                        clave, nombre, datos = _construir_trabajador(row, columnas)
                        existentes = existentes_trab
                    else:
                        clave, nombre, datos = _construir_evento(row, columnas, tipos, anio_actual)
                        existentes = existentes_eventos
                    if clave in existentes:
                        filas.append(FilaExcel(categoria,i,clave,nombre,'Existente',
                            'Ya registrado en MySQL. No se sobrescribe.'))
                    elif clave in vistos[categoria]:
                        filas.append(FilaExcel(categoria,i,clave,nombre,'Existente',
                            'Repetido dentro del mismo Excel. Se conserva la primera fila.'))
                    else:
                        filas.append(FilaExcel(categoria,i,clave,nombre,'Listo',
                            'Preparado para importar',datos))
                        vistos[categoria].add(clave)
                except (ValueError, TypeError) as exc:
                    clave_preview = _texto(_valor(row,columnas,obligatorio)) or '—'
                    nombre_preview = _texto(_valor(row,columnas,'nombre')) or PENDIENTE
                    filas.append(FilaExcel(categoria,i,clave_preview,nombre_preview,'Error',str(exc)))
        if not procesadas:
            raise ValueError('No se encontraron hojas Trabajadores o Eventos. Utiliza la plantilla.')
    finally:
        libro.close()
    return VistaPreviaExcel(str(archivo), filas)


def _encabezados_para(hoja, categoria):
    cabecera = next(hoja.iter_rows(min_row=1, max_row=1, values_only=True), ())
    originales = {_normalizar(valor): n for n, valor in enumerate(cabecera) if valor is not None}
    campos = {}
    for destino, alias in COLUMNAS[categoria].items():
        for opcion in alias:
            if opcion in originales:
                campos[destino] = originales[opcion]
                break
    return campos


def importar_previsualizados(vista: VistaPreviaExcel, rol: str) -> dict:
    """Inserta sólo filas 'Listo', en una transacción; no hace UPDATE ni DELETE.

    El caller debe exigir que se revise de nuevo el archivo antes de confirmar:
    de esa forma, no se importan datos distintos a la vista previa.
    """
    if not tiene_permiso(rol, 'captura'):
        raise PermissionError('Solo Administrador y Capturista pueden importar Excel.')
    pendientes = [f for f in vista.filas if f.estado == 'Listo']
    resultado = {'trabajadores':0, 'eventos':0, 'duplicados':0}
    if not pendientes:
        return resultado
    with db.connection() as conn:
        cursor = conn.cursor()
        try:
            for f in pendientes:
                cursor.execute('SAVEPOINT sp_fila_excel')
                try:
                    if f.hoja == 'Trabajadores':
                        d=f.datos
                        cursor.execute('''INSERT INTO trabajadores
                            (numero_ficha,nombre_completo,puesto,departamento,activo)
                            VALUES(%s,%s,%s,%s,%s)''', (
                            d['numero_ficha'],d['nombre_completo'],d['puesto'],d['departamento'],d['activo']))
                        resultado['trabajadores'] += 1
                    else:
                        d=f.datos
                        cursor.execute('''INSERT INTO cursos
                            (clave_evento,nombre,tipo_curso_id,modalidad,clasificacion_evento,
                             fecha_inicio,fecha_fin,hora_inicio,hora_fin,duracion_horas,
                             lugar,enlace_virtual,instructor,estado)
                            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''', (
                            d['clave_evento'],d['nombre'],d['tipo_curso_id'],d['modalidad'],
                            d['clasificacion_evento'],d['fecha_inicio'],d['fecha_fin'],
                            d['hora_inicio'],d['hora_fin'],d['duracion_horas'],
                            d['lugar'],d['enlace_virtual'],d['instructor'],d['estado']))
                        resultado['eventos'] += 1
                except Exception as exc:
                    # Carrera entre vista previa y confirmación: el UNIQUE de
                    # MySQL es la protección final contra duplicados.
                    if getattr(exc, 'errno', None) == 1062:
                        cursor.execute('ROLLBACK TO SAVEPOINT sp_fila_excel')
                        resultado['duplicados'] += 1
                        continue
                    raise
            conn.commit()
        except Exception:
            conn.rollback()  # No dejar una importación a medias por error SQL.
            raise
        finally:
            cursor.close()
    return resultado

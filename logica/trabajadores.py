"""Operaciones de trabajadores: alta, consulta, edición y baja lógica.

Los widgets referenciados aquí están definidos en ui/main.ui.
Las consultas SQL se ejecutan mediante database/conexion.py.
"""
from PySide6.QtWidgets import QMessageBox
from database import conexion as db


class TrabajadoresMixin:
    def nuevo_trabajador(self, preguntar=True):
        if preguntar and not self._confirmar_descartar('trabajador'):
            return
        self.trabajador_id = None
        for campo in ("txtFicha", "txtNombre", "txtPuesto", "txtDepartamento"):
            self._w(campo).clear()
        self._w("txtFicha").setFocus()
        self._guardar_firma_formulario('trabajador')

    def cargar_trabajadores(self):
        busqueda = f"%{self._w('txtBuscarTrabajador').text().strip()}%"
        datos = db.fetchall("""
            SELECT id, numero_ficha, nombre_completo, puesto, departamento, activo
            FROM trabajadores
            WHERE numero_ficha LIKE %s OR nombre_completo LIKE %s
              OR puesto LIKE %s OR departamento LIKE %s
            ORDER BY id DESC LIMIT 500
        """, (busqueda,)*4)
        self._cargar_tabla("tablaTrabajadores", [
            (r["id"], r["numero_ficha"], r["nombre_completo"], r["puesto"], r["departamento"],
             "Activo" if r["activo"] else "Inactivo") for r in datos
        ])

    def editar_trabajador_seleccionado(self):
        trab_id = self._seleccionado("tablaTrabajadores")
        if trab_id is None:
            return
        rows = db.fetchall("""SELECT id, numero_ficha, nombre_completo, puesto, departamento
                              FROM trabajadores WHERE id = %s""", (trab_id,))
        if rows:
            if trab_id != self.trabajador_id and not self._confirmar_descartar('trabajador'):
                self._restaurar_seleccion_tabla('tablaTrabajadores',self.trabajador_id)
                return
            r = rows[0]
            self.trabajador_id = r["id"]
            for campo, valor in (("txtFicha", r["numero_ficha"]), ("txtNombre", r["nombre_completo"]),
                                 ("txtPuesto", r["puesto"]), ("txtDepartamento", r["departamento"])):
                self._w(campo).setText(valor)
            self._guardar_firma_formulario('trabajador')

    def guardar_trabajador(self):
        if not self._requiere("captura"): return
        if (getattr(self, '_modo_vista_trabajador', None) == 'modificar'
                and self.trabajador_id is None):
            QMessageBox.information(self.ui, 'Selecciona un trabajador',
                                    'Busca y selecciona un trabajador existente antes de guardar cambios.')
            return
        datos = tuple(self._w(c).text().strip() for c in
                      ("txtFicha", "txtNombre", "txtPuesto", "txtDepartamento"))
        if not all(datos):
            QMessageBox.information(self.ui, "Datos incompletos", "Completa la ficha, nombre, puesto y departamento.")
            return
        # La ficha debe ser unica, sin importar que el trabajador este inactivo.
        # Se permite conservar la misma ficha al editar el propio registro.
        ficha=datos[0]
        repetida=db.fetchall('''SELECT id FROM trabajadores
            WHERE numero_ficha=%s AND id<>%s LIMIT 1''',
            (ficha, self.trabajador_id or 0))
        if repetida:
            raise ValueError(
                f'La ficha {ficha} ya esta registrada. Selecciona otra ficha.')
        if self.trabajador_id is None:
            db.execute("""INSERT INTO trabajadores (numero_ficha, nombre_completo, puesto, departamento)
                          VALUES (%s, %s, %s, %s)""", datos)
        else:
            db.execute("""UPDATE trabajadores SET numero_ficha=%s, nombre_completo=%s, puesto=%s,
                          departamento=%s WHERE id=%s""", datos + (self.trabajador_id,))
        modo = getattr(self, '_modo_vista_trabajador', None)
        self.actualizar_todo()
        if modo == 'modificar':
            # Mantener el perfil encontrado tras guardar (incluido cambio de ficha).
            self._w('txtBuscarTrabajador').setText(ficha)
            from logica.navegacion_trabajadores import _buscar_directo_modificar
            _buscar_directo_modificar(self)
        else:
            self.nuevo_trabajador(preguntar=False)
        QMessageBox.information(self.ui, "Guardado", "Trabajador guardado correctamente.")

    def cambiar_estado_trabajador(self, activo):
        if not self._requiere("captura"): return
        modo = getattr(self, '_modo_vista_trabajador', None)
        # Modificar ya no muestra la tabla: usar el registro buscado por ficha.
        trab_id = self.trabajador_id if modo == 'modificar' else self._seleccionado('tablaTrabajadores')
        if trab_id is None:
            QMessageBox.information(self.ui, "Busca un trabajador", "Primero busca al trabajador por su ficha o nombre.")
            return
        accion = "reactivar" if activo else "desactivar"
        if QMessageBox.question(self.ui, "Confirmar", f"¿Deseas {accion} este trabajador?") != QMessageBox.Yes:
            return
        db.execute("UPDATE trabajadores SET activo=%s WHERE id=%s", (activo, trab_id))
        self.actualizar_todo()
        if modo == 'modificar':
            from logica.navegacion_trabajadores import _buscar_directo_modificar
            _buscar_directo_modificar(self)


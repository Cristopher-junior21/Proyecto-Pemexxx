"""Controlador visual del módulo Importar Excel (sin alterar los demás formularios)."""
from pathlib import Path
from hashlib import sha256
import shutil

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHeaderView,
                              QMessageBox, QTableWidgetItem)

from logica.importacion_excel import preparar_excel, importar_previsualizados
from logica.reglas import tiene_permiso


class ImportacionExcelMixin:
    def _configurar_importacion_excel(self):
        self._ruta_excel_importar = ''
        self._plan_importacion = None
        self._huella_excel_importar = None
        tabla = self._w('tablaImportacionExcel')
        tabla.setColumnCount(6)
        tabla.setHorizontalHeaderLabels(['Hoja', 'Fila', 'Ficha / Clave', 'Nombre', 'Estado', 'Observación'])
        tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        tabla.setAlternatingRowColors(True)
        tabla.setShowGrid(False)
        tabla.verticalHeader().hide()
        tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        tabla.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        tabla.horizontalHeader().setSectionResizeMode(3, QHeaderView.Interactive)
        tabla.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        tabla.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        tabla.setColumnWidth(3, 250)
        self._w('btnImportarConfirmar').setEnabled(False)
        for nombre,accion in (
            ('btnImportarElegirExcel', self._elegir_excel),
            ('btnImportarPlantilla', self._guardar_plantilla_excel),
            ('btnImportarRevisar', self._revisar_excel),
            ('btnImportarConfirmar', self._confirmar_importacion_excel),
        ):
            self._w(nombre).clicked.connect(lambda checked=False, fn=accion: self._safe(fn))

    @staticmethod
    def _huella_archivo(ruta):
        h=sha256()
        with open(ruta,'rb') as archivo:
            for pedazo in iter(lambda: archivo.read(1024*1024), b''):
                h.update(pedazo)
        return h.hexdigest()

    def _elegir_excel(self):
        if not self._requiere('captura'):
            return
        ruta,_=QFileDialog.getOpenFileName(self.ui, 'Selecciona el archivo Excel', '',
                                          'Libro de Excel (*.xlsx)')
        if not ruta:return
        self._ruta_excel_importar=ruta
        self._revisar_excel()

    def _guardar_plantilla_excel(self):
        if not self._requiere('captura'):
            return
        origen=Path(__file__).resolve().parent.parent/'plantillas'/'Plantilla_Importacion_Cangrejera.xlsx'
        if not origen.is_file():
            raise FileNotFoundError('No se encontró la plantilla de Excel en la carpeta plantillas.')
        destino,_=QFileDialog.getSaveFileName(self.ui,'Guardar plantilla de importación',
            str(Path.home()/origen.name), 'Libro de Excel (*.xlsx)')
        if not destino:return
        if not destino.lower().endswith('.xlsx'):destino+='.xlsx'
        if Path(destino).resolve()==origen.resolve():
            raise ValueError('Selecciona otra ubicación para no sobrescribir la plantilla del sistema.')
        shutil.copy2(origen,destino)
        QMessageBox.information(self.ui,'Plantilla guardada',
            'Plantilla lista para llenar. Contiene las hojas Trabajadores y Eventos.')

    def _revisar_excel(self):
        if not self._requiere('captura'):
            return
        self._plan_importacion=None
        self._huella_excel_importar=None
        self._w('btnImportarConfirmar').setEnabled(False)
        if not self._ruta_excel_importar:
            raise ValueError('Primero selecciona un Excel para revisarlo.')
        vista=preparar_excel(self._ruta_excel_importar)
        self._huella_excel_importar=self._huella_archivo(self._ruta_excel_importar)
        self._plan_importacion=vista
        self._w('lblImportarRuta').setText(f'Archivo: {Path(vista.ruta).name}')
        self._w('lblImportarRuta').setToolTip(vista.ruta)
        self._w('lblImportarResumen').setText(
            f'Listos: {vista.listos}  ·  Ya existentes: {vista.existentes}  ·  Con errores: {vista.errores}')
        tabla=self._w('tablaImportacionExcel')
        tabla.setSortingEnabled(False)
        tabla.setRowCount(len(vista.filas))
        estados={'Listo':'#E6F2E9', 'Existente':'#FFF5DC', 'Error':'#FFE6E6'}
        for n,fila in enumerate(vista.filas):
            for col,valor in enumerate((fila.hoja,str(fila.fila),fila.clave,fila.nombre,
                                        fila.estado,fila.detalle)):
                item=QTableWidgetItem(str(valor))
                if col==1:
                    item.setTextAlignment(Qt.AlignCenter)
                if col==4:
                    item.setBackground(QColor(estados.get(fila.estado,'#FFFFFF')))
                if col==5:
                    item.setToolTip(fila.detalle)
                tabla.setItem(n,col,item)
        tabla.setSortingEnabled(True)
        self._w('btnImportarConfirmar').setEnabled(vista.listos>0)

    def _confirmar_importacion_excel(self):
        if not self._requiere('captura'):
            return
        vista=self._plan_importacion
        if vista is None or vista.listos<=0:
            raise ValueError('Primero revisa un archivo con registros listos para importar.')
        # Rechaza archivos modificados después de generar la vista previa.
        if self._huella_excel_importar != self._huella_archivo(vista.ruta):
            self._plan_importacion=None
            self._w('btnImportarConfirmar').setEnabled(False)
            raise ValueError('El Excel cambió después de revisarlo. Pulsa «Revisar datos» otra vez.')
        respuesta=QMessageBox.question(self.ui, 'Confirmar importación',
            f'¿Deseas insertar {vista.listos} registros nuevos en MySQL?\n\n'
            f'Existentes: {vista.existentes} (se omiten).\n'
            f'Con errores: {vista.errores} (se omiten).\n\n'
            'No se modificará ningún registro anterior.',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if respuesta!=QMessageBox.Yes:return
        self._w('btnImportarConfirmar').setEnabled(False)
        try:
            resumen=importar_previsualizados(vista,self.usuario['rol'])
        finally:
            self._plan_importacion=None
        self._w('lblImportarResumen').setText(
            f'Importados: {resumen["trabajadores"]} trabajadores y '
            f'{resumen["eventos"]} eventos. '
            f'Duplicados de último momento: {resumen["duplicados"]}.')
        self._safe(self.actualizar_todo)
        QMessageBox.information(self.ui,'Importación finalizada',
            f'Trabajadores nuevos: {resumen["trabajadores"]}\n'
            f'Eventos nuevos: {resumen["eventos"]}\n'
            f'Duplicados omitidos: {resumen["duplicados"]}\n\n'
            'Las filas incorrectas o existentes no se importaron.')

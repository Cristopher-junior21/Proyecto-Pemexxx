"""Controlador del panel: componentes editables en ui/main.ui."""
from datetime import date, timedelta
from html import escape
import re
from pathlib import Path
import mysql.connector
from PySide6.QtCore import (QFile, QObject, Qt, QTimer, QEvent, QSize, QPoint,
                             QPropertyAnimation, QAbstractAnimation, QDate)
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QMessageBox,
                              QTableWidgetItem, QLineEdit, QLabel, QComboBox,
                              QListView, QStyleFactory, QStyledItemDelegate,
                              QGraphicsDropShadowEffect)
from database import conexion as db
from logica.reglas import (tiene_permiso, validar_clave_evento,
                          validar_duracion, calcular_horas_programadas)
from logica.identidad_visual import aplicar_marca
from PySide6.QtGui import QPixmap, QColor, QPalette, QIcon
from logica.trabajadores import TrabajadoresMixin
from logica.cursos import CursosMixin
from logica.inscripciones import InscripcionesMixin
from logica.cedulas import CedulasMixin
from logica.reportes import ReportesMixin
from logica.usuarios import UsuariosMixin
from logica.tablas_ui import instalar_ajustador, reajustar_tabla, CONFIGURACION

BASE_DIR=Path(__file__).resolve().parent.parent
PAGINAS=(
 ('Inicio','Panel de control','Resumen de la gestión de capacitación'),
 ('Trabajadores','Trabajadores','Registro y consulta de personal'),
 ('Cursos','Eventos','Programación de eventos de capacitación'),
 ('Inscripciones','Inscripciones','Participantes y asignación a eventos'),
 ('Cedulas','Cédulas','Registro de información del trabajador'),
 ('Reportes','Reportes','Filtros, visualizaciones y exportación'),
 ('Usuarios','Usuarios','Administración de cuentas y respaldos'),
)




class _ElementoDesplegable(QStyledItemDelegate):
    """Altura uniforme y legible para cada opcion de las listas desplegables."""

    def sizeHint(self, opcion, indice):
        tamano = super().sizeHint(opcion, indice)
        tamano.setHeight(max(34, tamano.height()))
        return tamano

class _ReboteTarjeta(QObject):
    """Rebote breve al entrar y sombra elevada mientras el cursor siga encima.

    No cambia el layout ni los datos. Termina siempre en la posición original.
    """
    def __init__(self, tarjeta, sombra):
        super().__init__(tarjeta)
        self.tarjeta = tarjeta
        self.sombra = sombra
        self.activa = False
        self.animacion = None
        tarjeta.installEventFilter(self)
        for hijo in tarjeta.findChildren(QLabel):
            hijo.installEventFilter(self)

    def eventFilter(self, objeto, evento):
        if evento.type() == QEvent.Enter and not self.activa:
            self.activa = True
            self._rebotar()
            self.sombra.setBlurRadius(29)
            self.sombra.setOffset(0, 12)
        elif evento.type() == QEvent.Leave and objeto is self.tarjeta:
            self.activa = False
            self.sombra.setBlurRadius(21)
            self.sombra.setOffset(0, 7)
        return False

    def _rebotar(self):
        if self.animacion is not None and self.animacion.state() == QAbstractAnimation.Running:
            return
        base = self.tarjeta.pos()
        animacion = QPropertyAnimation(self.tarjeta, b'pos', self.tarjeta)
        animacion.setDuration(430)
        animacion.setStartValue(base)
        animacion.setKeyValueAt(0.24, base + QPoint(0, -7))
        animacion.setKeyValueAt(0.51, base + QPoint(0, 3))
        animacion.setKeyValueAt(0.75, base + QPoint(0, -2))
        animacion.setEndValue(base)
        self.animacion = animacion
        animacion.start()


class ProtegerCierrePrincipal(QObject):
    """Pide confirmación al cerrar si quedan formularios incompletos."""
    def __init__(self,controlador):
        super().__init__(controlador.ui)
        self.controlador=controlador

    def eventFilter(self,obj,event):
        if event.type()==QEvent.Close:
            for tipo in ('trabajador','evento','inscripcion','usuario'):
                if not self.controlador._confirmar_descartar(tipo):
                    event.ignore()
                    return True
        return super().eventFilter(obj,event)


class SistemaCapacitacion(TrabajadoresMixin,CursosMixin,InscripcionesMixin,
                          CedulasMixin,ReportesMixin,UsuariosMixin):
    def __init__(self,usuario):
        self.usuario=usuario
        if usuario['rol'] not in ('ADMIN','CAPTURA','CONSULTA'):
            raise PermissionError('El usuario no tiene un rol válido.')
        self.anio=date.today().year
        ruta=QFile(str(BASE_DIR/'ui'/'main.ui'))
        if not ruta.open(QFile.ReadOnly):raise FileNotFoundError('No se encontró ui/main.ui')
        self.ui=QUiLoader().load(ruta);ruta.close()
        if self.ui is None:raise RuntimeError('No se pudo cargar ui/main.ui')
        self.ui.setStyleSheet((BASE_DIR/'ui'/'style.qss').read_text(encoding='utf-8'))
        aplicar_marca(self.ui, 'principal')
        self._configurar_marca_inicio()
        self.trabajador_id=None;self.curso_id=None
        self._firmas={}
        self._ultima_pagina=0
        self._ultimo_anio_real=self.anio
        self._salir_para_login=False
        self._preparar_tablas()
        self._preparar_anios()
        self._configurar_eventos()
        self._preparar_flujo_eventos()
        self._preparar_navegacion()
        self._safe(self.preparar_reportes)
        self._configurar_desplegables()
        self._aplicar_sombras_panel()
        self._aplicar_permisos()
        if self.usuario['rol']=='ADMIN':self.cargar_roles()
        self._guardar_firma_formulario('usuario')
        self._guardar_firma_formulario('inscripcion')
        self.nuevo_trabajador(preguntar=False);self.nuevo_curso(preguntar=False)
        self._pagina_cambiada(0)
        self._temporizador=QTimer(self.ui)
        self._temporizador.setInterval(60_000)
        self._temporizador.timeout.connect(lambda:self._safe(self._actualizacion_periodica))
        self._temporizador.start()
        self._proteccion_cierre=ProtegerCierrePrincipal(self)
        self.ui.installEventFilter(self._proteccion_cierre)



    def _configurar_desplegables(self):
        """Evita desplegables blancos o con texto invisible en Windows.

        La vista QListView y el estilo Fusion evitan que Windows dibuje una
        lista nativa sin respetar los colores de Qt Style Sheets. Esto es
        solo presentacion: no cambia opciones ni señales de los modulos.
        """
        self._estilo_listas = QStyleFactory.create('Fusion')
        if self._estilo_listas is not None:
            self._estilo_listas.setParent(self.ui)
        self._delegados_listas = []
        for combo in self.ui.findChildren(QComboBox):
            combo.setMaxVisibleItems(7)
            if self._estilo_listas is not None:
                combo.setStyle(self._estilo_listas)
            lista = QListView(combo)
            lista.setObjectName('vistaLista_' + combo.objectName())
            lista.setUniformItemSizes(True)
            lista.setVerticalScrollMode(QAbstractItemView.ScrollPerItem)
            lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            combo.setView(lista)
            delegado = _ElementoDesplegable(lista)
            lista.setItemDelegate(delegado)
            self._delegados_listas.append(delegado)
            pal = lista.palette()
            for grupo in (QPalette.Active, QPalette.Inactive):
                pal.setColor(grupo, QPalette.Base, QColor('#FFFFFF'))
                pal.setColor(grupo, QPalette.Text, QColor('#163E38'))
                pal.setColor(grupo, QPalette.Highlight, QColor('#DCEAE1'))
                pal.setColor(grupo, QPalette.HighlightedText, QColor('#0E4A45'))
            lista.setPalette(pal)
            lista.viewport().setPalette(pal)
            lista.setStyleSheet('''
                QListView {
                    background-color: #FFFFFF;
                    color: #163E38;
                    border: 1px solid #B7CDC0;
                    outline: 0;
                }
                QListView::item {
                    color: #163E38;
                    background-color: #FFFFFF;
                    padding: 6px 9px;
                }
                QListView::item:selected, QListView::item:hover {
                    background-color: #DCEAE1;
                    color: #0E4A45;
                }
            ''')

    def _aplicar_sombras_panel(self):
        """Sombra suave hacia abajo en las tres tarjetas del Inicio."""
        for nombre in ('cardCursos', 'cardInscripciones', 'cardBajas'):
            tarjeta = self._w(nombre)
            sombra = QGraphicsDropShadowEffect(tarjeta)
            sombra.setBlurRadius(21)
            sombra.setColor(QColor(0, 44, 39, 69))
            sombra.setOffset(0, 7)
            tarjeta.setGraphicsEffect(sombra)
            # Mantener referencia Python para que Qt no destruya el filtro al salir.
            if not hasattr(self, '_animaciones_tarjetas'):
                self._animaciones_tarjetas = []
            self._animaciones_tarjetas.append(_ReboteTarjeta(tarjeta, sombra))

    def _configurar_marca_inicio(self):
        """Muestra el perfil real de la sesión; no inventa fichas."""
        logo = QPixmap(str(BASE_DIR / 'assets' / 'pemex-menu-contraste.png'))
        if not logo.isNull():
            et = self._w('brandInitial')
            et.setAlignment(Qt.AlignCenter)
            et.setPixmap(logo.scaled(178, 102, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        # Figura original del usuario, con el cuerpo recortado al borde inferior del banner.
        figura = QPixmap(str(BASE_DIR / 'assets' / 'persona_capacitacion_banner.png'))
        if not figura.isNull():
            ilustracion = self._w('lblIlustracionTrabajador')
            ilustracion.setAlignment(Qt.AlignRight | Qt.AlignBottom)
            ilustracion.setPixmap(figura)
            ilustracion.setFixedSize(240, 182)
        # Acción de salida fijada al pie de la barra lateral, con icono propio.
        salir = self._w('btnCerrarSesion')
        icono = QIcon(str(BASE_DIR / 'assets' / 'icono_cerrar_sesion.png'))
        if not icono.isNull():
            salir.setIcon(icono)
            salir.setIconSize(QSize(22, 22))
        salir.setLayoutDirection(Qt.RightToLeft)  # icono al lado derecho
        salir.setToolTip('Cerrar la sesión y volver al inicio de sesión')
        avatar = QPixmap(str(BASE_DIR / 'assets' / 'avatar_usuario.png'))
        if not avatar.isNull():
            et = self._w('lblAvatarUsuario')
            et.setAlignment(Qt.AlignCenter)
            et.setPixmap(avatar.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        ficha = self.usuario.get('ficha_usuario')
        login = str(self.usuario.get('nombre_usuario') or '')
        if not ficha and re.fullmatch(r'F-\d{5}', login):
            ficha = login
        if not ficha:
            # Compatible con versiones de la BD que todavía no tienen ficha_usuario.
            cols = db.fetchall("""SELECT COLUMN_NAME FROM information_schema.COLUMNS
                 WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='usuarios'
                   AND COLUMN_NAME='ficha_usuario'""")
            if cols:
                datos = db.fetchall('SELECT ficha_usuario FROM usuarios WHERE id=%s',
                                    (self.usuario['id'],))
                if datos:
                    ficha = datos[0]['ficha_usuario']
        roles = {'ADMIN': 'Administrador', 'CAPTURA': 'Capturista',
                 'CONSULTA': 'Consulta'}
        rol = roles.get(self.usuario['rol'], self.usuario['rol'])
        self._w('lblUsuarioSesion').setText(f'{rol} · {ficha or "Ficha pendiente"}')

    def _cerrar_sesion(self):
        """Solicita el cierre; main.py vuelve a mostrar el diálogo de acceso."""
        if QMessageBox.question(self.ui, 'Cerrar sesión',
                '¿Deseas cerrar la sesión actual?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._salir_para_login = True
        self.ui.close()
        # El filtro de cierre puede rechazar la operación por cambios sin guardar.
        if self.ui.isVisible():
            self._salir_para_login = False

    def _w(self,nombre):
        w=self.ui.findChild(QObject,nombre)
        if w is None:raise RuntimeError(f'Falta {nombre} en ui/main.ui')
        return w

    def _valores_formulario(self, tipo):
        """Firma de datos editables, sin depender de señales ni del orden de widgets."""
        nombres = (
          ('txtFicha','txtNombre','txtPuesto','txtDepartamento') if tipo=='trabajador'
          else ('txtUsuarioNombre','txtUsuarioLogin','txtUsuarioClave','cmbUsuarioRol') if tipo=='usuario'
          else ('cmbTrabajador','cmbCurso') if tipo=='inscripcion'
          else ('txtClaveEvento','txtCursoNombre','cmbCursoTipo','cmbCursoModalidad',
                'cmbClasificacionEvento','fechaCursoInicio','fechaCursoFin',
                'horaCursoInicio','horaCursoFin','txtDuracionHoras','txtCursoLugar',
                'txtCursoEnlaceVirtual','txtCursoInstructor')
        )
        resultado=[]
        for nombre in nombres:
            w=self._w(nombre)
            if hasattr(w,'text'):v=w.text()
            elif hasattr(w,'currentData'):v=w.currentData()
            elif hasattr(w,'date'):v=w.date().toString('yyyy-MM-dd')
            elif hasattr(w,'time'):v=w.time().toString('HH:mm')
            else:v=None
            resultado.append((nombre,str(v)))
        return tuple(resultado)

    def _guardar_firma_formulario(self,tipo):
        self._firmas[tipo]=self._valores_formulario(tipo)

    def _confirmar_descartar(self,tipo):
        anterior=self._firmas.get(tipo)
        if anterior is None or anterior==self._valores_formulario(tipo):
            return True
        titulo={'trabajador':'trabajador','evento':'evento','usuario':'usuario','inscripcion':'inscripción'}.get(tipo,tipo)
        return QMessageBox.question(
            self.ui,'Cambios sin guardar',
            f'Hay datos del {titulo} sin guardar. ¿Descartarlos y continuar?',
            QMessageBox.Yes | QMessageBox.No,QMessageBox.No)==QMessageBox.Yes

    def _descartar_cambios_pagina(self,indice):
        tipo={1:'trabajador',2:'evento',3:'inscripcion',6:'usuario'}.get(indice)
        if tipo and not self._confirmar_descartar(tipo):return False
        if tipo=='trabajador':self.nuevo_trabajador(preguntar=False)
        if tipo=='evento':self.nuevo_curso(preguntar=False)
        if tipo=='usuario':
            for nombre in ('txtUsuarioNombre','txtUsuarioLogin','txtUsuarioClave'):
                self._w(nombre).clear()
            self._guardar_firma_formulario('usuario')
        if tipo=='inscripcion':
            self._w('cmbTrabajador').setCurrentIndex(0)
            self._w('cmbCurso').setCurrentIndex(0)
            self._guardar_firma_formulario('inscripcion')
        return True

    def _restaurar_seleccion_tabla(self,nombre,identificador):
        tabla=self._w(nombre)
        tabla.blockSignals(True)
        try:
            if identificador is None:
                tabla.clearSelection()
                tabla.setCurrentCell(-1,-1)
            else:
                for fila in range(tabla.rowCount()):
                    it=tabla.item(fila,0)
                    if it is not None and it.text()==str(identificador):
                        tabla.selectRow(fila)
                        break
        finally:tabla.blockSignals(False)

    def _sincronizar_estados(self):
        """Actualización en BD al abrir/refrescar; requiere servidor en hora local correcta."""
        db.execute("""UPDATE cursos SET estado=CASE
            WHEN NOW() < TIMESTAMP(fecha_inicio,COALESCE(hora_inicio,'00:00:00'))
              THEN 'PROGRAMADO'
            WHEN NOW() >= TIMESTAMP(fecha_fin,COALESCE(hora_fin,'23:59:59'))
              THEN 'FINALIZADO'
            ELSE 'EN_CURSO' END
            WHERE estado<>'CANCELADO' AND estado<>CASE
            WHEN NOW() < TIMESTAMP(fecha_inicio,COALESCE(hora_inicio,'00:00:00'))
              THEN 'PROGRAMADO'
            WHEN NOW() >= TIMESTAMP(fecha_fin,COALESCE(hora_fin,'23:59:59'))
              THEN 'FINALIZADO'
            ELSE 'EN_CURSO' END""")

    def _requiere(self,operacion):
        if tiene_permiso(self.usuario['rol'],operacion):return True
        QMessageBox.warning(self.ui,'Permiso denegado','Tu perfil no tiene permiso para esta operación.')
        return False

    def _safe(self,fn):
        try:return fn()
        except ValueError as exc:
            QMessageBox.warning(self.ui,'Revisa los datos',str(exc))
        except mysql.connector.Error as exc:
            cod=exc.errno
            mensaje={1045:'Credenciales MySQL incorrectas. Revisa .env.',
                     1049:'La base de datos no existe.',
                     1062:'La clave o ficha ya existe. Usa un identificador diferente.',
                     1452:'Uno de los elementos seleccionados ya no existe.',
                     3819:'El valor no cumple una restricción de la base de datos.',
                     2003:'No se pudo conectar al servidor MySQL.',
                     2005:'Servidor MySQL desconocido.'}.get(cod,
                       f'No se pudo realizar la operación. MySQL {cod}: {exc.msg}')
            QMessageBox.warning(self.ui,'Error en la base de datos',mensaje)
        except (OSError,ImportError,RuntimeError) as exc:
            QMessageBox.critical(self.ui,'Error de ejecución',str(exc))
        except Exception as exc:
            QMessageBox.critical(self.ui,'Error inesperado',str(exc))

    def _tabla(self,nombre,encabezados,oculta_id=True):
        t=self._w(nombre)
        t.setColumnCount(len(encabezados));t.setHorizontalHeaderLabels(encabezados)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setAlternatingRowColors(True);t.setShowGrid(False)
        t.verticalHeader().setVisible(False)
        t.horizontalHeader().setStretchLastSection(False)
        t.setColumnHidden(0,oculta_id)
        instalar_ajustador(t,nombre)

    def _preparar_tablas(self):
        self._tabla('tablaTrabajadores',['ID','Ficha','Nombre','Puesto','Departamento','Estado'])
        self._tabla('tablaCursos',['ID','Clave','Evento','Tipo','Clasificación','Modalidad',
                    'Inicio','Fin','Horas','Instructor','Estado'])
        self._tabla('tablaInscripciones',['ID','Ficha','Trabajador','Evento','Registro','Estado'])
        self._tabla('tablaReportes',['ID','Clave','Evento','Tipo','Modalidad','Clasificación',
                    'Inicio','Estado','Inscritos'])
        self._tabla('tablaUsuarios',['ID','Nombre','Usuario','Rol','Estado'])
        CONFIGURACION['tablaProximosCursos']={0:(12,100),1:(36,240),2:(18,130),3:(18,130),4:(16,120)}
        self._tabla('tablaProximosCursos',['ID','Nombre del evento','Fecha de inicio','Fecha término','Modalidad'],oculta_id=False)

    def _cargar_tabla(self,nombre,filas,oculta_id=True):
        t=self._w(nombre);t.blockSignals(True)
        try:
            t.setRowCount(len(filas))
            for i,fila in enumerate(filas):
                for j,v in enumerate(fila):
                    q=QTableWidgetItem('' if v is None else str(v))
                    q.setFlags(q.flags() & ~Qt.ItemIsEditable)
                    t.setItem(i,j,q)
            t.setColumnHidden(0,oculta_id)
            reajustar_tabla(t)
        finally:t.blockSignals(False)

    def _seleccionado(self,nombre):
        t=self._w(nombre);row=t.currentRow()
        if row<0 or t.item(row,0) is None:return None
        return int(t.item(row,0).text())

    def _preparar_anios(self):
        rows=db.fetchall('SELECT DISTINCT YEAR(fecha_inicio) AS anio FROM cursos ORDER BY anio')
        actual=date.today().year
        anios=sorted(set(range(actual-10,actual+1)) |
            {int(r['anio']) for r in rows if r['anio'] and int(r['anio'])<=actual})
        for nombre in ('cmbAnioActivo','cmbAnioInicio','cmbReporteAnio'):
            cb=self._w(nombre)
            cb.blockSignals(True)
            try:
                cb.clear()
                for yr in anios: cb.addItem(str(yr),yr)
                cb.setCurrentIndex(cb.findData(self.anio))
            finally: cb.blockSignals(False)
        if not getattr(self,'_anios_conectados',False):
            self._w('cmbAnioActivo').currentIndexChanged.connect(self._cambio_anio)
            self._w('cmbAnioInicio').currentIndexChanged.connect(self._cambio_anio_inicio)
            self._anios_conectados=True

    def _cambio_anio_inicio(self,_=None):
        seleccionado=self._w('cmbAnioInicio').currentData()
        if seleccionado is None: return
        cb=self._w('cmbAnioActivo')
        i=cb.findData(seleccionado)
        if i>=0: cb.setCurrentIndex(i)
        self._sincronizar_selector_inicio()

    def _sincronizar_selector_inicio(self):
        cb=self._w('cmbAnioInicio')
        cb.blockSignals(True)
        try:cb.setCurrentIndex(cb.findData(self.anio))
        finally:cb.blockSignals(False)

    def _cambio_anio(self,_=None):
        selected=self._w('cmbAnioActivo').currentData()
        if selected is None:return
        if selected > date.today().year:
            QMessageBox.warning(self.ui,'Año no disponible','No se puede consultar un año que aún no ha comenzado.')
            cb=self._w('cmbAnioActivo');cb.blockSignals(True)
            cb.setCurrentIndex(cb.findData(self.anio));cb.blockSignals(False)
            return
        if selected!=self.anio and not self._confirmar_descartar('evento'):
            cb=self._w('cmbAnioActivo');cb.blockSignals(True)
            cb.setCurrentIndex(cb.findData(self.anio));cb.blockSignals(False)
            return
        self.anio=selected
        self.ui.setWindowTitle(f'Sistema de Capacitación Cangrejera — {self.anio}')
        self._w('lblTituloAnio').setText(f'Sistema de Capacitación Cangrejera — {self.anio}')
        self._w('cmbReporteAnio').setCurrentIndex(max(0,self._w('cmbReporteAnio').findData(self.anio)))
        self._limitar_calendarios_eventos()
        self.nuevo_curso(preguntar=False)
        self._mostrar_flujo_eventos('inicio')
        self._w('lblEncabezado').setText(f'{PAGINAS[self._w("tabsPrincipal").currentIndex()][1]} · {self.anio}')
        self._sincronizar_selector_inicio()
        self._safe(self.actualizar_todo)

    def _preparar_navegacion(self):
        tab=self._w('tabsPrincipal');tab.tabBar().hide()
        self.ui.statusBar().hide()
        # El nombre del módulo ya aparece en el encabezado común.
        for titulo in ('titleTrabajadores','titleCursos','titleInscripciones',
                       'titleCedulas','titleReportes','titleUsuarios'):
            self._w(titulo).hide()
        self._actualizar_fecha_actual()
        for i,(nombre,_,_) in enumerate(PAGINAS):
            boton=self._w('btnNav'+nombre)
            boton.setProperty('nav',True)
            boton.style().unpolish(boton);boton.style().polish(boton)
            boton.clicked.connect(lambda checked=False,j=i:tab.setCurrentIndex(j))
        tab.currentChanged.connect(self._pagina_cambiada)
        self._w('btnRefrescarPanel').clicked.connect(lambda:self._safe(self.actualizar_todo))
        self._w('btnRefrescarPanelHome').clicked.connect(lambda:self._safe(self._refrescar_panel_inicio))
        self._w('btnCerrarSesion').clicked.connect(self._cerrar_sesion)
        self._w('lblTituloAnio').setText(f'Sistema de Capacitación Cangrejera — {self.anio}')
        self.ui.setWindowTitle(f'Sistema de Capacitación Cangrejera — {self.anio}')

    def _pagina_cambiada(self,indice):
        if not (0<=indice<len(PAGINAS)):return
        anterior=self._ultima_pagina
        if indice!=anterior and not self._descartar_cambios_pagina(anterior):
            tab=self._w('tabsPrincipal')
            tab.blockSignals(True);tab.setCurrentIndex(anterior);tab.blockSignals(False)
            return
        self._ultima_pagina=indice
        if indice==2 and anterior!=2:
            self._mostrar_flujo_eventos('inicio')
        for i,(name,_,_) in enumerate(PAGINAS):
            self._w('btnNav'+name).setChecked(i==indice)
        # El dashboard tiene encabezado propio; otros módulos conservan su diseño actual.
        self._w('topBar').setVisible(indice!=0)
        for n in ('lblAnioActivo','cmbAnioActivo','lblTituloAnio'):
            self._w(n).setVisible(indice!=0)
        self._w('lblEncabezado').setText(f'{PAGINAS[indice][1]} · {self.anio}')
        self._w('lblSubEncabezado').setText(PAGINAS[indice][2])
        self._safe(self.actualizar_todo)

    def _configurar_eventos(self):
        for name,fn in {
            'btnTrabGuardar':self.guardar_trabajador,'btnTrabNuevo':self.nuevo_trabajador,
            'btnTrabDesactivar':lambda:self.cambiar_estado_trabajador(0),
            'btnTrabReactivar':lambda:self.cambiar_estado_trabajador(1),
            'btnTrabDetalle':self.abrir_detalle,
            'btnCursoGuardar':self._guardar_confirmado_evento,'btnCursoNuevo':self._limpiar_formulario_evento,
            'btnCursoCancelar':self.cancelar_curso,
            'btnInscribir':self.inscribir,'btnDarBaja':self.baja_inscripcion,
            'btnRegistrarAscenso':self.registrar_ascenso,
            'btnActualizar':self.actualizar_todo,
            'btnCedulaVista':self.vista_cedula,'btnDetalleTrabajador':lambda:self._w('tabsPrincipal').setCurrentIndex(1),
            'btnCedulaGenerar':self.generar_cedula,
            'btnReporteFiltrar':self.generar_reporte,'btnReporteLimpiar':self.limpiar_filtros_reporte,
            'btnReportePdf':self.exportar_reporte_pdf,
            'btnUsuarioGuardar':self.crear_usuario,
            'btnUsuarioActivar':lambda:self.estado_usuario(1),
            'btnUsuarioDesactivar':lambda:self.estado_usuario(0),
            'btnRespaldo':self.respaldo,
        }.items():
            self._w(name).clicked.connect(lambda checked=False,f=fn:self._safe(f))
        self._w('txtBuscarTrabajador').textChanged.connect(lambda _=None:self._safe(self.cargar_trabajadores))
        self._w('txtBuscarCurso').textChanged.connect(lambda _=None:self._safe(self.cargar_cursos))
        self._w('tablaTrabajadores').itemSelectionChanged.connect(lambda:self._safe(self.editar_trabajador_seleccionado))
        for w in ('fechaCursoInicio','fechaCursoFin'):
            self._w(w).dateChanged.connect(lambda _=None:self._actualizar_resumen_horas())
        for w in ('horaCursoInicio','horaCursoFin'):
            self._w(w).timeChanged.connect(lambda _=None:self._actualizar_resumen_horas())
        cb=self._w('cmbCursoModalidad')
        for text,data in [('Seleccionar modalidad',None),('Presencial','PRESENCIAL'),('En línea','EN_LINEA')]:
            cb.addItem(text,data)
        cb.currentIndexChanged.connect(lambda _=None:self.actualizar_campos_modalidad())
        cb=self._w('cmbClasificacionEvento')
        for text,data in [('Seleccionar clasificación',None),('Contractual','CONTRACTUAL'),
                          ('Confianza','CONFIANZA'),('Ascenso','ASCENSO')]:cb.addItem(text,data)
        # Duración generada a partir de fechas y horas; nunca ingresada manualmente.
        self._w('txtDuracionHoras').setReadOnly(True)
        self._w('txtDuracionHoras').setFocusPolicy(Qt.NoFocus)
        self._w('txtClaveEvento').setMaxLength(8)
        self._w('txtUsuarioClave').setEchoMode(QLineEdit.Password)
        self._w('txtUsuarioClave').setMaxLength(255)

    def _aplicar_permisos(self):
        rol=self.usuario['rol'];edita=tiene_permiso(rol,'captura');admin=rol=='ADMIN'
        self._w('btnNavUsuarios').setVisible(admin)
        for name in ('btnTrabGuardar','btnTrabNuevo','btnTrabDesactivar','btnTrabReactivar',
                     'btnTrabDetalle','btnCursoGuardar','btnCursoNuevo','btnCursoCancelar',
                     'btnAbrirRegistroEventos','btnAbrirListadoEventos','btnCrearEventoDesdeListado','btnEditarEventoListado',
                     'btnInscribir','btnDarBaja','btnRegistrarAscenso','btnCedulaGenerar','btnCedulaVista','btnDetalleTrabajador'):
            self._w(name).setEnabled(edita)
        for name in ('txtFicha','txtNombre','txtPuesto','txtDepartamento','txtClaveEvento',
                     'txtCursoNombre','txtCursoLugar','txtCursoEnlaceVirtual','txtCursoInstructor','txtDuracionHoras',
                     'cmbCursoTipo','cmbCursoModalidad','cmbClasificacionEvento',
                     'fechaCursoInicio','fechaCursoFin','horaCursoInicio','horaCursoFin'):
            self._w(name).setReadOnly(True) if hasattr(self._w(name),'setReadOnly') and not edita else None
            if not edita:self._w(name).setEnabled(False)
        if not admin and self._w('tabsPrincipal').currentIndex()==6:
            self._w('tabsPrincipal').setCurrentIndex(0)

    def _actualizar_fecha_actual(self):
        # Fecha local de Windows; ambas etiquetas muestran siempre el mismo día.
        fecha = date.today().strftime('%d/%m/%Y')
        self._w('lblFechaHoy').setText(fecha)
        self._w('lblFechaHome').setText(fecha)

    def _refrescar_panel_inicio(self):
        # Botón "Actualizar" de Inicio: refresca solo los indicadores y
        # la lista semanal, sin reconstruir los formularios de captura.
        db.test_connection()
        self._sincronizar_estados()
        self._actualizar_fecha_actual()
        self.cargar_resumen()
        self.cargar_proximos_cursos()
        self._w('lblEstado').setText('Base de datos conectada')

    def _actualizacion_periodica(self):
        # El temporizador actualiza ambas fechas, incluso con Inicio oculto.
        self._actualizar_fecha_actual()
        actual = date.today().year
        if actual != self._ultimo_anio_real:
            self._ultimo_anio_real = actual
            self._preparar_anios()  # El nuevo año solo aparece cuando comience.
        # Mantener los estados automáticos sin reiniciar formularios abiertos.
        self._sincronizar_estados()
        if self._w('tabsPrincipal').currentIndex() == 0:
            self.cargar_resumen()
            self.cargar_proximos_cursos()

    def actualizar_todo(self):
        db.test_connection()
        self._sincronizar_estados()
        self._w('lblEstado').setText('Base de datos conectada')
        self.cargar_trabajadores();self.cargar_tipos_curso();self.cargar_cursos()
        self.cargar_inscripciones();self.cargar_opciones_inscripcion()
        self.cargar_resumen();self.cargar_proximos_cursos();self.cargar_opciones_cedula()
        if hasattr(self,'datos_reporte'):self.generar_reporte()
        if self.usuario['rol']=='ADMIN':self.cargar_usuarios()

    def cargar_resumen(self):
        # Indicadores del año seleccionado, sin incluir eventos cancelados.
        r=db.fetchall('''SELECT
          (SELECT COUNT(*) FROM cursos WHERE estado='PROGRAMADO'
             AND YEAR(fecha_inicio)=%s) AS eventos,
          (SELECT COUNT(*) FROM inscripciones i JOIN cursos c ON c.id=i.curso_id
             WHERE i.estado='INSCRITO' AND c.estado<>'CANCELADO'
               AND YEAR(c.fecha_inicio)=%s) AS inscritos,
          (SELECT COUNT(*) FROM inscripciones i JOIN cursos c ON c.id=i.curso_id
             WHERE i.estado='BAJA' AND YEAR(c.fecha_inicio)=%s) AS bajas''',
             (self.anio,self.anio,self.anio))[0]
        for nombre,cantidad in [('valorCursos',r['eventos']),
                                ('valorInscripciones',r['inscritos']),
                                ('valorBajas',r['bajas'])]:
            self._w(nombre).setText(str(cantidad))

    def cargar_proximos_cursos(self):
        # Solo eventos programados cuyo inicio cae dentro de la semana actual.
        hoy=date.today()
        lunes=hoy-timedelta(days=hoy.weekday())
        domingo=lunes+timedelta(days=6)
        rows=db.fetchall('''SELECT c.clave_evento,c.nombre,c.fecha_inicio,c.fecha_fin,c.modalidad
          FROM cursos c
          WHERE YEAR(c.fecha_inicio)=%s AND c.estado='PROGRAMADO'
            AND c.fecha_inicio BETWEEN %s AND %s
          ORDER BY c.fecha_inicio,c.hora_inicio,c.nombre LIMIT 30''',
          (self.anio,lunes,domingo))
        def fecha(f):
            return f.strftime('%d/%m/%Y') if hasattr(f,'strftime') else str(f or '')
        modalidad={'PRESENCIAL':'Presencial','EN_LINEA':'En línea'}
        valores=[(r['clave_evento'] or 'Sin clave',r['nombre'],
             fecha(r['fecha_inicio']),fecha(r['fecha_fin']),
             modalidad.get(r['modalidad'],r['modalidad'] or '—')) for r in rows]
        self._cargar_tabla('tablaProximosCursos',valores,oculta_id=False)
        self._w('subProximos').setText('' if rows else 'No hay eventos programados para esta semana')

    # -----------------------------------------------------------
    # MÓDULO EVENTOS: DOS ACCESOS Y FORMULARIO EN LA MISMA VENTANA
    # -----------------------------------------------------------
    def _preparar_flujo_eventos(self):
        """Cuatro entradas a Eventos y formulario por fases en la misma ventana."""
        self._flujo_eventos_activo = False
        self._vista_confirmada_evento = False
        self._modo_lista_eventos = 'modificar'
        acciones = {
            'btnAbrirRegistroEventos': self._nuevo_evento_desde_menu,
            'btnAbrirListadoEventos': lambda: self._abrir_consulta_eventos('modificar'),
            'btnEventosCumplidos': lambda: self._abrir_consulta_eventos('cumplidos'),
            'btnEventosCancelados': lambda: self._abrir_consulta_eventos('cancelados'),
            'btnVolverInicioListadoEventos': lambda: self._mostrar_flujo_eventos('inicio'),
            'btnCrearEventoDesdeListado': self._nuevo_evento_desde_menu,
            'btnEditarEventoListado': self._editar_evento_desde_listado,
            'btnVolverInicioFormularioEventos': self._volver_desde_formulario,
            'btnEventoAnterior': self._paso_anterior_evento,
            'btnEventoSiguiente': self._paso_siguiente_evento,
        }
        for nombre, accion in acciones.items():
            self._w(nombre).clicked.connect(
                lambda checked=False, fn=accion: self._safe(fn))
        self._limitar_calendarios_eventos()
        self._mostrar_flujo_eventos('inicio')

    def _abrir_consulta_eventos(self, modo):
        """Selecciona la consulta sin duplicar tablas ni cambiar datos de MySQL.

        'cumplidos' se interpreta según la especificación del área: TODOS los
        eventos no cancelados, incluidos los programados y en curso.
        """
        if modo not in ('modificar', 'cumplidos', 'cancelados'):
            raise ValueError('No se reconoce la consulta de Eventos.')
        if modo == 'modificar' and not self._requiere('captura'):
            return
        self._modo_lista_eventos = modo
        rotulos = {
            'modificar': ('Modificar evento', 'Selecciona un evento vigente para editarlo o cancelarlo.'),
            'cumplidos': ('Eventos cumplidos',
                          'Eventos no cancelados: programados, en curso y finalizados.'),
            'cancelados': ('Eventos cancelados',
                           'Historial de eventos cancelados; los registros no se eliminan.'),
        }
        titulo, explicacion = rotulos[modo]
        self._w('lblCabeceraListadoEventos').setText(titulo)
        self._w('tituloListadoCursos').setText(explicacion)
        self._w('txtBuscarCurso').clear()
        # Las consultas históricas son de solo lectura.
        edita = modo == 'modificar' and self.usuario['rol'] in ('ADMIN', 'CAPTURA')
        for nombre in ('btnEditarEventoListado', 'btnCursoCancelar'):
            self._w(nombre).setVisible(edita)
            self._w(nombre).setEnabled(edita)
        # El registro se hace desde su propia tarjeta, no desde estas consultas.
        self._w('btnCrearEventoDesdeListado').setVisible(False)
        self._mostrar_flujo_eventos('listado')

    def _limitar_calendarios_eventos(self):
        """Permite elegir fechas del año activo únicamente desde un calendario."""
        inicio=QDate(self.anio,1,1)
        fin=QDate(self.anio,12,31)
        for nombre in ('fechaCursoInicio','fechaCursoFin'):
            campo=self._w(nombre)
            campo.setCalendarPopup(True)
            campo.setDisplayFormat('dd/MM/yyyy')
            campo.setDateRange(inicio,fin)
            campo.lineEdit().setReadOnly(True)  # Evita editar el año con teclado.
            campo.setToolTip(f'Elige una fecha del año {self.anio} desde el calendario')

    def _mostrar_flujo_eventos(self,vista):
        pag={'inicio':0,'listado':1,'registro':2}
        if vista not in pag:raise ValueError('Vista de Eventos desconocida.')
        self._w('stackedEventos').setCurrentIndex(pag[vista])
        self._flujo_eventos_activo=(vista=='registro')
        if vista=='listado':self._safe(self.cargar_cursos)

    def _nuevo_evento_desde_menu(self):
        if not self._requiere('captura'):return
        if not self._confirmar_descartar('evento'):return
        self.nuevo_curso(preguntar=False)
        self._w('lblTituloFormularioEventos').setText('Registrar evento')
        self._mostrar_flujo_eventos('registro')
        self._mostrar_paso_evento(0)

    def _editar_evento_desde_listado(self):
        if getattr(self, '_modo_lista_eventos', None) != 'modificar':
            raise PermissionError('Para editar un evento, entra a Modificar evento.')
        if not self._requiere('captura'):return
        seleccionado=self._seleccionado('tablaCursos')
        if seleccionado is None:
            raise ValueError('Selecciona un evento de la tabla para editarlo.')
        self.editar_curso_seleccionado()
        if self.curso_id!=seleccionado:return
        self._w('lblTituloFormularioEventos').setText('Modificar evento')
        self._mostrar_flujo_eventos('registro')
        self._mostrar_paso_evento(0)

    def _volver_desde_formulario(self):
        if not self._confirmar_descartar('evento'):return
        self.nuevo_curso(preguntar=False)
        self._mostrar_flujo_eventos('inicio')

    def _limpiar_formulario_evento(self):
        if not self._confirmar_descartar('evento'):return
        self.nuevo_curso(preguntar=False)
        self._w('lblTituloFormularioEventos').setText('Registrar evento')
        self._mostrar_paso_evento(0)

    def _mostrar_paso_evento(self,indice):
        if indice not in range(4):raise ValueError('Paso de Eventos desconocido.')
        titulos=('Datos generales','Fechas y horarios',
                 'Clasificación y modalidad','Vista previa')
        self._w('stackPasosEvento').setCurrentIndex(indice)
        self._w('lblProgresoEventos').setText(
            f'Paso {indice+1} de 4 · {titulos[indice]}')
        self._w('btnEventoAnterior').setEnabled(indice>0)
        self._w('btnEventoSiguiente').setVisible(indice<3)
        self._w('btnCursoGuardar').setVisible(indice==3)
        self._vista_confirmada_evento=False

    def _validar_paso_evento(self,indice):
        """No avanza hasta completar los datos necesarios en la fase actual."""
        if indice==0:
            validar_clave_evento(self._w('txtClaveEvento').text().strip())
            if not self._w('txtCursoNombre').text().strip():
                raise ValueError('Escribe el nombre del evento para continuar.')
        elif indice==1:
            inicio=self._w('fechaCursoInicio').date().toPython()
            fin=self._w('fechaCursoFin').date().toPython()
            if inicio.year!=self.anio or fin.year!=self.anio:
                raise ValueError(f'Las fechas deben pertenecer al año de gestión {self.anio}.')
            validar_duracion(calcular_horas_programadas(
                inicio,fin,self._w('horaCursoInicio').time().toPython(),
                self._w('horaCursoFin').time().toPython()))
        elif indice==2:
            tipo=self._w('cmbCursoTipo').currentData()
            clase=self._w('cmbClasificacionEvento').currentData()
            mod=self._w('cmbCursoModalidad').currentData()
            if tipo is None or clase not in ('CONTRACTUAL','CONFIANZA','ASCENSO'):
                raise ValueError('Selecciona el tipo y la clasificación del evento.')
            if mod=='PRESENCIAL':
                if not self._w('txtCursoLugar').text().strip():
                    raise ValueError('Indica dónde se impartirá el evento presencial.')
            elif mod=='EN_LINEA':
                enlace=self._w('txtCursoEnlaceVirtual').text().strip()
                if not enlace.startswith(('https://','http://')):
                    raise ValueError('Introduce un enlace http(s) válido para el evento en línea.')
            else:
                raise ValueError('Selecciona la modalidad del evento.')

    def _paso_siguiente_evento(self):
        paso=self._w('stackPasosEvento').currentIndex()
        if paso>=3:return
        self._validar_paso_evento(paso)
        if paso==2:
            # La validación completa y el resumen están en CursosMixin.
            # Cuando hay flujo por fases, guardar_curso NO persiste todavía.
            self.guardar_curso()
            return
        self._mostrar_paso_evento(paso+1)

    def _paso_anterior_evento(self):
        paso=self._w('stackPasosEvento').currentIndex()
        if paso>0:self._mostrar_paso_evento(paso-1)

    def _vista_previa_integrada_evento(self,datos):
        """Muestra el resumen en el mismo módulo, no abre un QDialog."""
        filas=[]
        for titulo,valor in datos:
            titulo=escape(str(titulo))
            texto=escape(str(valor if valor is not None else '—'))
            filas.append(f'<tr><th style="text-align:left;padding:10px;background:#eef5ef">{titulo}</th>'
                         f'<td style="padding:10px">{texto}</td></tr>')
        contenido='<html><body style="font-family:Rockwell;font-size:13px;color:#183c35">'
        contenido+='<table cellspacing="0" cellpadding="0" width="100%" border="0">'
        contenido+=''.join(filas)+'</table></body></html>'
        self._w('txtVistaPreviaEvento').setHtml(contenido)
        self._mostrar_paso_evento(3)

    def _guardar_confirmado_evento(self):
        if self._w('stackPasosEvento').currentIndex()!=3:
            raise ValueError('Revisa todas las fases antes de guardar el evento.')
        self._vista_confirmada_evento=True
        try:self.guardar_curso()  # Vuelve a validar los datos antes del INSERT/UPDATE.
        finally:self._vista_confirmada_evento=False

    def show(self):self.ui.show()

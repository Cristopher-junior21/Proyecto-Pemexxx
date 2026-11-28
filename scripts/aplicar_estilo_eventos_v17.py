"""Ajuste visual de Eventos v1.7 (con copia de seguridad y sin tocar otros módulos).

Uso desde la raíz de Proyecto-Pemexxx:
  python -m scripts.aplicar_estilo_eventos_v17

No requiere MySQL ni paquetes nuevos. Solo bibliotecas estándar de Python.
"""
import datetime as _dt
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'main.ui'
QSS = ROOT / 'ui' / 'style.qss'
PY = ROOT / 'logica' / 'sistema.py'
TAG = '/* EVENTOS_V17_ESTILO_UNIFICADO */'


def prop(parent, name, tag, value):
    p = parent.find(f'property[@name="{name}"]')
    if p is None:
        p = ET.SubElement(parent, 'property', {'name': name})
    for a in list(p):p.remove(a)
    ET.SubElement(p, tag).text = str(value)
    return p


def item_widget(widget):
    el = ET.Element('item')
    el.append(widget)
    return el


def make_label(name, text='', alignment='Qt::AlignmentFlag::AlignCenter'):
    l=ET.Element('widget', {'class':'QLabel','name':name})
    prop(l,'text','string',text)
    prop(l,'alignment','set',alignment)
    return l


def make_frame(name, layout_class='QVBoxLayout'):
    frame=ET.Element('widget',{'class':'QFrame','name':name})
    lay=ET.SubElement(frame,'layout',{'class':layout_class,'name':'layout'+name[0].upper()+name[1:]})
    return frame,lay


def set_margins(layout, left=0,top=0,right=0,bottom=0,spacing=None):
    for nm,vl in (('leftMargin',left),('topMargin',top),('rightMargin',right),('bottomMargin',bottom)):
        prop(layout,nm,'number',vl)
    if spacing is not None:
        prop(layout,'spacing','number',spacing)


def read_tree(path):
    tree=ET.parse(path)
    return tree,tree.getroot()


def find(root, tag, name):
    result=root.find(f'.//{tag}[@name="{name}"]')
    if result is None:raise ValueError(f'No se encontró {tag} {name}. La versión del proyecto puede ser diferente.')
    return result


def parent_of(root, child):
    for p in root.iter():
        if child in p:return p
    raise ValueError('Widget desconectado')


def prepare_button(card,name,text,icon=None):
    # Preserve manually designed cards (with embedded images and layouts).
    if card.find('layout') is not None:
        return
    prop(card,'text','string','')
    p=card.find('property[@name="minimumSize"]')
    if p is None:p=ET.SubElement(card,'property',{'name':'minimumSize'})
    p.clear();p.set('name','minimumSize')
    sz=ET.SubElement(p,'size');ET.SubElement(sz,'width').text='222';ET.SubElement(sz,'height').text='164'
    layout=ET.SubElement(card,'layout',{'class':'QVBoxLayout','name':'layoutContenido'+name})
    set_margins(layout,12,19,12,10,spacing=4)
    title=make_label('lblCard'+name+'Titulo',text)
    prop(title,'wordWrap','bool','true')
    prop(title,'styleSheet','string','color: white; background: transparent; font-family: Rockwell; font-size: 20px; font-weight: bold;')
    layout.append(item_widget(title))
    if icon:
        label=make_label('lblCard'+name+'Icono','')
        p=ET.SubElement(label,'property',{'name':'minimumSize'})
        sz=ET.SubElement(p,'size')
        ET.SubElement(sz,'width').text='75';ET.SubElement(sz,'height').text='77'
        prop(label,'scaledContents','bool','false')
        prop(label,'pixmap','pixmap','assets/'+icon+'.png')
        layout.append(item_widget(label))
    else:
        spacer=ET.Element('spacer',{'name':'espacioCard'+name})
        prop(spacer,'orientation','enum','Qt::Orientation::Vertical')
        p=ET.SubElement(spacer,'property',{'name':'sizeHint','stdset':'0'})
        size=ET.SubElement(p,'size');ET.SubElement(size,'width').text='10';ET.SubElement(size,'height').text='50'
        it=ET.Element('item');it.append(spacer);layout.append(it)


def change_selection(root):
    page=find(root,'widget','paginaSeleccionEventos')
    layout=find(root,'layout','layoutSeleccionEventos')
    title=find(root,'widget','titleCursos')
    prop(title,'text','string','Eventos')
    cards=find(root,'layout','layoutAccionesSelectorEventos')
    ya_es_cuadricula = cards.get('class') == 'QGridLayout'
    # If the user already designed the 2x2 menu and placed its images manually,
    # preserve everything there; only enable animations and clean the shared bar.
    if ya_es_cuadricula:
        return
    # At this point, the ZIP's older v1.6 menu still has four buttons in one row.
    banner_text=find(root,'widget','lblTituloSelectorEventos')
    banner_item=parent_of(root,banner_text)
    if banner_item.tag!='item':raise ValueError('El banner no tiene el formato esperado')
    banner_item.remove(banner_text)
    banner, bl=make_frame('bannerSelectorEventos','QHBoxLayout')
    p=ET.SubElement(banner,'property',{'name':'minimumSize'})
    sz=ET.SubElement(p,'size');ET.SubElement(sz,'width').text='0';ET.SubElement(sz,'height').text='96'
    set_margins(bl,28,10,245,10,spacing=0)
    prop(banner_text,'text','string','PROGRAMACIÓN DE EVENTOS CANGREJERA')
    prop(banner_text,'wordWrap','bool','true')
    bl.append(item_widget(banner_text))
    banner_item.append(banner)
    subtitle=find(root,'widget','lblSubtituloSelectorEventos')
    subtitle_item=parent_of(root,subtitle)
    if subtitle_item in list(layout):layout.remove(subtitle_item)
    # Floating board only if the original menu does not already have a board.
    already_has_banner_image = any(
        ('pizarron' in (e.get('name') or '').lower()
         or 'tablero' in (e.get('name') or '').lower()
         or e.find('property[@name="pixmap"]') is not None)
        for e in page.iter('widget')
    )
    cards.set('class','QGridLayout')
    set_margins(cards,0,6,0,8)
    prop(cards,'horizontalSpacing','number','26')
    prop(cards,'verticalSpacing','number','24')
    definitions=[
      ('btnAbrirRegistroEventos','Crear','CREAR EVENTO','icono_crear_evento',0,0),
      ('btnEventosCumplidos','Consultar','CONSULTAR EVENTO','icono_consultar_evento',0,1),
      ('btnAbrirListadoEventos','Modificar','MODIFICAR EVENTOS',None,1,0),
      ('btnEventosCancelados','Cancelados','EVENTOS CANCELADOS',None,1,1),
    ]
    for bname,short,text,icon,row,col in definitions:
        btn=find(root,'widget',bname)
        it=parent_of(root,btn)
        if it.tag!='item':raise ValueError('Botón no está dentro de item')
        cards.remove(it)
        it.attrib.update({'row':str(row),'column':str(col)})
        cards.append(it)
        prepare_button(btn,short,text,icon)
    if not already_has_banner_image and root.find('.//widget[@name="lblPizarronEventos"]') is None:
        image=make_label('lblPizarronEventos','')
        p=ET.SubElement(image,'property',{'name':'geometry'})
        rect=ET.SubElement(p,'rect')
        for k,v in [('x',730),('y',25),('width',180),('height',158)]:ET.SubElement(rect,k).text=str(v)
        page.append(image)


def restyle_step(root,number,page_name):
    page=find(root,'widget',page_name)
    layout=page.find('layout')
    if layout is None:return
    scroll_name='scroll'+page_name
    scroll=find(root,'widget',scroll_name)
    scroll_item=parent_of(root,scroll)
    if scroll_item not in list(layout):return
    title=find(root,'widget','lblTitulo'+page_name)
    title_item=parent_of(root,title)
    info=find(root,'widget','lblInfo'+page_name)
    info_item=parent_of(root,info)
    layout.remove(scroll_item)
    layout.remove(title_item)
    layout.remove(info_item)
    panel, panel_l=make_frame('panelVisual'+str(number),'QVBoxLayout')
    set_margins(panel_l,23,12,23,12,spacing=7)
    title_item.remove(title)
    panel_l.append(item_widget(title))
    # Large number to the left, keeping existing form widgets untouched.
    body=ET.Element('layout',{'class':'QHBoxLayout','name':'layoutCuerpoPaso'+str(number)})
    set_margins(body,5,0,0,0,spacing=25)
    area_indicator, indi_l=make_frame('indicadorPaso'+str(number),'QVBoxLayout')
    set_margins(indi_l,3,20,3,0,spacing=3)
    prop(area_indicator,'minimumSize','size','')
    p=area_indicator.find('property[@name="minimumSize"]');p.clear();p.set('name','minimumSize');s=ET.SubElement(p,'size');ET.SubElement(s,'width').text='115';ET.SubElement(s,'height').text='0'
    indi_l.append(item_widget(make_label('lblPasoPalabra'+str(number),'Paso')))
    indi_l.append(item_widget(make_label('lblPasoNumero'+str(number),str(number))))
    body.append(item_widget(area_indicator))
    scroll_item.set('stretch','1')
    body.append(scroll_item)
    body_item=ET.Element('item');body_item.append(body);panel_l.append(body_item)
    panel_item=ET.Element('item');panel_item.append(panel)
    layout.insert(0,panel_item)
    # Progress info now shown in the header, not duplicated within each step.
    prop(info,'visible','bool','false')
    layout.append(info_item)


def restyle_form(root):
    layout=find(root,'layout','layoutFormularioEventosPasos')
    label=find(root,'widget','lblTituloFormularioEventos')
    prop(label,'text','string','Registro de Eventos')
    btn=find(root,'widget','btnVolverInicioFormularioEventos')
    prop(btn,'text','string','Regresar')
    for name in ('descCursos','lblAyudaScrollEventos'):
        w=find(root,'widget',name)
        prop(w,'visible','bool','false')
    for i,name in enumerate(('paginaPasoGeneral','paginaPasoFechas','paginaPasoClasificacion'),1):
        restyle_step(root,i,name)
    # Preview remains in its existing widget, with matching background and typography.
    preview=find(root,'widget','paginaPasoVistaPrevia')
    prop(preview,'styleSheet','string','QWidget#paginaPasoVistaPrevia { background-color: #DFEAE2; border-radius: 14px; }')


def patch_python(source):
    if 'from logica.estilo_eventos import configurar_presentacion_eventos' not in source:
        anchor='from logica.identidad_visual import aplicar_marca'
        if anchor not in source:raise ValueError('No se encuentra el import de identidad_visual en sistema.py')
        source=source.replace(anchor,anchor+'\nfrom logica.estilo_eventos import configurar_presentacion_eventos',1)
    needle='        self._preparar_flujo_eventos()'
    if '        configurar_presentacion_eventos(self)' not in source:
        if needle not in source: raise ValueError('No se encuentra el punto de inicio de Eventos en sistema.py')
        source=source.replace(needle,needle+'\n        configurar_presentacion_eventos(self)',1)
    old="""        self._w('topBar').setVisible(indice!=0)
        for n in ('lblAnioActivo','cmbAnioActivo','lblTituloAnio'):
            self._w(n).setVisible(indice!=0)"""
    new="""        # El encabezado compartido y sus controles solo pertenecen a Inicio.
        # Inicio ya tiene su propia barra con fecha, año y Actualizar.
        self._w('topBar').hide()
        for n in ('lblAnioActivo','cmbAnioActivo','lblTituloAnio'):
            self._w(n).hide()
        # Cada módulo conserva solo su encabezado propio; Eventos muestra su año.
        for nombre in ('titleTrabajadores','titleCursos','titleInscripciones',
                       'titleCedulas','titleReportes','titleUsuarios'):
            self._w(nombre).setVisible(indice == {
                'titleTrabajadores':1, 'titleCursos':2, 'titleInscripciones':3,
                'titleCedulas':4, 'titleReportes':5, 'titleUsuarios':6,
            }[nombre])
        self._w('titleCursos').setText(f'Eventos {self.anio}')"""
    if 'self._w(\'topBar\').setVisible(indice!=0)' in source:
        if old not in source:raise ValueError('Formato desconocido de navegación. No se modificó sistema.py')
        source=source.replace(old,new,1)
    if "self._w('titleCursos').setText(f'Eventos {self.anio}')" not in source:
        raise ValueError('No se pudo colocar el título anual de Eventos')
    return source


STYLE='''
/* EVENTOS_V17_ESTILO_UNIFICADO */
/* Esta sección modifica solo Eventos. No modifica imágenes ni controles de Inicio. */
QWidget#paginaSeleccionEventos,
QWidget#paginaListadoEventos,
QWidget#paginaFormularioEventos { background-color: #F5F8F6; }
QLabel#titleCursos {
    color: #111C1C; font-family: "Rockwell"; font-size: 27px;
    font-weight: 700; padding: 2px 0px 1px 0px; min-height: 34px;
}
QFrame#bannerSelectorEventos {
    background-color: #2B6862; border-radius: 17px;
    min-height: 94px; max-height: 110px; border: none;
}
QFrame#bannerSelectorEventos QLabel#lblTituloSelectorEventos {
    background: transparent; border: none; padding: 0px;
    color: #FFFFFF; font-family: "Rockwell"; font-size: 21px;
    font-weight: 700; min-height: 24px; margin: 0px;
}
QLabel#lblPizarronEventos { background: transparent; border: none; }
QPushButton#btnAbrirRegistroEventos,
QPushButton#btnEventosCumplidos,
QPushButton#btnAbrirListadoEventos,
QPushButton#btnEventosCancelados {
    border: 2px solid #174D4B; border-radius: 21px;
    min-height: 168px; color: white; padding: 0px;
}
QPushButton#btnAbrirRegistroEventos {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #15716D,stop:1 #31BFD8);
}
QPushButton#btnEventosCumplidos {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #09605A,stop:1 #27CA75);
}
QPushButton#btnAbrirListadoEventos {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #B74406,stop:1 #E6C51C);
}
QPushButton#btnEventosCancelados {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #C30835,stop:1 #FDA07A);
}
QPushButton#btnAbrirRegistroEventos:hover,
QPushButton#btnEventosCumplidos:hover,
QPushButton#btnAbrirListadoEventos:hover,
QPushButton#btnEventosCancelados:hover {
    border-color: #104C49;
}
QPushButton#btnAbrirRegistroEventos QLabel,
QPushButton#btnEventosCumplidos QLabel,
QPushButton#btnAbrirListadoEventos QLabel,
QPushButton#btnEventosCancelados QLabel {
    background: transparent; border: none; color: white;
    font-family: "Rockwell"; font-size: 19px; font-weight: 700;
    padding: 0px;
}
QPushButton#btnAbrirRegistroEventos QLabel#lblCardCrearIcono,
QPushButton#btnEventosCumplidos QLabel#lblCardConsultarIcono {
    min-height: 76px;
}
QFrame#panelVisual1, QFrame#panelVisual2, QFrame#panelVisual3 {
    background-color: #DAE7DF; border: none; border-radius: 12px;
}
QLabel#lblTitulopaginaPasoGeneral, QLabel#lblTitulopaginaPasoFechas,
QLabel#lblTitulopaginaPasoClasificacion {
    color: #154E4A; font-family: "Rockwell"; font-size: 25px;
    font-weight: 700; padding: 0px; background: transparent;
}
QLabel#lblPasoPalabra1, QLabel#lblPasoPalabra2, QLabel#lblPasoPalabra3 {
    font-family: "Rockwell"; color: #15534D;
    font-size: 24px; background: transparent;
}
QLabel#lblPasoNumero1, QLabel#lblPasoNumero2, QLabel#lblPasoNumero3 {
    font-family: "Rockwell"; color: #0C5750;
    font-size: 90px; font-weight: 700; background: transparent;
}
QLabel#lblTituloFormularioEventos, QLabel#lblCabeceraListadoEventos {
    font-family: "Rockwell"; color: #0F514B;
    font-size: 28px; font-weight: 700;
}
QPushButton#btnVolverInicioFormularioEventos,
QPushButton#btnVolverInicioListadoEventos {
    font-family: "Rockwell"; color: #FFFFFF;
    background-color: #27645E; border-radius: 18px;
    padding: 9px 16px; min-height: 30px; max-width: 145px;
}
QLabel#lblProgresoEventos {
    font-family: "Rockwell"; color: #186B5F;
    font-size: 14px; font-weight: 700;
}
QWidget#paginaPasoVistaPrevia QLabel,
QLabel#lblEstadoConsultaEventos,
QLabel#tituloListadoCursos {
    font-family: "Rockwell"; color: #165B53;
}
QFrame#panelListadoCursos {
    background-color: #FFFFFF; border: 1px solid #D3E5D9;
    border-radius: 12px;
}
'''


def main():
    for p in (UI,QSS,PY):
        if not p.exists():raise FileNotFoundError(f'Falta {p}')
    t,root=read_tree(UI)
    if root.find('.//widget[@name="panelVisual1"]') is not None:
        print('La actualización v1.7 ya se aplicó: no se repetirá.')
        return
    eventos_grid=find(root,'layout','layoutAccionesSelectorEventos')
    disenado_por_usuario=eventos_grid.get('class')=='QGridLayout'
    change_selection(root)
    restyle_form(root)
    py_new=patch_python(PY.read_text(encoding='utf-8'))
    qss=QSS.read_text(encoding='utf-8')
    estilo=STYLE
    if disenado_por_usuario:
        # Los colores, iconos e imágenes de las tarjetas ya diseñadas se conservan.
        inicio=estilo.index('QPushButton#btnAbrirRegistroEventos,')
        final=estilo.index('QFrame#panelVisual1,')
        estilo=estilo[:inicio]+estilo[final:]
    qss_new=qss if TAG in qss else qss+'\n'+estilo
    # Validate before writing a single file
    ET.tostring(root,encoding='utf-8')
    compile(py_new,str(PY),'exec')
    backup=ROOT/'respaldos_interfaz'/('eventos_v17_'+_dt.datetime.now().strftime('%Y%m%d_%H%M%S'))
    backup.mkdir(parents=True,exist_ok=True)
    for f in (UI,QSS,PY):
        shutil.copy2(f,backup/f.name)
    try:
        ET.indent(t,space='  ')
        t.write(UI,encoding='UTF-8',xml_declaration=True)
        QSS.write_text(qss_new,encoding='utf-8')
        PY.write_text(py_new,encoding='utf-8')
        ET.parse(UI)
    except Exception:
        for f in (UI,QSS,PY): shutil.copy2(backup/f.name,f)
        raise
    print('Actualización v1.7 aplicada. Respaldo de tres archivos:',backup)
    print('Se mantuvieron las imágenes y todos los campos de los demás módulos.')


if __name__=='__main__':
    try:main()
    except Exception as e:
        print('NO se aplicó la actualización:',str(e),file=sys.stderr)
        sys.exit(1)

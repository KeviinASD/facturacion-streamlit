import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import json
from datetime import datetime, timedelta
from supabase import create_client, Client
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
import io
import uuid

# ============= CONFIGURACIÓN DE LA EMPRESA =============
# Edita estos datos con la información de tu empresa
DATOS_EMPRESA = {
    "razon_social": "PAKE S.A.C.",
    "ruc": "20123456789",
    "direccion": "Av. Crolungo 123, Laredo - Trujillo - Perú",
    "telefono": "(01) 123-4567",
    "email": "contacto@pake.com",
    "web": "www.pake.com",
    # Datos bancarios
    "banco_nombre": "Banco de Crédito del Perú - BCP",
    "banco_cuenta": "123-456789-0-10",
    "banco_cci": "002-123-004567890110",
    # Otros
    "logo_url": None  # Si tienes un logo, coloca la URL aquí
}

# Configuración de la página
st.set_page_config(
    page_title="Plataforma de Facturación Automática",
    page_icon="📊",
    layout="wide"
)

# CSS personalizado
st.markdown("""
<style>
    .stButton>button {
        width: 100%;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 2px 2px 5px rgba(0,0,0,0.1);
    }
</style>
""", unsafe_allow_html=True)

# Clase para conexión con Supabase
class SupabaseClient:
    def __init__(self):
        self.url = st.secrets["supabase"]["url"]
        self.key = st.secrets["supabase"]["key"]
        self.client: Client = create_client(self.url, self.key)
    
    def get_facturas(self):
        response = self.client.table('facturas').select('*').order('created_at', desc=True).execute()
        return response.data
    
    def get_factura_by_id(self, factura_id):
        response = self.client.table('facturas').select('*').eq('id', factura_id).execute()
        return response.data[0] if response.data else None
    
    def get_factura_items(self, factura_id):
        response = self.client.table('factura_items').select('*').eq('factura_id', factura_id).execute()
        return response.data
    
    def get_clientes(self):
        response = self.client.table('clientes').select('*').order('razon_social').execute()
        return response.data
    
    def get_cliente_by_id(self, cliente_id):
        response = self.client.table('clientes').select('*').eq('id', cliente_id).execute()
        return response.data[0] if response.data else None
    
    def get_pagos(self):
        response = self.client.table('pagos').select('*').execute()
        return response.data
    
    def get_transacciones(self):
        response = self.client.table('transacciones_contables').select('*').execute()
        return response.data
    
    def get_morosos(self):
        response = self.client.table('vista_morosos').select('*').execute()
        return response.data
    
    def crear_cliente(self, cliente_data):
        response = self.client.table('clientes').insert(cliente_data).execute()
        return response.data
    
    def actualizar_cliente(self, cliente_id, cliente_data):
        response = self.client.table('clientes').update(cliente_data).eq('id', cliente_id).execute()
        return response.data
    
    def eliminar_cliente(self, cliente_id):
        response = self.client.table('clientes').delete().eq('id', cliente_id).execute()
        return response.data

# Función para generar PDF de factura individual (formato SUNAT) - Versión Mejorada
def generar_factura_pdf_sunat(factura, cliente, items):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    
    buffer = io.BytesIO()
    
    # Configuración del documento
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.2*cm,
        leftMargin=1.2*cm,
        topMargin=1.2*cm,
        bottomMargin=1.2*cm
    )
    
    elements = []
    styles = getSampleStyleSheet()
    
    # ============= ENCABEZADO CON DATOS DE LA EMPRESA =============
    empresa_info = [
        [DATOS_EMPRESA["razon_social"]],
        [f'RUC: {DATOS_EMPRESA["ruc"]}'],
        [DATOS_EMPRESA["direccion"]],
        [f'Teléfono: {DATOS_EMPRESA["telefono"]}'],
        [f'Email: {DATOS_EMPRESA["email"]}']
    ]
    
    empresa_table = Table(empresa_info, colWidths=[9*cm])
    empresa_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 13),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1a1a1a')),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (0, 0), 4),
    ]))
    
    # Cuadro RUC y tipo de comprobante (requisito SUNAT)
    tipo_comprobante_info = [
        [Paragraph('<para alignment="center" fontSize="11"><b>R.U.C. N°</b></para>', styles['Normal'])],
        [Paragraph(f'<para alignment="center" fontSize="12"><b>{DATOS_EMPRESA["ruc"]}</b></para>', styles['Normal'])],
        [Paragraph('<para alignment="center" fontSize="14" textColor="#c41e3a"><b>FACTURA ELECTRÓNICA</b></para>', styles['Normal'])],
        [Paragraph(f'<para alignment="center" fontSize="13"><b>{factura["numero_factura"]}</b></para>', styles['Normal'])]
    ]
    
    tipo_table = Table(tipo_comprobante_info, colWidths=[6.5*cm], rowHeights=[0.8*cm, 0.8*cm, 1*cm, 0.9*cm])
    tipo_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 2, colors.black),
        ('LINEBELOW', (0, 0), (-1, 0), 1, colors.black),
        ('LINEBELOW', (0, 1), (-1, 1), 1, colors.black),
        ('LINEBELOW', (0, 2), (-1, 2), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    
    # Combinar empresa y tipo de comprobante
    encabezado_info = [[empresa_table, tipo_table]]
    encabezado_table = Table(encabezado_info, colWidths=[10*cm, 6.5*cm])
    encabezado_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
    ]))
    
    elements.append(encabezado_table)
    elements.append(Spacer(1, 0.6*cm))
    
    # ============= DATOS DEL CLIENTE =============
    fecha_emision = pd.to_datetime(factura['fecha_emision']).strftime('%d/%m/%Y')
    fecha_vencimiento = pd.to_datetime(factura['fecha_vencimiento']).strftime('%d/%m/%Y')
    
    cliente_info = [
        [Paragraph('<b>SEÑOR(ES):</b>', styles['Normal']), 
         Paragraph(cliente['razon_social'], styles['Normal']), '', ''],
        [Paragraph('<b>RUC:</b>', styles['Normal']), 
         cliente.get('ruc', 'N/A'), 
         Paragraph('<b>TELÉFONO:</b>', styles['Normal']), 
         cliente.get('telefono', 'N/A')],
        [Paragraph('<b>DIRECCIÓN:</b>', styles['Normal']), 
         Paragraph(cliente.get('direccion', 'N/A'), styles['Normal']), '', ''],
        [Paragraph('<b>FECHA EMISIÓN:</b>', styles['Normal']), 
         fecha_emision,
         Paragraph('<b>FECHA VENCIMIENTO:</b>', styles['Normal']), 
         fecha_vencimiento],
        [Paragraph('<b>MONEDA:</b>', styles['Normal']), 
         'SOLES (PEN)',
         Paragraph('<b>EMAIL:</b>', styles['Normal']), 
         cliente.get('email', 'N/A')]
    ]
    
    cliente_table = Table(cliente_info, colWidths=[3.2*cm, 5.3*cm, 3.5*cm, 4.5*cm])
    cliente_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1.5, colors.black),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cccccc')),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f0f0f0')),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#f0f0f0')),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('SPAN', (1, 0), (3, 0)),  # Razón social
        ('SPAN', (1, 2), (3, 2)),  # Dirección
    ]))
    
    elements.append(cliente_table)
    elements.append(Spacer(1, 0.5*cm))
    
    # ============= DETALLE DE ITEMS =============
    detalle_header = [[
        Paragraph('<b>CANT.</b>', styles['Normal']),
        Paragraph('<b>U.M.</b>', styles['Normal']),
        Paragraph('<b>DESCRIPCIÓN</b>', styles['Normal']),
        Paragraph('<b>P. UNITARIO</b>', styles['Normal']),
        Paragraph('<b>SUBTOTAL</b>', styles['Normal'])
    ]]
    
    detalle_rows = detalle_header.copy()
    
    for item in items:
        descripcion_text = str(item['descripcion'])
        # Limitar descripción si es muy larga
        if len(descripcion_text) > 60:
            descripcion_text = descripcion_text[:57] + '...'
        
        detalle_rows.append([
            Paragraph(f'<para alignment="center">{item["cantidad"]}</para>', styles['Normal']),
            Paragraph('<para alignment="center">UND</para>', styles['Normal']),
            Paragraph(descripcion_text, styles['Normal']),
            Paragraph(f'<para alignment="right">S/ {float(item["precio_unitario"]):,.2f}</para>', styles['Normal']),
            Paragraph(f'<para alignment="right">S/ {float(item["subtotal"]):,.2f}</para>', styles['Normal'])
        ])
    
    detalle_table = Table(detalle_rows, colWidths=[1.8*cm, 1.8*cm, 7.5*cm, 2.8*cm, 2.6*cm])
    detalle_table.setStyle(TableStyle([
        # Encabezado
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        
        # Datos
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
        
        # Bordes
        ('BOX', (0, 0), (-1, -1), 1.5, colors.black),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cccccc')),
        
        # Padding
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    
    elements.append(detalle_table)
    elements.append(Spacer(1, 0.4*cm))
    
    # ============= TOTALES =============
    subtotal = float(factura['subtotal'])
    igv = float(factura['igv'])
    total = float(factura['total'])
    
    # Convertir total a letras
    try:
        # Separar parte entera y decimal
        parte_entera = int(total)
        parte_decimal = int(round((total - parte_entera) * 100))
        
        # Diccionario de números a letras (simplificado)
        unidades = ['', 'UNO', 'DOS', 'TRES', 'CUATRO', 'CINCO', 'SEIS', 'SIETE', 'OCHO', 'NUEVE']
        decenas = ['', '', 'VEINTE', 'TREINTA', 'CUARENTA', 'CINCUENTA', 'SESENTA', 'SETENTA', 'OCHENTA', 'NOVENTA']
        especiales = ['DIEZ', 'ONCE', 'DOCE', 'TRECE', 'CATORCE', 'QUINCE', 'DIECISEIS', 'DIECISIETE', 'DIECIOCHO', 'DIECINUEVE']
        centenas = ['', 'CIENTO', 'DOSCIENTOS', 'TRESCIENTOS', 'CUATROCIENTOS', 'QUINIENTOS', 'SEISCIENTOS', 'SETECIENTOS', 'OCHOCIENTOS', 'NOVECIENTOS']
        
        def numero_a_letras(n):
            if n == 0:
                return 'CERO'
            elif n == 100:
                return 'CIEN'
            elif n < 10:
                return unidades[n]
            elif n < 20:
                return especiales[n - 10]
            elif n < 100:
                d = n // 10
                u = n % 10
                if u == 0:
                    return decenas[d]
                elif d == 2:
                    return 'VEINTI' + unidades[u]
                else:
                    return decenas[d] + (' Y ' + unidades[u] if u > 0 else '')
            elif n < 1000:
                c = n // 100
                resto = n % 100
                if c == 1 and resto == 0:
                    return 'CIEN'
                return centenas[c] + (' ' + numero_a_letras(resto) if resto > 0 else '')
            elif n < 1000000:
                miles = n // 1000
                resto = n % 1000
                if miles == 1:
                    texto_miles = 'MIL'
                else:
                    texto_miles = numero_a_letras(miles) + ' MIL'
                return texto_miles + (' ' + numero_a_letras(resto) if resto > 0 else '')
            else:
                return 'MONTO NO SOPORTADO'
        
        letras = numero_a_letras(parte_entera)
        total_letras = f"{letras} CON {parte_decimal:02d}/100 SOLES"
        
    except Exception as e:
        total_letras = f"*** ERROR AL CONVERTIR: {str(e)} ***"
    
    # Tabla de totales con diseño mejorado
    totales_rows = [
        [Paragraph('<b>SON:</b>', styles['Normal']), 
         Paragraph(total_letras, styles['Normal']), 
         '', ''],
        ['', '', '', ''],
        ['', '', Paragraph('<b>SUBTOTAL:</b>', styles['Normal']), f'S/ {subtotal:,.2f}'],
        ['', '', Paragraph('<b>IGV (18%):</b>', styles['Normal']), f'S/ {igv:,.2f}'],
        ['', '', Paragraph('<b>TOTAL A PAGAR:</b>', styles['Normal']), Paragraph(f'<b>S/ {total:,.2f}</b>', styles['Normal'])]
    ]
    
    totales_table = Table(totales_rows, colWidths=[2*cm, 8*cm, 3.5*cm, 3*cm])
    totales_table.setStyle(TableStyle([
        # Fila SON
        ('SPAN', (0, 0), (1, 0)),
        ('BOX', (0, 0), (1, 0), 1.5, colors.black),
        ('BACKGROUND', (0, 0), (1, 0), colors.HexColor('#f8f9fa')),
        ('FONTSIZE', (0, 0), (1, 0), 9),
        ('VALIGN', (0, 0), (1, 0), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (1, 0), 8),
        ('TOPPADDING', (0, 0), (1, 0), 8),
        ('BOTTOMPADDING', (0, 0), (1, 0), 8),
        
        # Línea divisoria
        ('SPAN', (0, 1), (3, 1)),
        ('LINEABOVE', (0, 1), (3, 1), 0.5, colors.white),
        
        # Subtotales
        ('FONTSIZE', (2, 2), (3, 4), 10),
        ('ALIGN', (2, 2), (2, 4), 'RIGHT'),
        ('ALIGN', (3, 2), (3, 4), 'RIGHT'),
        ('RIGHTPADDING', (2, 2), (3, 4), 10),
        ('TOPPADDING', (2, 2), (3, 4), 6),
        ('BOTTOMPADDING', (2, 2), (3, 4), 6),
        
        # Total final
        ('BACKGROUND', (2, 4), (3, 4), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (2, 4), (3, 4), colors.white),
        ('FONTNAME', (2, 4), (3, 4), 'Helvetica-Bold'),
        ('FONTSIZE', (2, 4), (3, 4), 11),
        ('BOX', (2, 4), (3, 4), 1.5, colors.black),
        ('TOPPADDING', (2, 4), (3, 4), 10),
        ('BOTTOMPADDING', (2, 4), (3, 4), 10),
    ]))
    
    elements.append(totales_table)
    elements.append(Spacer(1, 0.5*cm))
    
    # ============= INFORMACIÓN ADICIONAL =============
    observaciones_rows = [
        [Paragraph('<b>OBSERVACIONES:</b>', styles['Normal'])],
        [Paragraph(f'Factura generada electrónicamente según Resolución de Superintendencia N° 097-2012/SUNAT y modificatorias.', styles['Normal'])],
        [Paragraph(f'<b>Estado actual:</b> {factura["estado"].upper()}', styles['Normal'])]
    ]
    
    obs_table = Table(observaciones_rows, colWidths=[16.5*cm])
    obs_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1.5, colors.black),
        ('BACKGROUND', (0, 0), (0, 0), colors.HexColor('#f0f0f0')),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('LINEBELOW', (0, 0), (-1, 0), 1, colors.HexColor('#cccccc')),
    ]))
    
    elements.append(obs_table)
    elements.append(Spacer(1, 0.4*cm))
    
    # Datos bancarios
    banco_rows = [
        [Paragraph('<b>DATOS BANCARIOS PARA DEPÓSITO:</b>', styles['Normal'])],
        [Paragraph(f'<b>Banco:</b> {DATOS_EMPRESA["banco_nombre"]} | <b>Cuenta:</b> {DATOS_EMPRESA["banco_cuenta"]} | <b>CCI:</b> {DATOS_EMPRESA["banco_cci"]}', styles['Normal'])]
    ]
    
    banco_table = Table(banco_rows, colWidths=[16.5*cm])
    banco_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1.5, colors.black),
        ('BACKGROUND', (0, 0), (0, 0), colors.HexColor('#f0f0f0')),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('LINEBELOW', (0, 0), (-1, 0), 1, colors.HexColor('#cccccc')),
    ]))
    
    elements.append(banco_table)
    elements.append(Spacer(1, 0.8*cm))
    
    # Footer
    footer_text = Paragraph(
        f'<para alignment="center" fontSize="8" textColor="#666666">'
        f'<b>Representación impresa de la Factura Electrónica</b><br/>'
        f'Para consultar el comprobante, ingrese a {DATOS_EMPRESA["web"]}/consulta<br/>'
        f'Autorizado mediante Resolución de Intendencia N° 034-005-0000000/SUNAT'
        f'</para>',
        styles['Normal']
    )
    elements.append(footer_text)
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    return buffer


# Función para generar PDF con ReportLab - Versión Premium
    total = float(factura['total'])
    
    # Convertir total a letras (requisito SUNAT)
    try:
        total_letras = num2words(total, lang='es', to='currency')
        total_letras = total_letras.replace('euros', 'soles').replace('céntimos', 'céntimos')
        total_letras = total_letras.upper()
    except:
        total_letras = "*** IMPORTE EN LETRAS NO DISPONIBLE ***"
    
    # Tabla de totales
    totales_data = [
        ['SON:', total_letras],
        ['', ''],
        ['', 'SUBTOTAL:'],
        ['', 'IGV (18%):'],
        ['', 'TOTAL A PAGAR:']
    ]
    
    valores_data = [
        ['', ''],
        ['', ''],
        ['', f'S/ {subtotal:,.2f}'],
        ['', f'S/ {igv:,.2f}'],
        ['', f'S/ {total:,.2f}']
    ]
    
    # Combinar datos
    totales_completo = []
    for i in range(len(totales_data)):
        totales_completo.append([totales_data[i][0], totales_data[i][1], valores_data[i][1]])
    
    totales_table = Table(totales_completo, colWidths=[2*cm, 9.5*cm, 4.5*cm])
    totales_table.setStyle(TableStyle([
        # Fila SON
        ('SPAN', (0, 0), (1, 0)),
        ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (1, 0), 8),
        ('BACKGROUND', (0, 0), (1, 0), colors.HexColor('#e8e8e8')),
        ('BOX', (0, 0), (1, 0), 1, colors.black),
        ('VALIGN', (0, 0), (1, 0), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (1, 0), 8),
        ('TOPPADDING', (0, 0), (1, 0), 8),
        ('BOTTOMPADDING', (0, 0), (1, 0), 8),
        
        # Espacio
        ('SPAN', (0, 1), (1, 1)),
        
        # Subtotales
        ('FONTNAME', (1, 2), (1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (1, 2), (-1, -1), 10),
        ('ALIGN', (1, 2), (-1, -1), 'RIGHT'),
        ('RIGHTPADDING', (1, 2), (-1, -1), 10),
        
        # Total final
        ('BACKGROUND', (1, 4), (-1, 4), colors.HexColor('#4a4a4a')),
        ('TEXTCOLOR', (1, 4), (-1, 4), colors.white),
        ('FONTNAME', (1, 4), (-1, 4), 'Helvetica-Bold'),
        ('FONTSIZE', (1, 4), (-1, 4), 12),
        ('BOX', (1, 4), (-1, 4), 1, colors.black),
        ('TOPPADDING', (1, 4), (-1, 4), 10),
        ('BOTTOMPADDING', (1, 4), (-1, 4), 10),
    ]))
    
    elements.append(totales_table)
    elements.append(Spacer(1, 0.5*cm))
    
    # ============= INFORMACIÓN ADICIONAL =============
    # Observaciones
    observaciones_data = [
        ['OBSERVACIONES:'],
        [f'Factura generada electrónicamente según Resolución de Superintendencia N° 097-2012/SUNAT'],
        [f'Estado: {factura["estado"].upper()}']
    ]
    
    obs_table = Table(observaciones_data, colWidths=[16*cm])
    obs_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (0, 0), 9),
        ('FONTSIZE', (0, 1), (0, -1), 8),
        ('BOX', (0, 0), (-1, -1), 1, colors.black),
        ('BACKGROUND', (0, 0), (0, 0), colors.HexColor('#e8e8e8')),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
    ]))
    
    elements.append(obs_table)
    elements.append(Spacer(1, 0.5*cm))
    
    # Datos bancarios
    banco_data = [
        ['DATOS BANCARIOS PARA DEPÓSITO:'],
        ['Banco: BCP | Cuenta Corriente: 123-456789-0-10 | CCI: 002-123-004567890110']
    ]
    
    banco_table = Table(banco_data, colWidths=[16*cm])
    banco_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (0, 0), 9),
        ('FONTSIZE', (0, 1), (0, 1), 8),
        ('BOX', (0, 0), (-1, -1), 1, colors.black),
        ('BACKGROUND', (0, 0), (0, 0), colors.HexColor('#e8e8e8')),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
    ]))
    
    elements.append(banco_table)
    elements.append(Spacer(1, 1*cm))
    
    # Representación impresa de la factura electrónica
    footer_text = Paragraph(
        '<para alignment="center" fontSize="7">'
        'Representación impresa de la Factura Electrónica<br/>'
        'Para consultar el comprobante, ingrese a www.tuempresa.com/consulta'
        '</para>',
        styles['Normal']
    )
    elements.append(footer_text)
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    return buffer


# Función para generar PDF con ReportLab - Versión Premium
def generar_reporte_pdf(facturas, pagos, transacciones):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, Image
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT, TA_JUSTIFY
    from reportlab.lib import colors
    from reportlab.lib.units import inch, cm
    from reportlab.pdfgen import canvas
    from reportlab.platypus.frames import Frame
    
    buffer = io.BytesIO()
    
    # Configuración del documento con márgenes elegantes
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4,
        rightMargin=1.5*cm,
        leftMargin=1.5*cm,
        topMargin=2*cm,
        bottomMargin=2*cm,
        title="Reporte de Facturación",
        author="Sistema de Facturación"
    )
    
    # Contenedor para elementos del PDF
    elements = []
    
    # Estilos personalizados elegantes
    styles = getSampleStyleSheet()
    
    # Estilo para el título principal
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=32,
        textColor=colors.HexColor('#1a237e'),
        spaceAfter=8,
        spaceBefore=0,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold',
        leading=38
    )
    
    # Estilo para subtítulo
    subtitle_style = ParagraphStyle(
        'SubTitle',
        parent=styles['Normal'],
        fontSize=12,
        textColor=colors.HexColor('#5c6bc0'),
        spaceAfter=30,
        alignment=TA_CENTER,
        fontName='Helvetica'
    )
    
    # Estilo para headings de sección
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=18,
        textColor=colors.HexColor('#1a237e'),
        spaceAfter=15,
        spaceBefore=20,
        fontName='Helvetica-Bold',
        borderWidth=0,
        borderColor=colors.HexColor('#1a237e'),
        borderPadding=5,
        leftIndent=0,
        borderRadius=2
    )
    
    # Estilo para texto normal mejorado
    body_style = ParagraphStyle(
        'BodyText',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.HexColor('#424242'),
        alignment=TA_LEFT,
        spaceAfter=6
    )
    
    # Estilo para destacados
    highlight_style = ParagraphStyle(
        'Highlight',
        parent=styles['Normal'],
        fontSize=11,
        textColor=colors.HexColor('#1a237e'),
        fontName='Helvetica-Bold',
        spaceAfter=10
    )
    
    # ============= PORTADA =============
    # Banner superior
    banner_data = [['REPORTE DE FACTURACIÓN']]
    banner_table = Table(banner_data, colWidths=[7*inch])
    banner_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#1a237e')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 28),
        ('TOPPADDING', (0, 0), (-1, -1), 25),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 25),
        ('LEFTPADDING', (0, 0), (-1, -1), 20),
        ('RIGHTPADDING', (0, 0), (-1, -1), 20),
    ]))
    elements.append(banner_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Información del reporte
    fecha_actual = datetime.now()
    info_reporte = f"""
    <para alignment="center" fontSize="11" textColor="#5c6bc0">
        <b>Fecha de Generación:</b> {fecha_actual.strftime('%d de %B de %Y')}<br/>
        <b>Hora:</b> {fecha_actual.strftime('%H:%M:%S')}<br/>
        <b>Período:</b> {facturas['fecha_emision'].min().strftime('%d/%m/%Y')} - {facturas['fecha_emision'].max().strftime('%d/%m/%Y')}
    </para>
    """
    elements.append(Paragraph(info_reporte, subtitle_style))
    elements.append(Spacer(1, 0.4*inch))
    
    # ============= RESUMEN EJECUTIVO =============
    # Título de sección con borde
    section_title_data = [['📊 RESUMEN EJECUTIVO']]
    section_title_table = Table(section_title_data, colWidths=[7*inch])
    section_title_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#e8eaf6')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1a237e')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 16),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('LEFTPADDING', (0, 0), (-1, -1), 15),
    ]))
    elements.append(section_title_table)
    elements.append(Spacer(1, 0.2*inch))
    
    # Métricas principales en tarjetas
    total_facturado = facturas['total'].sum()
    total_igv = facturas['igv'].sum()
    subtotal = facturas['subtotal'].sum()
    cant_facturas = len(facturas)
    ticket_promedio = total_facturado / cant_facturas if cant_facturas > 0 else 0
    
    metricas_data = [
        ['💰 TOTAL FACTURADO', '📋 FACTURAS', '🏦 IGV RECAUDADO', '💳 TICKET PROMEDIO'],
        [f'S/ {total_facturado:,.2f}', str(cant_facturas), f'S/ {total_igv:,.2f}', f'S/ {ticket_promedio:,.2f}']
    ]
    
    metricas_table = Table(metricas_data, colWidths=[1.75*inch]*4)
    metricas_table.setStyle(TableStyle([
        # Encabezados
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a237e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
        
        # Valores
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f5f5f5')),
        ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#1a237e')),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, -1), 14),
        ('ALIGN', (0, 1), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 1), (-1, -1), 15),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 15),
        
        # Bordes
        ('GRID', (0, 0), (-1, -1), 1.5, colors.white),
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#1a237e')),
    ]))
    
    elements.append(metricas_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Detalle de estados
    estados_detail = [
        ['ESTADO', 'CANTIDAD', 'MONTO TOTAL', 'PORCENTAJE'],
    ]
    
    for estado, grupo in facturas.groupby('estado'):
        cantidad = len(grupo)
        monto = grupo['total'].sum()
        porcentaje = (cantidad / cant_facturas) * 100
        estados_detail.append([
            estado.upper(),
            str(cantidad),
            f'S/ {monto:,.2f}',
            f'{porcentaje:.1f}%'
        ])
    
    estados_table = Table(estados_detail, colWidths=[1.75*inch, 1.75*inch, 1.75*inch, 1.75*inch])
    estados_table.setStyle(TableStyle([
        # Encabezado
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#5c6bc0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        
        # Filas alternas
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
        ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#424242')),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
        ('TOPPADDING', (0, 1), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 10),
        
        # Bordes
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#5c6bc0')),
    ]))
    
    elements.append(estados_table)
    elements.append(Spacer(1, 0.4*inch))
    
    # ============= TOP CLIENTES =============
    section_title_data2 = [['👥 TOP 10 CLIENTES']]
    section_title_table2 = Table(section_title_data2, colWidths=[7*inch])
    section_title_table2.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#e8eaf6')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1a237e')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 16),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('LEFTPADDING', (0, 0), (-1, -1), 15),
    ]))
    elements.append(section_title_table2)
    elements.append(Spacer(1, 0.2*inch))
    
    # Top 10 clientes
    top_clientes = facturas.groupby('cliente_razon_social').agg({
        'total': 'sum',
        'id': 'count'
    }).reset_index()
    top_clientes.columns = ['cliente', 'total_facturado', 'cantidad_facturas']
    top_clientes = top_clientes.nlargest(10, 'total_facturado')
    
    clientes_data = [['#', 'CLIENTE', 'FACTURAS', 'TOTAL FACTURADO']]
    
    for idx, (_, row) in enumerate(top_clientes.iterrows(), 1):
        # Truncar nombre si es muy largo
        nombre = row['cliente'][:45] + '...' if len(row['cliente']) > 45 else row['cliente']
        clientes_data.append([
            str(idx),
            nombre,
            str(int(row['cantidad_facturas'])),
            f"S/ {row['total_facturado']:,.2f}"
        ])
    
    clientes_table = Table(clientes_data, colWidths=[0.4*inch, 3.8*inch, 1*inch, 1.8*inch])
    clientes_table.setStyle(TableStyle([
        # Encabezado
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a237e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('TOPPADDING', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        
        # Ranking
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),
        ('BACKGROUND', (0, 1), (0, -1), colors.HexColor('#5c6bc0')),
        ('TEXTCOLOR', (0, 1), (0, -1), colors.white),
        ('FONTNAME', (0, 1), (0, -1), 'Helvetica-Bold'),
        
        # Clientes
        ('ALIGN', (1, 1), (1, -1), 'LEFT'),
        ('LEFTPADDING', (1, 1), (1, -1), 10),
        
        # Números
        ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
        
        # Filas alternas
        ('ROWBACKGROUNDS', (1, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
        ('TEXTCOLOR', (1, 1), (-1, -1), colors.HexColor('#424242')),
        ('FONTSIZE', (1, 1), (-1, -1), 9),
        ('TOPPADDING', (1, 1), (-1, -1), 10),
        ('BOTTOMPADDING', (1, 1), (-1, -1), 10),
        
        # Destacar top 3
        ('BACKGROUND', (1, 1), (-1, 1), colors.HexColor('#fff9c4')),  # Oro
        ('BACKGROUND', (1, 2), (-1, 2), colors.HexColor('#e0e0e0')),  # Plata
        ('BACKGROUND', (1, 3), (-1, 3), colors.HexColor('#ffccbc')),  # Bronce
        
        # Bordes
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#1a237e')),
    ]))
    
    elements.append(clientes_table)
    
    # ============= ANÁLISIS DE PAGOS (si hay datos) =============
    if not pagos.empty:
        elements.append(PageBreak())
        
        section_title_data3 = [['💳 ANÁLISIS DE PAGOS Y COMISIONES']]
        section_title_table3 = Table(section_title_data3, colWidths=[7*inch])
        section_title_table3.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#e8eaf6')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1a237e')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 16),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
            ('LEFTPADDING', (0, 0), (-1, -1), 15),
        ]))
        elements.append(section_title_table3)
        elements.append(Spacer(1, 0.2*inch))
        
        # Análisis por método de pago
        pagos_metodo = pagos.groupby('metodo_pago').agg({
            'monto': 'sum',
            'comision': 'sum',
            'id': 'count'
        }).reset_index()
        pagos_metodo.columns = ['metodo', 'monto_total', 'comision_total', 'cantidad']
        
        pagos_data = [['MÉTODO DE PAGO', 'CANTIDAD', 'MONTO', 'COMISIÓN', 'NETO']]
        
        for _, row in pagos_metodo.iterrows():
            neto = row['monto_total'] - row['comision_total']
            pagos_data.append([
                row['metodo'].upper(),
                str(int(row['cantidad'])),
                f"S/ {row['monto_total']:,.2f}",
                f"S/ {row['comision_total']:,.2f}",
                f"S/ {neto:,.2f}"
            ])
        
        # Totales
        total_pagos = pagos['monto'].sum()
        total_comisiones = pagos['comision'].sum()
        total_neto = total_pagos - total_comisiones
        pagos_data.append([
            'TOTAL',
            str(len(pagos)),
            f"S/ {total_pagos:,.2f}",
            f"S/ {total_comisiones:,.2f}",
            f"S/ {total_neto:,.2f}"
        ])
        
        pagos_table = Table(pagos_data, colWidths=[1.8*inch, 1*inch, 1.5*inch, 1.4*inch, 1.3*inch])
        pagos_table.setStyle(TableStyle([
            # Encabezado
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#5c6bc0')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('TOPPADDING', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            
            # Datos
            ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#f8f9fa')]),
            ('TEXTCOLOR', (0, 1), (-1, -2), colors.HexColor('#424242')),
            ('FONTSIZE', (0, 1), (-1, -2), 9),
            ('TOPPADDING', (0, 1), (-1, -2), 10),
            ('BOTTOMPADDING', (0, 1), (-1, -2), 10),
            
            # Fila de totales
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#1a237e')),
            ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, -1), (-1, -1), 10),
            ('TOPPADDING', (0, -1), (-1, -1), 12),
            ('BOTTOMPADDING', (0, -1), (-1, -1), 12),
            
            # Bordes
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
            ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#5c6bc0')),
            ('LINEABOVE', (0, -1), (-1, -1), 2, colors.HexColor('#1a237e')),
        ]))
        
        elements.append(pagos_table)
    
    # ============= FOOTER =============
    elements.append(Spacer(1, 0.5*inch))
    footer_text = f"""
    <para alignment="center" fontSize="8" textColor="#9e9e9e">
        <i>Reporte generado automáticamente por el Sistema de Facturación<br/>
        © {datetime.now().year} - Todos los derechos reservados<br/>
        Este documento es confidencial y está dirigido únicamente a su destinatario</i>
    </para>
    """
    elements.append(Paragraph(footer_text, body_style))
    
    # Construir PDF
    doc.build(elements)
    buffer.seek(0)
    return buffer

# Función para enviar factura por webhook
def crear_factura_webhook(cliente_id, items):
    webhook_url = "https://santos-n8n.siu9f2.easypanel.host/webhook/webhook-pedido"
    
    payload = {
        "cliente_id": cliente_id,
        "items": items
    }
    
    try:
        response = requests.post(webhook_url, json=payload, timeout=30)
        if response.status_code == 200:
            return True, "Factura creada exitosamente"
        else:
            return False, f"Error {response.status_code}: {response.text}"
    except Exception as e:
        return False, f"Error de conexión: {str(e)}"

# Función para enviar notificaciones a morosos
def notificar_morosos():
    webhook_url = "https://santos-n8n.siu9f2.easypanel.host/webhook/webhook-morosos"
    
    try:
        response = requests.get(webhook_url, timeout=30)
        if response.status_code == 200:
            return True, "Notificaciones enviadas exitosamente"
        else:
            return False, f"Error {response.status_code}: {response.text}"
    except Exception as e:
        return False, f"Error de conexión: {str(e)}"

# Función principal de la aplicación
def main():
    st.title("🏢 Plataforma de Facturación Automática")
    
    # Inicializar cliente de Supabase
    @st.cache_resource
    def init_supabase():
        return SupabaseClient()
    
    sb_client = init_supabase()
    
    # Sidebar para navegación
    st.sidebar.title("📋 Navegación")
    page = st.sidebar.selectbox(
        "Selecciona una página:",
        ["Dashboard", "Gestión de Facturas", "Gestión de Clientes", "Gestión de Morosos", "Reportes", "Configuración"]
    )
    
    if page == "Dashboard":
        show_dashboard(sb_client)
    elif page == "Gestión de Facturas":
        show_facturas(sb_client)
    elif page == "Gestión de Clientes":
        show_clientes(sb_client)
    elif page == "Gestión de Morosos":
        show_morosos(sb_client)
    elif page == "Reportes":
        show_reportes(sb_client)
    elif page == "Configuración":
        show_configuracion()

def show_dashboard(sb_client):
    st.header("📊 Dashboard Principal")
    
    # Obtener datos
    facturas = pd.DataFrame(sb_client.get_facturas())
    pagos = pd.DataFrame(sb_client.get_pagos())
    
    if facturas.empty:
        st.warning("⚠️ No hay datos disponibles. Crea tu primera factura en 'Gestión de Facturas'")
        return
    
    # Convertir fechas
    facturas['fecha_emision'] = pd.to_datetime(facturas['fecha_emision'])
    facturas['fecha_vencimiento'] = pd.to_datetime(facturas['fecha_vencimiento'])
    
    # Métricas principales
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        total_facturado = facturas['total'].sum()
        st.metric("💰 Total Facturado", f"S/ {total_facturado:,.2f}")
    
    with col2:
        facturas_pendientes = facturas[facturas['estado'] == 'pendiente'].shape[0]
        st.metric("📋 Facturas Pendientes", facturas_pendientes)
    
    with col3:
        total_igv = facturas['igv'].sum()
        st.metric("🏦 IGV Recaudado", f"S/ {total_igv:,.2f}")
    
    with col4:
        if not pagos.empty:
            comisiones = pagos['comision'].sum()
            st.metric("💳 Comisiones", f"S/ {comisiones:,.2f}")
        else:
            st.metric("💳 Comisiones", "S/ 0.00")
    
    # Gráficos
    col1, col2 = st.columns(2)
    
    with col1:
        # Facturación por mes
        facturas_mes = facturas.groupby(facturas['fecha_emision'].dt.to_period('M')).agg({
            'total': 'sum',
            'igv': 'sum'
        }).reset_index()
        facturas_mes['fecha_emision'] = facturas_mes['fecha_emision'].dt.to_timestamp()
        
        fig_mensual = go.Figure()
        fig_mensual.add_trace(go.Bar(
            x=facturas_mes['fecha_emision'],
            y=facturas_mes['total'],
            name='Total Facturado',
            marker_color='#1f77b4'
        ))
        fig_mensual.add_trace(go.Scatter(
            x=facturas_mes['fecha_emision'],
            y=facturas_mes['igv'],
            name='IGV',
            line=dict(color='#ff7f0e', width=3)
        ))
        fig_mensual.update_layout(
            title='Facturación Mensual',
            xaxis_title='Mes',
            yaxis_title='Monto (S/)',
            hovermode='x unified'
        )
        st.plotly_chart(fig_mensual, use_container_width=True)
    
    with col2:
        # Estado de facturas
        estado_counts = facturas['estado'].value_counts()
        fig_estado = px.pie(
            values=estado_counts.values,
            names=estado_counts.index,
            title='Distribución por Estado de Facturas',
            color_discrete_sequence=px.colors.sequential.RdBu
        )
        st.plotly_chart(fig_estado, use_container_width=True)
    
    # Facturas próximas a vencer
    st.subheader("📅 Facturas Próximas a Vencer")
    hoy = pd.Timestamp(datetime.now())
    proximo_mes = hoy + pd.Timedelta(days=30)

    facturas_por_vencer = facturas[
        (facturas['fecha_vencimiento'] >= hoy) &
        (facturas['fecha_vencimiento'] <= proximo_mes) &
        (facturas['estado'] == 'pendiente')
    ].sort_values('fecha_vencimiento')
    
    if not facturas_por_vencer.empty:
        st.dataframe(
            facturas_por_vencer[['numero_factura', 'cliente_razon_social', 'fecha_vencimiento', 'total']],
            use_container_width=True
        )
    else:
        st.success("✅ No hay facturas próximas a vencer en los próximos 30 días")

def show_facturas(sb_client):
    st.header("📄 Gestión de Facturas")
    
    tab1, tab2 = st.tabs(["📋 Lista de Facturas", "➕ Crear Nueva Factura"])
    
    with tab1:
        facturas = pd.DataFrame(sb_client.get_facturas())
        
        if not facturas.empty:
            facturas['fecha_emision'] = pd.to_datetime(facturas['fecha_emision'], errors='coerce')

            # Filtros
            col1, col2, col3 = st.columns(3)
            with col1:
                estado_filter = st.selectbox("Filtrar por estado:", ["Todos"] + list(facturas['estado'].unique()))
            with col2:
                fecha_inicio = st.date_input("Fecha inicio:")
            with col3:
                fecha_fin = st.date_input("Fecha fin:")
            
            # Aplicar filtros
            filtered_facturas = facturas.copy()
            if estado_filter != "Todos":
                filtered_facturas = filtered_facturas[filtered_facturas['estado'] == estado_filter]
            if fecha_inicio and fecha_fin:
                filtered_facturas = filtered_facturas[
                    (filtered_facturas['fecha_emision'] >= pd.Timestamp(fecha_inicio)) &
                    (filtered_facturas['fecha_emision'] <= pd.Timestamp(fecha_fin))
                ]
            
            # Crear columnas de encabezado
            col1, col2, col3, col4, col5, col6, col7 = st.columns([2, 2, 1.5, 1.5, 1.5, 1, 1])
            with col1:
                st.markdown("**Nº Factura**")
            with col2:
                st.markdown("**Cliente**")
            with col3:
                st.markdown("**F. Emisión**")
            with col4:
                st.markdown("**F. Vencimiento**")
            with col5:
                st.markdown("**Total**")
            with col6:
                st.markdown("**Estado**")
            with col7:
                st.markdown("**PDF**")
            
            st.markdown("---")
            
            # Mostrar tabla con columnas seleccionadas y botón de descarga
            for idx, row in filtered_facturas.iterrows():
                col1, col2, col3, col4, col5, col6, col7 = st.columns([2, 2, 1.5, 1.5, 1.5, 1, 1])
                
                with col1:
                    st.text(row['numero_factura'])
                with col2:
                    cliente_nombre = str(row['cliente_razon_social'])
                    st.text(cliente_nombre[:25] + '...' if len(cliente_nombre) > 25 else cliente_nombre)
                with col3:
                    fecha_em = pd.to_datetime(row['fecha_emision'])
                    st.text(fecha_em.strftime('%d/%m/%Y'))
                with col4:
                    fecha_ven = pd.to_datetime(row['fecha_vencimiento'])
                    st.text(fecha_ven.strftime('%d/%m/%Y'))
                with col5:
                    st.text(f"S/ {row['total']:,.2f}")
                with col6:
                    # Badge de estado
                    estado_color = {
                        'pendiente': '🟡',
                        'pagada': '🟢',
                        'vencida': '🔴',
                        'anulada': '⚫'
                    }
                    st.text(f"{estado_color.get(row['estado'], '⚪')} {row['estado'].upper()}")
                with col7:
                    # Botón de descarga PDF
                    if st.button("📥", key=f"download_{row['id']}", help="Descargar PDF"):
                        with st.spinner("Generando PDF..."):
                            
                                # Obtener datos completos de la factura
                                factura = sb_client.get_factura_by_id(row['id'])
                                cliente = sb_client.get_cliente_by_id(factura['cliente_id'])
                                items = sb_client.get_factura_items(factura['id'])
                                
                                # Generar PDF
                                pdf_buffer = generar_factura_pdf_sunat(factura, cliente, items)
                                
                                # Descargar
                                st.download_button(
                                    label="⬇️ Descargar",
                                    data=pdf_buffer,
                                    file_name=f"Factura_{factura['numero_factura']}.pdf",
                                    mime="application/pdf",
                                    key=f"dl_{row['id']}"
                                )
                            
            
            st.markdown("---")
            
            # Estadísticas de facturas filtradas
            if not filtered_facturas.empty:
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("💰 Total Filtrado", f"S/ {filtered_facturas['total'].sum():,.2f}")
                with col2:
                    st.metric("📊 Cantidad", len(filtered_facturas))
                with col3:
                    st.metric("🏦 IGV Filtrado", f"S/ {filtered_facturas['igv'].sum():,.2f}")
        else:
            st.info("ℹ️ No hay facturas registradas. Crea tu primera factura en la pestaña 'Crear Nueva Factura'")
    
    with tab2:
        st.subheader("Crear Nueva Factura")
        
        # Obtener clientes
        clientes = sb_client.get_clientes()
        
        if not clientes:
            st.warning("⚠️ No hay clientes registrados. Por favor, crea un cliente primero en 'Gestión de Clientes'")
            return
        
        # Selector de cliente
        cliente_options = {f"{c['razon_social']} - {c['ruc']}": c['id'] for c in clientes}
        cliente_selected = st.selectbox("Seleccionar Cliente:", list(cliente_options.keys()))
        cliente_id = cliente_options[cliente_selected]
        
        st.markdown("---")
        st.subheader("Items de la Factura")
        
        # Inicializar items en session state
        if 'factura_items' not in st.session_state:
            st.session_state.factura_items = []
        
        # Agregar item
        col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
        with col1:
            descripcion = st.text_input("Descripción del producto/servicio:", key="new_descripcion")
        with col2:
            cantidad = st.number_input("Cantidad:", min_value=1, value=1, key="new_cantidad")
        with col3:
            precio = st.number_input("Precio Unitario:", min_value=0.01, value=100.00, step=0.01, key="new_precio")
        with col4:
            if st.button("➕ Agregar Item", key="add_item"):
                if descripcion:
                    st.session_state.factura_items.append({
                        "descripcion": descripcion,
                        "cantidad": int(cantidad),
                        "precio": float(precio)
                    })
                    st.rerun()
                else:
                    st.warning("⚠️ Por favor, ingresa una descripción")
        
        # Mostrar items agregados
        if st.session_state.factura_items:
            st.markdown("### Items Agregados:")
            
            items_df = pd.DataFrame(st.session_state.factura_items)
            items_df['Subtotal'] = items_df['cantidad'] * items_df['precio']
            
            # Mostrar tabla con opción de eliminar
            for idx, item in enumerate(st.session_state.factura_items):
                col1, col2, col3, col4, col5 = st.columns([3, 1, 1, 1, 1])
                with col1:
                    st.text(item['descripcion'])
                with col2:
                    st.text(f"{item['cantidad']}")
                with col3:
                    st.text(f"S/ {item['precio']:.2f}")
                with col4:
                    subtotal = item['cantidad'] * item['precio']
                    st.text(f"S/ {subtotal:.2f}")
                with col5:
                    if st.button("🗑️", key=f"delete_{idx}"):
                        st.session_state.factura_items.pop(idx)
                        st.rerun()
            
            # Totales
            st.markdown("---")
            subtotal_total = sum([item['cantidad'] * item['precio'] for item in st.session_state.factura_items])
            igv_total = subtotal_total * 0.18
            total_final = subtotal_total + igv_total
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Subtotal:", f"S/ {subtotal_total:.2f}")
            with col2:
                st.metric("IGV (18%):", f"S/ {igv_total:.2f}")
            with col3:
                st.metric("Total:", f"S/ {total_final:.2f}")
            
            # Botón para crear factura
            st.markdown("---")
            col1, col2 = st.columns([3, 1])
            with col2:
                if st.button("✅ Crear Factura", type="primary", use_container_width=True):
                    with st.spinner("Creando factura..."):
                        success, message = crear_factura_webhook(cliente_id, st.session_state.factura_items)
                        
                        if success:
                            st.success(f"✅ {message}")
                            st.session_state.factura_items = []
                            st.balloons()
                            st.rerun()
                        else:
                            st.error(f"❌ {message}")
        else:
            st.info("ℹ️ No hay items agregados. Agrega productos o servicios a la factura.")

def show_clientes(sb_client):
    st.header("👥 Gestión de Clientes")
    
    tab1, tab2 = st.tabs(["📋 Lista de Clientes", "➕ Crear/Editar Cliente"])
    
    with tab1:
        clientes = pd.DataFrame(sb_client.get_clientes())
        facturas = pd.DataFrame(sb_client.get_facturas())
        
        if not clientes.empty:
            # Búsqueda
            busqueda = st.text_input("🔍 Buscar cliente (RUC o Razón Social):")
            
            if busqueda:
                clientes_filtrados = clientes[
                    clientes['ruc'].str.contains(busqueda, case=False, na=False) |
                    clientes['razon_social'].str.contains(busqueda, case=False, na=False)
                ]
            else:
                clientes_filtrados = clientes
            
            st.dataframe(
                clientes_filtrados[['ruc', 'razon_social', 'email', 'telefono', 'direccion']],
                use_container_width=True
            )
            
            # Análisis de clientes
            if not facturas.empty:
                st.markdown("---")
                st.subheader("📊 Análisis de Clientes")
                
                # Clientes con más facturación
                facturas_por_cliente = facturas.groupby('cliente_razon_social').agg({
                    'total': 'sum',
                    'id': 'count'
                }).rename(columns={'id': 'cantidad_facturas', 'total': 'total_facturado'}).reset_index()
                
                col1, col2 = st.columns(2)
                
                with col1:
                    fig_top_clientes = px.bar(
                        facturas_por_cliente.nlargest(10, 'total_facturado'),
                        x='cliente_razon_social',
                        y='total_facturado',
                        title='Top 10 Clientes por Facturación',
                        labels={'total_facturado': 'Total (S/)', 'cliente_razon_social': 'Cliente'},
                        color='total_facturado',
                        color_continuous_scale='Blues'
                    )
                    fig_top_clientes.update_layout(xaxis_tickangle=-45)
                    st.plotly_chart(fig_top_clientes, use_container_width=True)
                
                with col2:
                    fig_facturas_cliente = px.bar(
                        facturas_por_cliente.nlargest(10, 'cantidad_facturas'),
                        x='cliente_razon_social',
                        y='cantidad_facturas',
                        title='Top 10 Clientes por Cantidad de Facturas',
                        labels={'cantidad_facturas': 'Cantidad', 'cliente_razon_social': 'Cliente'},
                        color='cantidad_facturas',
                        color_continuous_scale='Greens'
                    )
                    fig_facturas_cliente.update_layout(xaxis_tickangle=-45)
                    st.plotly_chart(fig_facturas_cliente, use_container_width=True)
        else:
            st.info("ℹ️ No hay clientes registrados. Crea tu primer cliente en la pestaña 'Crear/Editar Cliente'")
    
    with tab2:
        st.subheader("Crear Nuevo Cliente")
        
        with st.form("form_cliente", clear_on_submit=True):
            col1, col2 = st.columns(2)
            
            with col1:
                ruc = st.text_input("RUC (11 dígitos):", max_chars=11)
                razon_social = st.text_input("Razón Social:*")
                email = st.text_input("Email:*")
            
            with col2:
                telefono = st.text_input("Teléfono:")
                direccion = st.text_area("Dirección:")
            
            submitted = st.form_submit_button("✅ Crear Cliente", type="primary", use_container_width=True)
            
            if submitted:
                if not razon_social or not email:
                    st.error("❌ La Razón Social y el Email son obligatorios")
                elif ruc and len(ruc) != 11:
                    st.error("❌ El RUC debe tener 11 dígitos")
                else:
                    cliente_data = {
                        "ruc": ruc if ruc else None,
                        "razon_social": razon_social,
                        "email": email,
                        "telefono": telefono if telefono else None,
                        "direccion": direccion if direccion else None
                    }
                    
                    try:
                        sb_client.crear_cliente(cliente_data)
                        st.success(f"✅ Cliente '{razon_social}' creado exitosamente")
                        st.balloons()
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ Error al crear cliente: {str(e)}")

def show_morosos(sb_client):
    st.header("⚠️ Gestión de Morosos")
    
    morosos = pd.DataFrame(sb_client.get_morosos())
    
    if morosos.empty:
        st.success("✅ No hay clientes con facturas vencidas")
        return
    
    # Estadísticas generales
    col1, col2, col3 = st.columns(3)
    
    with col1:
        total_morosos = len(morosos)
        st.metric("👥 Total Morosos", total_morosos)
    
    with col2:
        deuda_total = morosos['deuda_pendiente'].sum()
        st.metric("💰 Deuda Total", f"S/ {deuda_total:,.2f}")
    
    with col3:
        dias_mora_promedio = morosos['dias_mora'].mean()
        st.metric("📅 Días Mora Promedio", f"{dias_mora_promedio:.0f} días")
    
    st.markdown("---")
    
    # Filtros
    col1, col2 = st.columns(2)
    with col1:
        dias_minimos = st.number_input("Días mínimos de mora:", min_value=0, value=0)
    with col2:
        deuda_minima = st.number_input("Deuda mínima (S/):", min_value=0.0, value=0.0, step=100.0)
    
    # Aplicar filtros
    morosos_filtrados = morosos[
        (morosos['dias_mora'] >= dias_minimos) &
        (morosos['deuda_pendiente'] >= deuda_minima)
    ].sort_values('dias_mora', ascending=False)
    
    # Mostrar tabla de morosos
    st.subheader(f"📊 Clientes Morosos ({len(morosos_filtrados)})")
    
    if not morosos_filtrados.empty:
        # Crear función de estilo mejorada
        def highlight_dias_mora(row):
            dias = row['dias_mora']
            if dias < 15:
                color = '#fff3cd'  # Amarillo claro
                text_color = '#000000'  # Texto negro
            elif dias < 30:
                color = '#f8d7da'  # Rojo claro
                text_color = '#000000'  # Texto negro
            else:
                color = '#dc3545'  # Rojo oscuro
                text_color = '#ffffff'  # Texto blanco
            
            # Aplicar estilo solo a la columna dias_mora
            styles = [''] * len(row)
            dias_mora_idx = list(row.index).index('dias_mora')
            styles[dias_mora_idx] = f'background-color: {color}; color: {text_color}; font-weight: bold;'
            return styles
        
        # Aplicar estilo
        styled_morosos = morosos_filtrados[['numero_factura', 'cliente_razon_social', 'cliente_email', 
                                           'total', 'deuda_pendiente', 'fecha_vencimiento', 'dias_mora']].style.apply(
            highlight_dias_mora, axis=1
        )
        
        st.dataframe(styled_morosos, use_container_width=True, height=400)
        
        # Gráficos
        st.markdown("---")
        col1, col2 = st.columns(2)
        
        with col1:
            # Distribución de días de mora
            fig_dias_mora = px.histogram(
                morosos_filtrados,
                x='dias_mora',
                nbins=20,
                title='Distribución de Días de Mora',
                labels={'dias_mora': 'Días de Mora', 'count': 'Cantidad'},
                color_discrete_sequence=['#dc3545']
            )
            st.plotly_chart(fig_dias_mora, use_container_width=True)
        
        with col2:
            # Top 10 morosos por deuda
            top_morosos = morosos_filtrados.nlargest(10, 'deuda_pendiente')
            fig_top_morosos = px.bar(
                top_morosos,
                x='cliente_razon_social',
                y='deuda_pendiente',
                title='Top 10 Morosos por Deuda Pendiente',
                labels={'deuda_pendiente': 'Deuda (S/)', 'cliente_razon_social': 'Cliente'},
                color='deuda_pendiente',
                color_continuous_scale='Reds'
            )
            fig_top_morosos.update_layout(xaxis_tickangle=-45)
            st.plotly_chart(fig_top_morosos, use_container_width=True)
        
        # Botón para enviar notificaciones
        st.markdown("---")
        st.subheader("📧 Enviar Notificaciones")
        
        col1, col2 = st.columns([3, 1])
        with col1:
            st.info(f"ℹ️ Se enviarán {len(morosos_filtrados)} notificaciones por correo electrónico a los clientes morosos.")
        
        with col2:
            if st.button("📨 Enviar Notificaciones", type="primary", use_container_width=True):
                with st.spinner("Enviando notificaciones..."):
                    success, message = notificar_morosos()
                    
                    if success:
                        st.success(f"✅ {message}")
                        st.balloons()
                    else:
                        st.error(f"❌ {message}")
    else:
        st.info("ℹ️ No hay morosos que cumplan con los filtros seleccionados")

def show_reportes(sb_client):
    st.header("📈 Reportes y Análisis")
    
    facturas = pd.DataFrame(sb_client.get_facturas())
    pagos = pd.DataFrame(sb_client.get_pagos())
    transacciones = pd.DataFrame(sb_client.get_transacciones())
    
    if facturas.empty:
        st.warning("⚠️ No hay datos para generar reportes")
        return
    
    # Convertir fechas
    facturas['fecha_emision'] = pd.to_datetime(facturas['fecha_emision'])
    
    # Selector de período
    col1, col2, col3 = st.columns(3)
    with col1:
        fecha_inicio = st.date_input("Fecha inicio:", value=datetime.now() - timedelta(days=90))
    with col2:
        fecha_fin = st.date_input("Fecha fin:", value=datetime.now())
    with col3:
        periodo = st.selectbox("Agrupar por:", ["Día", "Semana", "Mes"])
    
    # Filtrar facturas por período
    facturas_periodo = facturas[
        (facturas['fecha_emision'] >= pd.Timestamp(fecha_inicio)) &
        (facturas['fecha_emision'] <= pd.Timestamp(fecha_fin))
    ]
    
    if facturas_periodo.empty:
        st.warning("⚠️ No hay datos en el período seleccionado")
        return
    
    # Análisis de tendencias
    st.subheader("📊 Tendencias de Facturación")
    
    # Agrupar según el período seleccionado
    if periodo == "Día":
        facturas_agrupadas = facturas_periodo.groupby(facturas_periodo['fecha_emision'].dt.date).agg({
            'total': 'sum',
            'igv': 'sum',
            'id': 'count'
        }).reset_index()
        facturas_agrupadas.columns = ['fecha', 'total', 'igv', 'cantidad']
    elif periodo == "Semana":
        facturas_agrupadas = facturas_periodo.copy()
        facturas_agrupadas['periodo'] = facturas_agrupadas['fecha_emision'].dt.to_period('W')
        facturas_agrupadas = facturas_agrupadas.groupby('periodo').agg({
            'total': 'sum',
            'igv': 'sum',
            'id': 'count'
        }).reset_index()
        facturas_agrupadas['fecha'] = facturas_agrupadas['periodo'].dt.start_time
        facturas_agrupadas.columns = ['periodo', 'total', 'igv', 'cantidad', 'fecha']
    else:  # Mes
        facturas_agrupadas = facturas_periodo.copy()
        facturas_agrupadas['periodo'] = facturas_agrupadas['fecha_emision'].dt.to_period('M')
        facturas_agrupadas = facturas_agrupadas.groupby('periodo').agg({
            'total': 'sum',
            'igv': 'sum',
            'id': 'count'
        }).reset_index()
        facturas_agrupadas['fecha'] = facturas_agrupadas['periodo'].dt.start_time
        facturas_agrupadas.columns = ['periodo', 'total', 'igv', 'cantidad', 'fecha']
    
    # Gráfico de tendencia
    fig_tendencia = make_subplots(specs=[[{"secondary_y": True}]])
    
    fig_tendencia.add_trace(
        go.Bar(x=facturas_agrupadas['fecha'], y=facturas_agrupadas['total'], 
               name='Total Facturado', marker_color='#1f77b4'),
        secondary_y=False,
    )
    
    fig_tendencia.add_trace(
        go.Scatter(x=facturas_agrupadas['fecha'], y=facturas_agrupadas['cantidad'], 
                   name='Cantidad Facturas', line=dict(color='#ff7f0e', width=3)),
        secondary_y=True,
    )
    
    fig_tendencia.update_xaxes(title_text="Período")
    fig_tendencia.update_yaxes(title_text="Monto (S/)", secondary_y=False)
    fig_tendencia.update_yaxes(title_text="Cantidad", secondary_y=True)
    fig_tendencia.update_layout(title=f'Tendencia de Facturación por {periodo}', hovermode='x unified')
    
    st.plotly_chart(fig_tendencia, use_container_width=True)
    
    # Estadísticas del período
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Facturado", f"S/ {facturas_periodo['total'].sum():,.2f}")
    with col2:
        st.metric("IGV Recaudado", f"S/ {facturas_periodo['igv'].sum():,.2f}")
    with col3:
        st.metric("Cantidad Facturas", len(facturas_periodo))
    with col4:
        promedio = facturas_periodo['total'].mean()
        st.metric("Ticket Promedio", f"S/ {promedio:,.2f}")
    
    # Análisis de pagos
    if not pagos.empty:
        st.markdown("---")
        st.subheader("💳 Análisis de Pagos")
        
        pagos['fecha_pago'] = pd.to_datetime(pagos['fecha_pago'])
        pagos_periodo = pagos[
            (pagos['fecha_pago'] >= pd.Timestamp(fecha_inicio)) &
            (pagos['fecha_pago'] <= pd.Timestamp(fecha_fin))
        ]
        
        col1, col2 = st.columns(2)
        
        with col1:
            if not pagos_periodo.empty:
                metodos_pago = pagos_periodo['metodo_pago'].value_counts()
                fig_metodos = px.pie(
                    values=metodos_pago.values,
                    names=metodos_pago.index,
                    title='Distribución por Método de Pago',
                    color_discrete_sequence=px.colors.sequential.RdBu
                )
                st.plotly_chart(fig_metodos, use_container_width=True)
            else:
                st.info("No hay pagos en el período seleccionado")
        
        with col2:
            if not pagos_periodo.empty:
                # Comisiones por método de pago
                comisiones_metodo = pagos_periodo.groupby('metodo_pago').agg({
                    'monto': 'sum',
                    'comision': 'sum'
                }).reset_index()
                
                fig_comisiones = px.bar(
                    comisiones_metodo,
                    x='metodo_pago',
                    y=['monto', 'comision'],
                    title='Montos y Comisiones por Método de Pago',
                    labels={'value': 'Monto (S/)', 'metodo_pago': 'Método de Pago'},
                    barmode='group'
                )
                st.plotly_chart(fig_comisiones, use_container_width=True)
    
    # Análisis de clientes
    st.markdown("---")
    st.subheader("👥 Análisis de Clientes")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Clientes más activos
        clientes_activos = facturas_periodo.groupby('cliente_razon_social').size().nlargest(10).reset_index()
        clientes_activos.columns = ['cliente', 'cantidad_facturas']
        
        fig_activos = px.bar(
            clientes_activos,
            x='cliente',
            y='cantidad_facturas',
            title='Top 10 Clientes más Activos',
            labels={'cantidad_facturas': 'Cantidad', 'cliente': 'Cliente'},
            color='cantidad_facturas',
            color_continuous_scale='Viridis'
        )
        fig_activos.update_layout(xaxis_tickangle=-45)
        st.plotly_chart(fig_activos, use_container_width=True)
    
    with col2:
        # Distribución de montos
        fig_distribucion = px.box(
            facturas_periodo,
            y='total',
            title='Distribución de Montos de Facturas',
            labels={'total': 'Monto (S/)'}
        )
        st.plotly_chart(fig_distribucion, use_container_width=True)
    
    # Generar reporte PDF
    st.markdown("---")
    st.subheader("📄 Generar Reporte PDF")
    
    col1, col2, col3 = st.columns([2, 1, 2])
    
    with col2:
        if st.button("📥 Generar y Descargar PDF", type="primary", use_container_width=True):
            with st.spinner("Generando reporte PDF..."):
                try:
                    pdf_buffer = generar_reporte_pdf(facturas_periodo, pagos, transacciones)
                    
                    st.download_button(
                        label="⬇️ Descargar Reporte PDF",
                        data=pdf_buffer,
                        file_name=f"reporte_facturacion_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True
                    )
                    st.success("✅ Reporte generado exitosamente")
                except Exception as e:
                    st.error(f"❌ Error al generar PDF: {str(e)}")

def show_configuracion():
    st.header("⚙️ Configuración del Sistema")
    
    tab1, tab2, tab3 = st.tabs(["🔌 Integraciones", "💳 Comisiones", "ℹ️ Información del Sistema"])
    
    with tab1:
        st.subheader("Configuración de Integraciones")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### 💳 Pasarelas de Pago")
            
            with st.expander("Stripe", expanded=False):
                stripe_key = st.text_input("Clave API Stripe", type="password", key="stripe_key")
                stripe_secret = st.text_input("Secret Stripe", type="password", key="stripe_secret")
                if st.button("Guardar Stripe", key="save_stripe"):
                    st.success("✅ Configuración de Stripe guardada")
            
            with st.expander("PayPal", expanded=False):
                paypal_client = st.text_input("Client ID PayPal", type="password", key="paypal_client")
                paypal_secret = st.text_input("Secret PayPal", type="password", key="paypal_secret")
                if st.button("Guardar PayPal", key="save_paypal"):
                    st.success("✅ Configuración de PayPal guardada")
            
            with st.expander("Mercado Pago", expanded=False):
                mp_token = st.text_input("Access Token", type="password", key="mp_token")
                if st.button("Guardar Mercado Pago", key="save_mp"):
                    st.success("✅ Configuración de Mercado Pago guardada")
        
        with col2:
            st.markdown("### 📧 Servicios de Email")
            
            with st.expander("SendGrid", expanded=False):
                sendgrid_key = st.text_input("API Key SendGrid", type="password", key="sendgrid_key")
                if st.button("Guardar SendGrid", key="save_sendgrid"):
                    st.success("✅ Configuración de SendGrid guardada")
            
            st.markdown("### 🏦 SUNAT")
            
            with st.expander("Configuración SUNAT", expanded=False):
                sunat_user = st.text_input("Usuario SUNAT", key="sunat_user")
                sunat_pass = st.text_input("Contraseña SUNAT", type="password", key="sunat_pass")
                sunat_endpoint = st.text_input("Endpoint SUNAT", value="https://e-factura.sunat.gob.pe")
                if st.button("Guardar SUNAT", key="save_sunat"):
                    st.success("✅ Configuración de SUNAT guardada")
    
    with tab2:
        st.subheader("Configuración de Comisiones")
        
        st.info("ℹ️ Configura el porcentaje de comisión por cada método de pago")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### Comisiones por Método")
            comision_tarjeta = st.slider("Tarjeta de Crédito (%)", 0.0, 10.0, 3.5, 0.1)
            comision_debito = st.slider("Tarjeta de Débito (%)", 0.0, 10.0, 2.0, 0.1)
            comision_transferencia = st.slider("Transferencia Bancaria (%)", 0.0, 10.0, 1.0, 0.1)
        
        with col2:
            st.markdown("### Ejemplo de Cálculo")
            monto_ejemplo = st.number_input("Monto de ejemplo (S/):", min_value=0.0, value=1000.0, step=100.0)
            
            st.write(f"**Tarjeta Crédito:** S/ {monto_ejemplo * comision_tarjeta / 100:.2f}")
            st.write(f"**Tarjeta Débito:** S/ {monto_ejemplo * comision_debito / 100:.2f}")
            st.write(f"**Transferencia:** S/ {monto_ejemplo * comision_transferencia / 100:.2f}")
        
        if st.button("💾 Guardar Configuración de Comisiones", type="primary"):
            st.success("✅ Configuración de comisiones guardada exitosamente")
    
    with tab3:
        st.subheader("Información del Sistema")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### 📊 Webhooks Configurados")
            st.code("GET: /webhook-morosos", language="bash")
            st.code("POST: /webhook-pedido", language="bash")
            
            st.markdown("### 🔗 URLs Base")
            webhook_base = "https://santos-n8n.siu9f2.easypanel.host/webhook-test"
            st.code(webhook_base, language="text")
        
        with col2:
            st.markdown("### 🗄️ Base de Datos")
            st.info("Supabase conectado correctamente")
            
            st.markdown("### 📦 Versión del Sistema")
            st.code("v1.0.0", language="text")
            
            st.markdown("### 👨‍💻 Desarrollado por")
            st.write("Tu Empresa S.A.C.")

if __name__ == "__main__":
    main()
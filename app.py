import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta
import urllib.parse
import gspread
from google.oauth2.service_account import Credentials
import json
import time
import calendar
from geopy.geocoders import Nominatim
from geopy.distance import geodesic
from streamlit_geolocation import streamlit_geolocation

# --- CONFIGURACIÓN DE LA PÁGINA ---
st.set_page_config(page_title="Agenda Kinesiología CGM", page_icon="📅", layout="wide")

# --- ESTILOS PERSONALIZADOS Y RESPONSIVOS (MOBILE FIX DEFINITIVO + THICK FONT + FANTASMAS + TOOLTIPS) ---
st.markdown("""
<style>
    .block-container { padding-top: 2rem !important; padding-bottom: 2rem !important; }
    .titulo-principal { color: #2C3E50; text-align: center; font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-weight: 800; font-size: 2.5rem; margin-bottom: -10px; }
    .subtitulo { color: #18BC9C; text-align: center; font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-weight: 600; font-size: 1.2rem; margin-bottom: 2rem; }
    
    /* Configuración por defecto para PC de la cuadrícula de 7 columnas */
    div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) button {
        width: 100% !important; padding: 12px 0px !important; border-radius: 8px !important;
        font-size: 1rem !important; font-weight: 900 !important; box-shadow: 0px 1px 3px rgba(0,0,0,0.1) !important;
        border: 1px solid #E0E6ED !important; min-height: 45px !important;
    }
    
    /* Forzar el grosor del texto dentro del botón del calendario sin bloquear el color */
    div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) button p,
    div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) button strong {
        font-weight: 900 !important;
        font-size: 1.2rem !important;
    }
    
    /* MAGIA PARA ALINEAR LA GRILLA: Ocultar los botones "fantasma" de los días vacíos */
    div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) button[disabled] {
        opacity: 0 !important;
        pointer-events: none !important;
    }

    /* SISTEMA DE BURBUJAS FLOTANTES INSTANTÁNEAS (TOOLTIPS CSS) */
    .kine-tooltip {
        position: relative;
        display: block;
    }
    .kine-tooltip .kine-tooltiptext {
        visibility: hidden;
        width: max-content;
        max-width: 250px;
        background-color: #2C3E50;
        color: #ecf0f1;
        text-align: left;
        border-radius: 8px;
        padding: 10px 14px;
        position: absolute;
        z-index: 999999;
        bottom: 110%;
        left: 50%;
        transform: translateX(-50%);
        opacity: 0;
        transition: opacity 0.2s;
        font-size: 0.85rem;
        box-shadow: 0px 6px 12px rgba(0,0,0,0.3);
        pointer-events: none;
        line-height: 1.4;
    }
    /* La flechita de la burbuja */
    .kine-tooltip .kine-tooltiptext::after {
        content: "";
        position: absolute;
        top: 100%;
        left: 50%;
        margin-left: -6px;
        border-width: 6px;
        border-style: solid;
        border-color: #2C3E50 transparent transparent transparent;
    }
    /* Activar al pasar el mouse */
    .kine-tooltip:hover .kine-tooltiptext {
        visibility: visible;
        opacity: 1;
    }
    
    /* MAGIA PARA CELULARES (VERTICAL) */
    @media (max-width: 768px) {
        div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) {
            display: grid !important; grid-template-columns: repeat(7, 1fr) !important; gap: 4px !important; width: 100% !important;
        }
        div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) > div[data-testid="column"] {
            width: 100% !important; min-width: 0 !important; padding: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) button {
            padding: 0px !important; min-height: 45px !important; border-radius: 6px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) button p,
        div[data-testid="stHorizontalBlock"]:has(> div:nth-child(7):last-child) button strong {
            font-size: 1.25rem !important; font-weight: 900 !important; margin: 0 !important; 
            overflow: visible !important; text-overflow: clip !important; white-space: normal !important;
        }
        
        .dia-semana { font-size: 0.8rem !important; }
        .titulo-principal { font-size: 1.8rem !important; }
        .subtitulo { font-size: 1rem !important; margin-bottom: 1rem !important; }
    }
    button[data-baseweb="tab"] { font-size: 1rem !important; font-weight: 600 !important; }
</style>
""", unsafe_allow_html=True)

st.markdown('<p class="titulo-principal">Centro de Comando</p>', unsafe_allow_html=True)
st.markdown('<p class="subtitulo">Kinesiología CGM — Orden y Planificación</p>', unsafe_allow_html=True)

# --- CONEXIÓN A GOOGLE SHEETS Y CALENDAR ---
@st.cache_resource
def conectar_bd():
    credenciales_json = json.loads(st.secrets["gcp_credentials"], strict=False)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets", 
        "https://www.googleapis.com/auth/drive",
        "https://www.googleapis.com/auth/calendar.events"
    ]
    creds = Credentials.from_service_account_info(credenciales_json, scopes=scopes)
    cliente = gspread.authorize(creds)
    
    doc_kine = cliente.open_by_url("https://docs.google.com/spreadsheets/d/1UWyFJrlYcP_PK4fVYVPxbARIobNl4p8DuQ8OgyNU6aA/edit")
    
    return doc_kine, creds

try: 
    doc, credenciales_gcp = conectar_bd()
except Exception as e:
    st.error(f"🚨 Error conectando credenciales: {e}")
    st.stop()

def obtener_hoja(nombre):
    try: return doc.worksheet(nombre)
    except gspread.exceptions.WorksheetNotFound: return doc.add_worksheet(title=nombre, rows="1000", cols="20")

@st.cache_data(ttl=60)
def cargar_tabla(nombre_hoja):
    try:
        hoja = obtener_hoja(nombre_hoja)
        datos = hoja.get_all_records()
        return pd.DataFrame(datos) if datos else pd.DataFrame()
    except Exception as e:
        st.cache_data.clear() 
        st.error(f"🚨 Error de Google (Lectura): {e}")
        st.stop() 

def guardar_tabla(nombre_hoja, df):
    # SEGURO ANTI-BORRADO: Si la tabla viene vacía, bloquea el guardado para no borrar el Excel
    if df is None or df.empty or len(df.columns) == 0:
        st.error(f"🛡️ Bloqueo de seguridad: se evitó sobrescribir '{nombre_hoja}' con una tabla vacía.")
        return
    hoja = obtener_hoja(nombre_hoja)
    hoja.clear()
    df_limpio = df.fillna("").astype(str)
    hoja.update([df_limpio.columns.values.tolist()] + df_limpio.values.tolist())
    st.cache_data.clear()

def parse_dinero(val):
    try:
        if pd.isna(val): return 0.0
        s = str(val).strip()
        if s in ["", "nan", "NaN", "-"]: return 0.0
        s = s.replace('$', '')
        if s.endswith('.0'): s = s[:-2] 
        s = s.replace('.', '').replace(',', '')
        v = float(s)
        if 0 < v < 1000: return v * 1000
        return v
    except:
        return 0.0


# --- CÁLCULO DE IMPUESTOS SII CHILE LEY 21.133 ---
def obtener_tasa_sii(anio):
    tasas = {
        2024: 0.1375, 
        2025: 0.1450, 
        2026: 0.1525, 
        2027: 0.1600, 
    }
    if anio < 2024: return 0.13
    if anio >= 2028: return 0.17
    return tasas.get(anio, 0.1525)

# --- MEMORIA Y NAVEGACIÓN ---
if "app_fecha_sel" not in st.session_state: st.session_state.app_fecha_sel = date.today()
if "app_vista" not in st.session_state: st.session_state.app_vista = "calendario"
if "app_mes_cal" not in st.session_state: st.session_state.app_mes_cal = date.today().replace(day=1)

def ir_a_hoy():
    st.session_state.app_fecha_sel = date.today()
    st.session_state.app_mes_cal = date.today().replace(day=1)
    st.session_state.app_vista = "dia"

def cambiar_mes(delta):
    if "app_mes_cal" not in st.session_state:
        st.session_state.app_mes_cal = date.today().replace(day=1)
    mes = st.session_state.app_mes_cal.month - 1 + delta
    año = st.session_state.app_mes_cal.year + mes // 12
    mes = mes % 12 + 1
    st.session_state.app_mes_cal = date(año, mes, 1)

# --- RUTAS PRINCIPALES ---
if st.session_state.app_vista == "calendario":
    col_mes1, col_mes2, col_mes3 = st.columns([1, 2, 1])
    with col_mes1: st.button("⬅️ Ant", on_click=cambiar_mes, args=(-1,), use_container_width=True)
    with col_mes2:
        meses_es = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
        año_act = st.session_state.app_mes_cal.year
        mes_act = st.session_state.app_mes_cal.month
        st.markdown(f"<h3 style='text-align: center; color: #2C3E50; margin-top: 0;'>{meses_es[mes_act-1]} {año_act}</h3>", unsafe_allow_html=True)
    with col_mes3: st.button("Sig ➡️", on_click=cambiar_mes, args=(1,), use_container_width=True)

    st.markdown("<br>", unsafe_allow_html=True)
    
    dias_semana = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]
    cols_dias = st.columns(7)
    for i, d in enumerate(dias_semana):
        cols_dias[i].markdown(f"<div class='dia-semana' style='text-align:center; font-weight:700; color:#18BC9C; padding-bottom: 5px;'>{d}</div>", unsafe_allow_html=True)

    # --- LÓGICA DE RADAR DE PACIENTES PARA EL CALENDARIO ---
    df_clinica_cal = cargar_tabla("Clinica")
    mapa_pacientes_cal = {}
    mapa_nombres_cal = {}
    
    if not df_clinica_cal.empty and 'Fecha' in df_clinica_cal.columns:
        df_validos = df_clinica_cal[
            (df_clinica_cal['Paciente'].astype(str).str.strip() != "") &
            (df_clinica_cal['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO") &
            (~df_clinica_cal['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"]))
        ].copy()
        
        conteos = df_validos.groupby('Fecha').size().to_dict()
        mapa_pacientes_cal = conteos
        
        df_validos['Hora_limpia'] = df_validos['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip()
        df_validos = df_validos.sort_values(by=['Fecha', 'Hora_limpia'])
        
        for f, df_f in df_validos.groupby('Fecha'):
            lista_pacs = []
            for _, r in df_f.iterrows():
                hora_corta = r['Hora_limpia']
                paciente_corto = str(r['Paciente']).strip()
                lista_pacs.append(f"• {hora_corta} ➔ {paciente_corto}")
            mapa_nombres_cal[f] = "  \n".join(lista_pacs)

    cal = calendar.monthcalendar(año_act, mes_act)
    
    # CSS dinámico para inyectar los colores brillantes exactos usando las keys de Streamlit
    css_colores = "<style>\n"
    
    for week_idx, week in enumerate(cal):
        cols = st.columns(7)
        for i, day in enumerate(week):
            if day != 0:
                fecha_iter_str = f"{año_act}-{mes_act:02d}-{day:02d}"
                cant_pacs = mapa_pacientes_cal.get(fecha_iter_str, 0)
                detalle_dia = mapa_nombres_cal.get(fecha_iter_str, "Día libre 🟢")
                is_today = (date.today() == date(año_act, mes_act, day))
                
                texto_boton = f"**{day}**"
                btn_key = f"d_{año_act}_{mes_act}_{day}"
                
                if not is_today:
                    if cant_pacs == 0: color_txt = "#00cc44"
                    elif cant_pacs == 1: color_txt = "#0068c9"
                    elif cant_pacs == 2: color_txt = "#ff9900"
                    else: color_txt = "#ff2b2b"
                    
                    css_colores += f".st-key-{btn_key} button p, .st-key-{btn_key} button strong {{ color: {color_txt} !important; }}\n"

                btn_type = "primary" if is_today else "secondary"

                if cols[i].button(texto_boton, key=btn_key, help=detalle_dia, use_container_width=True, type=btn_type):
                    st.session_state.app_fecha_sel = date(año_act, mes_act, day)
                    st.session_state.app_vista = "dia"
                    st.rerun()
            else: 
                cols[i].button(" ", key=f"empty_{año_act}_{mes_act}_{week_idx}_{i}", disabled=True, help="", use_container_width=True)

    css_colores += "</style>"
    st.markdown(css_colores, unsafe_allow_html=True)

    # Leyenda visual renovada (Sincronizada con el CSS dinámico brillante)
    st.markdown("""
    <div style='text-align: center; font-size: 0.95rem; font-weight: 700; color: #555; margin-top: 15px;'>
        <span style='color: #00cc44;'>●</span> Libre &nbsp;&nbsp;|&nbsp;&nbsp; 
        <span style='color: #0068c9;'>●</span> 1 Paciente &nbsp;&nbsp;|&nbsp;&nbsp; 
        <span style='color: #ff9900;'>●</span> 2 Pacientes &nbsp;&nbsp;|&nbsp;&nbsp; 
        <span style='color: #ff2b2b;'>●</span> 3+ Pacientes
    </div>
    """, unsafe_allow_html=True)
    
    # --- PANEL MÓVIL: RESUMEN RÁPIDO ORDENADO POR SEMANAS ---
    st.markdown("<hr style='margin: 15px 0px;'>", unsafe_allow_html=True)
    with st.expander("📱 Resumen de Pacientes (Vista Celular)"):
        cal_semanas = calendar.monthcalendar(año_act, mes_act)
        nombres_tabs = []
        for i, semana in enumerate(cal_semanas):
            dias_reales = [d for d in semana if d != 0]
            if dias_reales:
                nombres_tabs.append(f"Sem {i+1} ({dias_reales[0]}-{dias_reales[-1]})")
            
        tabs_semanas = st.tabs(nombres_tabs)
        
        for i, semana in enumerate(cal_semanas):
            with tabs_semanas[i]:
                hay_pacientes_semana = False
                for day in semana:
                    if day != 0:
                        fecha_str_semana = f"{año_act}-{mes_act:02d}-{day:02d}"
                        if fecha_str_semana in mapa_nombres_cal:
                            st.markdown(f"**Día {day}**")
                            st.info(mapa_nombres_cal[fecha_str_semana])
                            hay_pacientes_semana = True
                
                if not hay_pacientes_semana:
                    st.write("Libre. No hay pacientes esta semana. 🟢")

    st.button("🎯 Ir directamente a la agenda de Hoy", on_click=ir_a_hoy, use_container_width=True, type="primary")

else:
    col_back, col_vacia, col_hoy = st.columns([1, 2, 1])
    with col_back:
        if st.button("📅 Volver al Mes", use_container_width=True):
            st.session_state.app_vista = "calendario"
            st.rerun()
    with col_hoy: st.button("🎯 Ir a Hoy", on_click=ir_a_hoy, use_container_width=True)

    fecha_str = st.session_state.app_fecha_sel.strftime("%Y-%m-%d")
    fecha_visual = st.session_state.app_fecha_sel.strftime("%d/%m/%Y")
    horas_30_min = ["08:00", "08:30", "09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "12:00", "12:30", "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30", "17:00", "17:30", "18:00", "18:30", "19:00", "19:30", "20:00"]
    es_hoy = (st.session_state.app_fecha_sel == date.today())

    def guardar_dia(tipo, fecha, df_dia):
        df_guardar = df_dia.copy()
        if 'Hora' in df_guardar.columns:
            df_guardar['Hora'] = df_guardar['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip()
            
        df_guardar.insert(0, 'Fecha', fecha)
        try:
            hoja_segura = obtener_hoja(tipo)
            datos_seguros = hoja_segura.get_all_records()
            df_completo = pd.DataFrame(datos_seguros) if datos_seguros else pd.DataFrame()
        except Exception as e:
            st.error(f"🚨 Error real de Google (Escritura): {e}")
            return False 
        if not df_completo.empty and 'Fecha' in df_completo.columns:
            df_completo = df_completo[df_completo['Fecha'] != fecha]
            df_final = pd.concat([df_completo, df_guardar], ignore_index=True)
        else:
            df_final = df_guardar
        guardar_tabla(tipo, df_final)
        return True 

    # --- FUNCIONES BASE ---
    def cargar_datos_clinica(fecha):
        df_completo = cargar_tabla("Clinica")
        if not df_completo.empty and 'Fecha' in df_completo.columns:
            df_dia = df_completo[df_completo['Fecha'] == fecha]
            if not df_dia.empty: 
                if 'Abono ($)' not in df_dia.columns: df_dia['Abono ($)'] = ""
                if 'Boleta' not in df_dia.columns: df_dia['Boleta'] = "-"
                return df_dia.drop(columns=['Fecha']).reset_index(drop=True)
        return pd.DataFrame({
            "Hora": horas_30_min, "Paciente": [""] * len(horas_30_min), "Detalle / Motivo": [""] * len(horas_30_min),
            "Dirección": [""] * len(horas_30_min), "Minutos de Viaje": [0] * len(horas_30_min), 
            "Hora de Salida": [""] * len(horas_30_min), "Ruta Maps": [""] * len(horas_30_min), "Alarma": [""] * len(horas_30_min),
            "Estado": ["Libre 🟢"] * len(horas_30_min), "N° Sesión": [""] * len(horas_30_min), "Pago": ["-"] * len(horas_30_min),
            "Abono ($)": [""] * len(horas_30_min), "Boleta": ["-"] * len(horas_30_min), "Recordatorio": [""] * len(horas_30_min)
        })

    def cargar_datos_personal(fecha):
        df_completo = cargar_tabla("Personal")
        if not df_completo.empty and 'Fecha' in df_completo.columns:
            df_dia = df_completo[df_completo['Fecha'] == fecha]
            if not df_dia.empty: return df_dia.drop(columns=['Fecha']).reset_index(drop=True)
        return pd.DataFrame({"Hora": horas_30_min, "Actividad": [""] * len(horas_30_min), "Categoría": ["-"] * len(horas_30_min), "Notas": [""] * len(horas_30_min)})

    def obtener_actividad_por_hora(df_personal):
        if df_personal.empty or 'Hora' not in df_personal.columns: return {}
        clean_hora = df_personal['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip()
        return dict(zip(clean_hora, df_personal['Actividad'].astype(str).str.strip()))

    def calcular_tiempo_gps(origen_coords_o_texto, destino):
        try:
            geolocator = Nominatim(user_agent="kine_agenda_gps", timeout=5)
            if isinstance(origen_coords_o_texto, tuple): coords_1 = origen_coords_o_texto 
            else:
                loc_origen = geolocator.geocode(origen_coords_o_texto + ", Valparaiso, Chile")
                if not loc_origen: return 0
                coords_1 = (loc_origen.latitude, loc_origen.longitude)
            loc_destino = geolocator.geocode(destino + ", Valparaiso, Chile")
            if loc_destino:
                coords_2 = (loc_destino.latitude, loc_destino.longitude)
                distancia_km = geodesic(coords_1, coords_2).kilometers
                minutos_estimados = int((distancia_km * 2.5) + 5)
                return minutos_estimados
        except Exception: pass
        return 0

    def obtener_lista_pacientes():
        pacientes = set()
        df_clinica = cargar_tabla("Clinica")
        if not df_clinica.empty and 'Paciente' in df_clinica.columns:
            for p in df_clinica['Paciente'].dropna().unique():
                p_str = str(p).strip()
                if p_str != "" and p_str.upper() != "ALMUERZO": pacientes.add(p_str.title()) 
        
        df_fichas = cargar_tabla("Fichas")
        if not df_fichas.empty and 'Paciente' in df_fichas.columns:
            for p in df_fichas['Paciente'].dropna().unique():
                p_str = str(p).strip()
                if p_str != "": pacientes.add(p_str.title()) 
                
        return sorted(list(pacientes))

    def calcular_estadisticas_globales(nombre_paciente):
        nombre_norm = str(nombre_paciente).strip().upper()
        df_completo = cargar_tabla("Clinica")
        if df_completo.empty or 'Paciente' not in df_completo.columns: return 0, 0, 0
        df_pac = df_completo[(df_completo['Paciente'].str.strip().str.upper() == nombre_norm) & (~df_completo['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"]))]
        tot_sesiones = len(df_pac)
        pagadas = len(df_pac[df_pac['Pago'].isin(["Pagada ✅", "Saldada con Billetera ✅", "Pagada con Billetera ✅", "Pagada (Excedente) ✅"])])
        adeudadas = len(df_pac[df_pac['Pago'].isin(["No pagada ❌", "Abono Parcial ⏳"])])
        return tot_sesiones, pagadas, adeudadas

    def obtener_telefono_por_paciente():
        df_fichas = cargar_tabla("Fichas")
        if df_fichas.empty or 'Paciente' not in df_fichas.columns or 'Teléfono' not in df_fichas.columns: return {}
        return dict(zip(df_fichas['Paciente'].astype(str).str.strip().str.upper(), df_fichas['Teléfono'].astype(str).str.strip()))
        
    def obtener_direccion_por_paciente():
        df_fichas = cargar_tabla("Fichas")
        if df_fichas.empty or 'Paciente' not in df_fichas.columns or 'Dirección' not in df_fichas.columns: return {}
        return dict(zip(df_fichas['Paciente'].astype(str).str.strip().str.upper(), df_fichas['Dirección'].astype(str).str.strip()))

    def obtener_valor_por_paciente():
        df_fichas = cargar_tabla("Fichas")
        if df_fichas.empty or 'Paciente' not in df_fichas.columns or 'Valor Sesión' not in df_fichas.columns: return {}
        mapa = {}
        for nombre, valor in zip(df_fichas['Paciente'].astype(str).str.strip().str.upper(), df_fichas['Valor Sesión']):
            mapa[nombre] = parse_dinero(valor)
        return mapa

    def obtener_valor_pauta_por_paciente():
        df_fichas = cargar_tabla("Fichas")
        if df_fichas.empty or 'Paciente' not in df_fichas.columns or 'Valor Pauta' not in df_fichas.columns: return {}
        mapa = {}
        for nombre, valor in zip(df_fichas['Paciente'].astype(str).str.strip().str.upper(), df_fichas['Valor Pauta']):
            mapa[nombre] = parse_dinero(valor)
        return mapa
        
    def obtener_info_completa_pacientes():
        df_fichas_temp = cargar_tabla("Fichas")
        if df_fichas_temp.empty or 'Paciente' not in df_fichas_temp.columns: return {}
        mapa = {}
        for _, r in df_fichas_temp.iterrows():
            paciente_str = str(r.get('Paciente', '')).strip().upper()
            if paciente_str:
                mapa[paciente_str] = {
                    'edad': str(r.get('Edad', '')).strip().replace('"', "'"),
                    'diag': str(r.get('Diagnóstico', '')).strip().replace('"', "'"),
                    'tel': str(r.get('Teléfono', '')).strip().replace('"', "'")
                }
        return mapa

    def construir_link_whatsapp(telefono, fecha_visual_str, hora_str):
        if not telefono or str(telefono).strip() == "": return ""
        solo_digitos = "".join(ch for ch in str(telefono) if ch.isdigit())
        if solo_digitos == "": return ""
        if not solo_digitos.startswith("56"): solo_digitos = "56" + solo_digitos.lstrip("0")
        mensaje = f"Hola, ¿qué tal? Quería confirmar la sesión agendada para el {fecha_visual_str} a las {hora_str} hrs. Cualquier cosa me avisas 🙂"
        texto_codificado = urllib.parse.quote(mensaje)
        return f"https://wa.me/{solo_digitos}?text={texto_codificado}"

    def calcular_dashboard_mensual(fecha_referencia):
        df_completo = cargar_tabla("Clinica")
        resultado = {
            "total_sesiones": 0, "pagadas": 0, "adeudadas": 0, 
            "ingresos": 0.0, "por_cobrar": 0.0, 
            "ingresos_sesiones": 0.0, "ingresos_pautas": 0.0,
            "deuda_sesiones": 0.0, "deuda_pautas": 0.0,
            "pacientes_con_deuda": 0, "pacientes_totales": 0,
            "ingresos_boleta": 0.0
        }
        if df_completo.empty or 'Fecha' not in df_completo.columns: return resultado
        prefijo_mes = fecha_referencia.strftime("%Y-%m")
        df_mes = df_completo[df_completo['Fecha'].astype(str).str.startswith(prefijo_mes)].copy()
        df_mes = df_mes[~df_mes['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"])]
        df_mes = df_mes[(df_mes['Paciente'].astype(str).str.strip() != "") & (df_mes['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO")]
        if df_mes.empty: return resultado
        
        mapa_valores = obtener_valor_por_paciente()
        mapa_pautas = obtener_valor_pauta_por_paciente()
        df_mes['Paciente_norm'] = df_mes['Paciente'].astype(str).str.strip().str.upper()
        if 'Abono ($)' not in df_mes.columns: df_mes['Abono ($)'] = ""
        if 'Boleta' not in df_mes.columns: df_mes['Boleta'] = "-"
        
        for index, row in df_mes.iterrows():
            pac_norm = row['Paciente_norm']
            es_pauta = (str(row['Detalle / Motivo']).strip() == "Pauta Online 💻")
            val_sesion = mapa_pautas.get(pac_norm, 0.0) if es_pauta else mapa_valores.get(pac_norm, 0.0)
            
            pago_estado = str(row['Pago']).strip()
            abono_val = parse_dinero(row['Abono ($)'])
            boleta_estado = str(row['Boleta']).strip()
            
            ingreso_hoy = 0.0
            deuda_hoy = 0.0
            pagada_count = 0
            adeudada_count = 0
            
            if pago_estado == "Pagada ✅":
                ingreso_hoy = abono_val if abono_val > 0 else val_sesion
                pagada_count = 1
            elif pago_estado == "Pagada (Excedente) ✅":
                ingreso_hoy = abono_val
                pagada_count = 1
            elif pago_estado in ["Saldada con Billetera ✅", "Pagada con Billetera ✅"]:
                ingreso_hoy = abono_val 
                pagada_count = 1
            elif pago_estado == "Abono Parcial ⏳":
                ingreso_hoy = abono_val
                deuda_hoy = max(0.0, val_sesion - abono_val)
                adeudada_count = 1
            elif pago_estado == "No pagada ❌":
                deuda_hoy = val_sesion
                adeudada_count = 1
                
            resultado["total_sesiones"] += 1
            resultado["pagadas"] += pagada_count
            resultado["adeudadas"] += adeudada_count
            resultado["ingresos"] += ingreso_hoy
            resultado["por_cobrar"] += deuda_hoy
            
            if boleta_estado == "Sí 🧾":
                resultado["ingresos_boleta"] += val_sesion
            
            if es_pauta:
                resultado["ingresos_pautas"] += ingreso_hoy
                resultado["deuda_pautas"] += deuda_hoy
            else:
                resultado["ingresos_sesiones"] += ingreso_hoy
                resultado["deuda_sesiones"] += deuda_hoy

        pacientes_totales = df_mes['Paciente_norm'].unique()
        pacientes_deuda = df_mes[df_mes['Pago'].isin(["No pagada ❌", "Abono Parcial ⏳"])]['Paciente_norm'].unique()
        resultado["pacientes_totales"] = len(pacientes_totales)
        resultado["pacientes_con_deuda"] = len(pacientes_deuda)
        return resultado

    def calcular_sesion_historica(nombre_paciente, fecha_actual, hora_actual):
        if nombre_paciente == "": return ""
        nombre_norm = str(nombre_paciente).strip().upper()
        df_completo = cargar_tabla("Clinica")
        if df_completo.empty or 'Paciente' not in df_completo.columns: return "1"
        df_hist = df_completo[(df_completo['Paciente'].str.strip().str.upper() == nombre_norm) & (~df_completo['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️", "Pauta Online 💻"]))].copy()
        if df_hist.empty: return "1"
        df_hist['FechaHora'] = pd.to_datetime(df_hist['Fecha'] + ' ' + df_hist['Hora'], errors='coerce')
        fecha_hora_actual = pd.to_datetime(f"{fecha_actual} {hora_actual}", errors='coerce')
        contador = len(df_hist[df_hist['FechaHora'] <= fecha_hora_actual])
        return str(contador if contador > 0 else 1)

    # --- EL CEREBRO DE LA BILLETERA (BARRIDO AUTOMÁTICO GOTA A GOTA) ---
    def ejecutar_barrido_billeteras():
        df_fichas = cargar_tabla("Fichas")
        df_clinica = cargar_tabla("Clinica")
        if df_fichas.empty or df_clinica.empty or 'Billetera' not in df_fichas.columns: return False
        
        mapa_val = obtener_valor_por_paciente()
        mapa_pau = obtener_valor_pauta_por_paciente()
        hubo_cambios = False
        
        df_fichas['Billetera'] = pd.to_numeric(df_fichas['Billetera'], errors='coerce').fillna(0.0)
        
        df_clinica['Fecha_Obj'] = pd.to_datetime(df_clinica['Fecha'], errors='coerce').dt.date
        hoy = date.today()
        
        for idx_f, row_f in df_fichas.iterrows():
            billetera = float(row_f['Billetera'])
            if billetera > 0:
                paciente = str(row_f['Paciente']).strip().upper()
                
                mask_deudas = (df_clinica['Paciente'].astype(str).str.strip().str.upper() == paciente) & \
                              (df_clinica['Pago'].isin(["No pagada ❌", "Abono Parcial ⏳", "-", "Descontar Billetera 💳"])) & \
                              (df_clinica['Fecha_Obj'] <= hoy)
                
                if mask_deudas.any():
                    idx_deudas = df_clinica[mask_deudas].sort_values(by=['Fecha', 'Hora']).index
                    for idxd in idx_deudas:
                        if billetera <= 0: break
                        motivo = str(df_clinica.at[idxd, 'Detalle / Motivo']).strip()
                        if motivo in ["Personal / Trámite 🛑", "Gimnasio 🏋️"]: continue
                        
                        val_total = mapa_pau.get(paciente, 0.0) if motivo == "Pauta Online 💻" else mapa_val.get(paciente, 0.0)
                        if val_total <= 0: continue 
                        
                        abono_previo = parse_dinero(df_clinica.at[idxd, 'Abono ($)'])
                        deuda_actual = val_total - abono_previo
                        
                        if deuda_actual > 0:
                            if billetera >= deuda_actual:
                                billetera -= deuda_actual
                                df_clinica.at[idxd, 'Pago'] = "Saldada con Billetera ✅"
                                hubo_cambios = True
                            else:
                                nuevo_abono = abono_previo + billetera
                                df_clinica.at[idxd, 'Abono ($)'] = str(int(nuevo_abono))
                                df_clinica.at[idxd, 'Pago'] = "Abono Parcial ⏳"
                                billetera = 0
                                hubo_cambios = True
                    
                    df_fichas.at[idx_f, 'Billetera'] = billetera
                    
        if hubo_cambios:
            if 'Fecha_Obj' in df_clinica.columns:
                df_clinica = df_clinica.drop(columns=['Fecha_Obj'])
            guardar_tabla("Clinica", df_clinica)
            guardar_tabla("Fichas", df_fichas)
            return True
        return False

    # --- CARGA DE DATOS ---
    df_clinica = cargar_datos_clinica(fecha_str)
    df_personal = cargar_datos_personal(fecha_str)

    # --- EL PUNTO ROJO EN LA TABLA ---
    if es_hoy:
        try:
            ahora_chile = pd.Timestamp.now('America/Santiago')
            hora_actual = ahora_chile.time()
            for idx, h_str in enumerate(horas_30_min):
                h_obj = datetime.strptime(h_str, "%H:%M").time()
                h_next = datetime.strptime(horas_30_min[idx+1], "%H:%M").time() if idx < len(horas_30_min)-1 else datetime.strptime("20:30", "%H:%M").time()
                if h_obj <= hora_actual < h_next:
                    if idx < len(df_clinica): df_clinica.at[idx, 'Hora'] = f"🔴 {h_str}"
                    if idx < len(df_personal): df_personal.at[idx, 'Hora'] = f"🔴 {h_str}"
                    break
        except: pass

    df_clinica['Paciente'] = df_clinica['Paciente'].fillna("") 
    df_clinica['Dirección'] = df_clinica['Dirección'].fillna("").astype(str)
    df_clinica['Minutos de Viaje'] = pd.to_numeric(df_clinica['Minutos de Viaje'], errors='coerce').fillna(0).astype(int)
    df_clinica['Hora de Salida'] = df_clinica['Hora de Salida'].fillna("").astype(str)
    df_clinica['Ruta Maps'] = df_clinica['Ruta Maps'].fillna("").astype(str)
    if 'Alarma' not in df_clinica.columns: df_clinica['Alarma'] = ""
    df_clinica['Alarma'] = df_clinica['Alarma'].fillna("").astype(str)
    df_clinica['N° Sesión'] = df_clinica['N° Sesión'].fillna("").astype(str)
    df_clinica['Pago'] = df_clinica['Pago'].fillna("-").astype(str)
    if 'Abono ($)' not in df_clinica.columns: df_clinica['Abono ($)'] = ""
    df_clinica['Abono ($)'] = df_clinica['Abono ($)'].fillna("").astype(str)
    if 'Boleta' not in df_clinica.columns: df_clinica['Boleta'] = "-"
    df_clinica['Boleta'] = df_clinica['Boleta'].fillna("-").astype(str)
    if 'Recordatorio' not in df_clinica.columns: df_clinica['Recordatorio'] = ""
    df_clinica['Recordatorio'] = df_clinica['Recordatorio'].fillna("").astype(str)

    df_personal['Actividad'] = df_personal['Actividad'].fillna("").astype(str)
    df_personal['Categoría'] = df_personal['Categoría'].fillna("-").astype(str)
    df_personal['Notas'] = df_personal['Notas'].fillna("").astype(str)

    # MAPEO SEGURO POR HORA
    mapa_pacientes_clinica = {}
    for _, row_c in df_clinica.iterrows():
        h_limp = str(row_c['Hora']).replace("🔴 ", "").replace("🔴", "").strip()
        p_val = str(row_c['Paciente']).strip()
        if p_val != "" and p_val.upper() != "ALMUERZO":
            mapa_pacientes_clinica[h_limp] = p_val

    for idx_p in df_personal.index:
        h_pers = str(df_personal.at[idx_p, 'Hora']).replace("🔴 ", "").replace("🔴", "").strip()
        act_personal = str(df_personal.at[idx_p, 'Actividad']).strip()
        if h_pers in mapa_pacientes_clinica:
            pac_clinica = mapa_pacientes_clinica[h_pers]
            if not act_personal.startswith("🩺 Atendiendo"):
                df_personal.at[idx_p, 'Actividad'] = f"🩺 Atendiendo: {pac_clinica}"
                df_personal.at[idx_p, 'Categoría'] = "Clínica"
        else:
            if act_personal.startswith("🩺 Atendiendo"):
                df_personal.at[idx_p, 'Actividad'] = ""
                df_personal.at[idx_p, 'Categoría'] = "-"

    mapa_personal = obtener_actividad_por_hora(df_personal) 
    mapa_telefonos = obtener_telefono_por_paciente()
    mapa_direcciones = obtener_direccion_por_paciente()

    for index in df_clinica.index:
        paciente = str(df_clinica.at[index, 'Paciente']).strip()
        direccion = str(df_clinica.at[index, 'Dirección']).strip()
        hora_str = str(df_clinica.at[index, 'Hora']).replace("🔴 ", "").replace("🔴", "").strip()
        minutos = int(df_clinica.at[index, 'Minutos de Viaje'])
        pago_actual = str(df_clinica.at[index, 'Pago']).strip()
        sesion_actual = str(df_clinica.at[index, 'N° Sesión']).strip()
        detalle_actual = str(df_clinica.at[index, 'Detalle / Motivo']).strip()
        actividad_personal = mapa_personal.get(hora_str, "") 
        es_tramite = (detalle_actual == "Personal / Trámite 🛑")
        es_gimnasio = (detalle_actual == "Gimnasio 🏋️")
        es_cita_clinica = (detalle_actual in ["Rehabilitación", "Entrenamiento", "Preventivo", "Pauta Online 💻"])
        es_almuerzo = (paciente.upper() == "ALMUERZO")
        hay_paciente = (paciente != "" and not es_almuerzo)
        
        if hay_paciente and direccion == "":
            dir_guardada = mapa_direcciones.get(paciente.upper(), "")
            if dir_guardada != "":
                direccion = dir_guardada
                df_clinica.at[index, 'Dirección'] = direccion

        if hay_paciente or es_tramite or es_gimnasio or es_cita_clinica:
            if direccion != "" and direccion != "-":
                query_maps = urllib.parse.quote(direccion + ", Chile")
                df_clinica.at[index, 'Ruta Maps'] = f"https://www.google.com/maps/search/?api=1&query={query_maps}"
            else: df_clinica.at[index, 'Ruta Maps'] = ""
            
            if minutos > 0:
                try:
                    tiempo_agendado = datetime.strptime(hora_str, "%H:%M")
                    tiempo_salida = tiempo_agendado - timedelta(minutes=(minutos + 5))
                    df_clinica.at[index, 'Hora de Salida'] = tiempo_salida.strftime("%H:%M")
                    formato_fecha = fecha_str.replace("-", "")
                    h_ini = tiempo_salida.strftime("%H%M%S")
                    h_fin = tiempo_agendado.strftime("%H%M%S")
                    txt_ev = urllib.parse.quote(f"🚗 VIAJE: {paciente if hay_paciente else detalle_actual}")
                    dest = urllib.parse.quote(direccion if direccion != "" else "Destino de atención")
                    df_clinica.at[index, 'Alarma'] = f"https://calendar.google.com/calendar/render?action=TEMPLATE&text={txt_ev}&dates={formato_fecha}T{h_ini}/{formato_fecha}T{h_fin}&details=Hora+de+salir+hacia:+{dest}"
                except:
                    df_clinica.at[index, 'Hora de Salida'] = ""
                    df_clinica.at[index, 'Alarma'] = ""
            else:
                df_clinica.at[index, 'Hora de Salida'] = ""
                df_clinica.at[index, 'Alarma'] = ""

            if es_tramite or es_gimnasio:
                df_clinica.at[index, 'Pago'] = "-"
                df_clinica.at[index, 'Boleta'] = "-"
                df_clinica.at[index, 'N° Sesión'] = "-"
            else:
                if pago_actual == "-" or pago_actual == "": df_clinica.at[index, 'Pago'] = "No pagada ❌"
                es_numero_auto = False
                if sesion_actual == "" or sesion_actual == "-": es_numero_auto = True
                else:
                    try: float(sesion_actual); es_numero_auto = True
                    except ValueError: es_numero_auto = False
                
                if es_numero_auto: 
                    if detalle_actual == "Pauta Online 💻":
                        df_clinica.at[index, 'N° Sesión'] = "Pauta"
                    else:
                        df_clinica.at[index, 'N° Sesión'] = calcular_sesion_historica(paciente, fecha_str, hora_str)
                        
            if hay_paciente and detalle_actual != "Pauta Online 💻":
                telefono_paciente = mapa_telefonos.get(paciente.strip().upper(), "")
                df_clinica.at[index, 'Recordatorio'] = construir_link_whatsapp(telefono_paciente, fecha_visual, hora_str)
            else: df_clinica.at[index, 'Recordatorio'] = ""
        else:
            df_clinica.at[index, 'Ruta Maps'] = ""; df_clinica.at[index, 'Hora de Salida'] = ""; df_clinica.at[index, 'Alarma'] = ""
            df_clinica.at[index, 'N° Sesión'] = ""; df_clinica.at[index, 'Pago'] = "-"; df_clinica.at[index, 'Recordatorio'] = ""; df_clinica.at[index, 'Boleta'] = "-"

        if actividad_personal != "" and (hay_paciente or es_cita_clinica):
            if actividad_personal.startswith("🩺 Atendiendo"): df_clinica.at[index, 'Estado'] = "Agendado 🔒"
            else: df_clinica.at[index, 'Estado'] = "⚠️ TOPE HORARIO ⚠️"
        elif actividad_personal != "": df_clinica.at[index, 'Estado'] = f"Bloqueado ({actividad_personal}) 🛑"
        elif es_tramite: df_clinica.at[index, 'Estado'] = "Bloqueado 🛑"
        elif es_gimnasio: df_clinica.at[index, 'Estado'] = "Gimnasio 🏋️"
        elif detalle_actual == "Pauta Online 💻": df_clinica.at[index, 'Estado'] = "Entregada 📩"
        elif es_cita_clinica or hay_paciente: df_clinica.at[index, 'Estado'] = "Agendado 🔒"
        elif es_almuerzo: df_clinica.at[index, 'Estado'] = "-"
        else:
            if index > 0:
                paciente_ant = str(df_clinica.at[index - 1, 'Paciente']).strip()
                detalle_ant = str(df_clinica.at[index - 1, 'Detalle / Motivo']).strip()
                if (detalle_ant == "Personal / Trámite 🛑") or (detalle_ant == "Gimnasio 🏋️"):
                    df_clinica.at[index, 'Estado'] = f"Bloqueado ({paciente_ant if paciente_ant != '' else ('Trámite' if detalle_ant == 'Personal / Trámite 🛑' else 'Gimnasio')}) ⏳"
                    continue
                elif (detalle_ant in ["Rehabilitación", "Entrenamiento", "Preventivo", "Pauta Online 💻"]) or (paciente_ant != "" and paciente_ant.upper() != "ALMUERZO"):
                    df_clinica.at[index, 'Estado'] = f"En sesión ({paciente_ant if paciente_ant != '' else 'Paciente'}) ⏳"
                    continue
            df_clinica.at[index, 'Estado'] = "Libre 🟢"

    # --- PESTAÑAS ---
    tab_semana, tab1, tab2, tab3, tab4 = st.tabs(["🗓️ Calendario Semanal", "🩺 Día a Día", "🕰️ Horario Personal", "📁 Fichas Clínicas", "📊 Dashboard"])

    with tab_semana:
        lunes = st.session_state.app_fecha_sel - timedelta(days=st.session_state.app_fecha_sel.weekday())
        domingo = lunes + timedelta(days=6)
        
        col_w1, col_w2, col_w3 = st.columns([1, 2, 1])
        with col_w1:
            if st.button("⬅️ Semana Ant.", use_container_width=True):
                st.session_state.app_fecha_sel -= timedelta(days=7)
                st.rerun()
        with col_w2:
            st.markdown(f"<h3 style='text-align: center; margin-top: 0; color: #2C3E50;'>Semana del {lunes.strftime('%d/%m')} al {domingo.strftime('%d/%m')}</h3>", unsafe_allow_html=True)
        with col_w3:
            if st.button("Sig. Semana ➡️", use_container_width=True):
                st.session_state.app_fecha_sel += timedelta(days=7)
                st.rerun()
                
        df_sem_clinica = cargar_tabla("Clinica")
        df_sem_personal = cargar_tabla("Personal") 
        mapa_info_pacientes = obtener_info_completa_pacientes() 
        
        cols_sem = st.columns([1, 1, 1, 1, 1, 1, 1, 0.01])
        dias_nombres_cortos = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
        
        for i in range(7):
            dia_actual = lunes + timedelta(days=i)
            dia_str = dia_actual.strftime("%Y-%m-%d")
            es_hoy_sem = (dia_actual == date.today())
            
            with cols_sem[i]:
                btn_type = "primary" if es_hoy_sem else "secondary"
                if st.button(f"{dias_nombres_cortos[i]} {dia_actual.strftime('%d')}", key=f"btn_sem_{dia_str}", use_container_width=True, type=btn_type):
                    st.session_state.app_fecha_sel = dia_actual
                    st.rerun()
                    
                eventos_del_dia = []
                
                # 1. Cargar Clínica
                if not df_sem_clinica.empty and 'Fecha' in df_sem_clinica.columns:
                    df_dia_c = df_sem_clinica[(df_sem_clinica['Fecha'] == dia_str) & (df_sem_clinica['Paciente'].astype(str).str.strip() != "") & (df_sem_clinica['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO")]
                    for _, row_c in df_dia_c.iterrows():
                        hora_raw = str(row_c['Hora']).replace('🔴', '').strip()
                        eventos_del_dia.append({
                            'hora': hora_raw,
                            'tipo': 'clinica',
                            'texto': str(row_c['Paciente']).strip(),
                            'motivo': str(row_c['Detalle / Motivo']).strip()
                        })
                        
                # 2. Cargar Personal
                if not df_sem_personal.empty and 'Fecha' in df_sem_personal.columns:
                    df_dia_p = df_sem_personal[(df_sem_personal['Fecha'] == dia_str) & (df_sem_personal['Actividad'].astype(str).str.strip() != "")]
                    for _, row_p in df_dia_p.iterrows():
                        actividad = str(row_p['Actividad']).strip()
                        if not actividad.startswith("🩺 Atendiendo"):
                            hora_raw = str(row_p['Hora']).replace('🔴', '').strip()
                            eventos_del_dia.append({
                                'hora': hora_raw,
                                'tipo': 'personal',
                                'texto': actividad,
                                'categoria': str(row_p['Categoría']).strip()
                            })
                            
                # 3. Mostrar combinados y ordenados por hora con TOOLTIPS CSS NATIVOS
                if eventos_del_dia:
                    eventos_del_dia.sort(key=lambda x: x['hora'])
                    
                    for ev in eventos_del_dia:
                        if ev['tipo'] == 'clinica':
                            mot_c = ev['motivo']
                            pac_n = str(ev['texto']).strip()
                            
                            info = mapa_info_pacientes.get(pac_n.upper(), {})
                            edad_tt = info.get('edad', '') if info.get('edad', '') else '-'
                            diag_tt = info.get('diag', '') if info.get('diag', '') else '-'
                            tel_tt = info.get('tel', '') if info.get('tel', '') else '-'
                            
                            tooltip_html = f"<strong>👤 {pac_n}</strong><br>🎂 Edad: {edad_tt}<br>🩺 Dg: {diag_tt}<br>📞 Tel: {tel_tt}"
                            
                            if mot_c == "Pauta Online 💻": icon, color_borde = "💻", "#9b59b6"
                            elif mot_c == "Gimnasio 🏋️": icon, color_borde = "🏋️", "#e67e22"
                            elif mot_c == "Personal / Trámite 🛑": icon, color_borde = "🛑", "#e74c3c"
                            else: icon, color_borde = "🩺", "#3498db"
                            
                            st.markdown(f"""
                            <div class="kine-tooltip">
                                <div style='font-size: 0.85rem; line-height: 1.3; background: white; padding: 8px; border-radius: 6px; border-left: 4px solid {color_borde}; margin-bottom: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); cursor: help;'>
                                    <strong style='color: #2C3E50;'>{ev['hora']}</strong><br>
                                    <span style='color: #7f8c8d; font-size: 0.75rem;'>{icon} {ev['texto']}</span>
                                </div>
                                <div class="kine-tooltiptext">{tooltip_html}</div>
                            </div>
                            """, unsafe_allow_html=True)
                        else:
                            cat = ev.get('categoria', '')
                            if cat == "Compras": icon, color_borde = "🛒", "#f1c40f"
                            elif cat == "Salud": icon, color_borde = "⚕️", "#2ecc71"
                            elif cat == "Gimnasio": icon, color_borde = "🏋️", "#e67e22"
                            elif cat == "Mascota": icon, color_borde = "🐕", "#d35400"
                            elif cat == "Estudios": icon, color_borde = "📚", "#8e44ad"
                            elif cat == "Tiempo para mí": icon, color_borde = "☕", "#34495e"
                            elif cat == "Clínica": icon, color_borde = "🩺", "#3498db"
                            else: icon, color_borde = "📌", "#7f8c8d"
                            
                            tooltip_html = f"<strong>📌 Actividad:</strong><br>{ev['texto']}<br><br><strong>🏷️ Categoría:</strong><br>{cat}"
                            
                            st.markdown(f"""
                            <div class="kine-tooltip">
                                <div style='font-size: 0.85rem; line-height: 1.3; background: #fdfbf7; padding: 8px; border-radius: 6px; border-left: 4px solid {color_borde}; margin-bottom: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); border-right: 1px solid #eee; border-top: 1px solid #eee; border-bottom: 1px solid #eee; cursor: help;'>
                                    <strong style='color: #2C3E50;'>{ev['hora']}</strong><br>
                                    <span style='color: #95a5a6; font-size: 0.75rem; font-style: italic;'>{icon} {ev['texto']}</span>
                                </div>
                                <div class="kine-tooltiptext">{tooltip_html}</div>
                            </div>
                            """, unsafe_allow_html=True)
                else:
                    st.markdown("<div style='font-size: 0.9rem; color: #bdc3c7; text-align: center; margin-top: 15px; margin-bottom: 15px;'>Libre 🟢</div>", unsafe_allow_html=True)

    with tab1:
        col_t1, col_t2 = st.columns([3, 1])
        with col_t1: 
            st.header(f"📅 Agenda Diaria - {fecha_visual}")
            if es_hoy:
                try:
                    ahora_chile = pd.Timestamp.now('America/Santiago')
                    inicio_dia = ahora_chile.replace(hour=8, minute=0, second=0, microsecond=0)
                    fin_dia = ahora_chile.replace(hour=20, minute=30, second=0, microsecond=0)
                    if inicio_dia <= ahora_chile <= fin_dia:
                        total_minutos = (fin_dia - inicio_dia).total_seconds() / 60
                        minutos_transcurridos = (ahora_chile - inicio_dia).total_seconds() / 60
                        pct = max(0, min(100, (minutos_transcurridos / total_minutos) * 100))
                        hora_actual_str = ahora_chile.strftime('%H:%M')
                        hora_actual_time = ahora_chile.time()
                        
                        texto_proximo = ""
                        for i_h, h_str_b in enumerate(horas_30_min):
                            h_obj_b = datetime.strptime(h_str_b, "%H:%M").time()
                            if h_obj_b > hora_actual_time and i_h < len(df_clinica) and i_h < len(df_personal):
                                pac_b = str(df_clinica.at[i_h, 'Paciente']).strip()
                                mot_b = str(df_clinica.at[i_h, 'Detalle / Motivo']).strip()
                                act_b = str(df_personal.at[i_h, 'Actividad']).strip()
                                
                                evento_b = ""
                                if pac_b != "" and pac_b.upper() != "ALMUERZO":
                                    if mot_b == "Pauta Online 💻":
                                        evento_b = f"Pauta Online: {pac_b}"
                                    else:
                                        evento_b = f"Paciente: {pac_b}"
                                elif mot_b in ["Gimnasio 🏋️", "Personal / Trámite 🛑"]:
                                    evento_b = mot_b.replace(' 🏋️', '').replace(' 🛑', '')
                                elif pac_b.upper() == "ALMUERZO":
                                    evento_b = "Almuerzo"
                                elif act_b != "":
                                    evento_b = act_b.replace("🩺 Atendiendo: ", "Paciente: ")
                                    
                                if evento_b != "":
                                    hora_evento_dt = ahora_chile.replace(hour=h_obj_b.hour, minute=h_obj_b.minute, second=0, microsecond=0)
                                    mins_faltantes = int((hora_evento_dt - ahora_chile).total_seconds() / 60)
                                    texto_proximo = f"<div style='margin-top: 15px; padding-top: 12px; border-top: 1px dashed #bdc3c7;'><span style='color: #e67e22; font-size: 0.95rem; font-weight: bold;'>👉 Próximo a las {h_str_b}: {evento_b} (en {mins_faltantes} min)</span></div>"
                                    break
                                    
                        if texto_proximo == "":
                            texto_proximo = "<div style='margin-top: 15px; padding-top: 12px; border-top: 1px dashed #bdc3c7;'><span style='color: #18BC9C; font-size: 0.95rem; font-weight: bold;'>👉 No hay más eventos agendados. ¡Turno terminado! 🎉</span></div>"

                        linea_html = f"""
                        <div style="margin: 25px 0 35px 0; padding: 15px 20px; background: white; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,0.1); border: 1px solid #f0f2f6;">
                            <p style="margin-top: 0; margin-bottom: 20px; color: #2C3E50; font-weight: bold; font-size: 0.95rem;">
                                ⏳ Tracking de Jornada (Faltan {int(total_minutos - minutos_transcurridos)} min para terminar el día)
                            </p>
                            <div style="position: relative; width: 100%; height: 6px; background-color: #E0E6ED; border-radius: 3px;">
                                <div style="position: absolute; left: 0; top: 0; height: 100%; width: {pct}%; background-color: #E74C3C; border-radius: 3px;"></div>
                                <div style="position: absolute; left: {pct}%; top: -7px; transform: translateX(-50%); width: 20px; height: 20px; background-color: #E74C3C; border-radius: 50%; border: 3px solid white; box-shadow: 0 2px 4px rgba(0,0,0,0.2);"></div>
                                <div style="position: absolute; left: {pct}%; top: -35px; transform: translateX(-50%); background-color: #E74C3C; color: white; padding: 4px 8px; border-radius: 6px; font-size: 0.8rem; font-weight: bold; z-index: 10;">{hora_actual_str}</div>
                            </div>
                            <div style="display: flex; justify-content: space-between; color: #95a5a6; font-size: 0.8rem; font-weight: 600; margin-top: 15px;">
                                <span>08:00</span>
                                <span>14:00</span>
                                <span>20:30</span>
                            </div>
                            {texto_proximo}
                        </div>
                        """
                        st.markdown(linea_html, unsafe_allow_html=True)
                except: pass
                
        with col_t2:
            st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
            btn_guardar_clinica = st.button("💾 Guardar Cambios", use_container_width=True, type="primary", key="btn_save_clinica")
        
        with st.expander("⚡ Agendar / Paquetes / Reagendar / Eliminar"):
            tab_ex, tab_ag, tab_re, tab_del = st.tabs(["➕ Un Paciente Existente", "🔄 Múltiples Sesiones", "✂️ Reagendar Cita", "🗑️ Eliminar Cita"])
            
            with tab_ex:
                lista_pacs = obtener_lista_pacientes()
                if not lista_pacs:
                    st.info("Primero agrega un paciente manualmente en la tabla inferior o en Fichas Clínicas.")
                else:
                    col_e1, col_e2, col_e3 = st.columns(3)
                    with col_e1:
                        pac_ex = st.selectbox("1. Paciente Existente:", ["-- Selecciona --"] + lista_pacs)
                        mot_ex = st.selectbox("Motivo de sesión:", ["Rehabilitación", "Entrenamiento", "Preventivo", "Pauta Online 💻"], key="mot_ex")
                    with col_e2:
                        hora_ex = st.selectbox(f"2. Hora (para este día):", horas_30_min, key="hora_ex")
                    with col_e3:
                        st.markdown("<br><br>", unsafe_allow_html=True)
                        btn_ex = st.button("🚀 Agendar en esta hora", use_container_width=True)
                    if btn_ex:
                        if pac_ex == "-- Selecciona --": st.error("Por favor selecciona un paciente.")
                        else:
                            idx_ex = df_clinica.index[df_clinica['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == hora_ex].tolist()[0]
                            if str(df_clinica.at[idx_ex, 'Paciente']).strip() != "": st.error("⚠️ Esta hora ya está ocupada.")
                            else:
                                with st.spinner("Agendando..."):
                                    df_clinica.at[idx_ex, 'Paciente'] = pac_ex
                                    df_clinica.at[idx_ex, 'Detalle / Motivo'] = mot_ex
                                    df_clinica.at[idx_ex, 'Dirección'] = mapa_direcciones.get(pac_ex.upper(), "")
                                    df_clinica.at[idx_ex, 'Minutos de Viaje'] = 0
                                    df_clinica.at[idx_ex, 'Pago'] = "No pagada ❌"
                                    df_clinica.at[idx_ex, 'Boleta'] = "-"
                                    df_clinica.at[idx_ex, 'N° Sesión'] = ""
                                    guardar_dia("Clinica", fecha_str, df_clinica)
                                    if ejecutar_barrido_billeteras():
                                        st.toast("⛽ ¡El Tanque cubrió esta sesión automáticamente!")
                                    st.success(f"✅ ¡{pac_ex} agendado a las {hora_ex}!")
                                    time.sleep(1)
                                    st.rerun()

            with tab_ag:
                col_m1, col_m2, col_m3 = st.columns(3)
                with col_m1:
                    m_paciente = st.text_input("Paciente:")
                    m_motivo = st.selectbox("Motivo:", ["Rehabilitación", "Entrenamiento", "Preventivo", "Pauta Online 💻"])
                    m_sesiones = st.number_input("N° de sesiones:", min_value=1, value=10, step=1)
                with col_m2:
                    m_fecha_inicio = st.date_input("Inicio:")
                    m_hora = st.selectbox("Hora:", horas_30_min)
                    dias_map = {"Lunes": 0, "Martes": 1, "Miércoles": 2, "Jueves": 3, "Viernes": 4, "Sábado": 5, "Domingo": 6}
                    m_dias = st.multiselect("Días:", list(dias_map.keys()), default=["Lunes", "Miércoles"])
                with col_m3:
                    m_direccion = st.text_input("Dirección (opc.):")
                    m_viaje = st.number_input("Viaje (min):", min_value=0, value=0, step=1)
                    st.markdown("<br>", unsafe_allow_html=True)
                    btn_agendar = st.button("🚀 Programar", use_container_width=True)

                if btn_agendar:
                    if m_paciente.strip() == "": st.error("Ingresa el paciente.")
                    elif not m_dias: st.error("Selecciona días.")
                    else:
                        sesiones_logradas, dias_buscados = 0, 0
                        fecha_iter, dias_obj = m_fecha_inicio, [dias_map[d] for d in m_dias]
                        fechas_exitosas, fechas_ocupadas = [], []
                        with st.spinner('Agendando...'):
                            while sesiones_logradas < m_sesiones and dias_buscados < 365:
                                if fecha_iter.weekday() in dias_obj:
                                    f_str = fecha_iter.strftime("%Y-%m-%d")
                                    df_dia_futuro = cargar_datos_clinica(f_str)
                                    df_pers_futuro = cargar_datos_personal(f_str)
                                    mapa_personal_futuro = obtener_actividad_por_hora(df_pers_futuro) 
                                    idx_hora = df_dia_futuro.index[df_dia_futuro['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == m_hora].tolist()
                                    if idx_hora:
                                        idx = idx_hora[0]
                                        p_act = str(df_dia_futuro.at[idx, 'Paciente']).strip()
                                        d_act = str(df_dia_futuro.at[idx, 'Detalle / Motivo']).strip()
                                        a_act = mapa_personal_futuro.get(m_hora, "")
                                        ocupado = True if p_act != "" or d_act in ["Personal / Trámite 🛑", "Gimnasio 🏋️"] or (a_act != "" and not a_act.startswith("🩺")) else False
                                        if not ocupado:
                                            df_dia_futuro.at[idx, 'Paciente'] = m_paciente
                                            df_dia_futuro.at[idx, 'Detalle / Motivo'] = m_motivo
                                            dir_final = m_direccion
                                            if dir_final == "": dir_final = mapa_direcciones.get(m_paciente.strip().upper(), "")
                                            df_dia_futuro.at[idx, 'Dirección'] = dir_final
                                            df_dia_futuro.at[idx, 'Minutos de Viaje'] = m_viaje
                                            df_dia_futuro.at[idx, 'Pago'] = "No pagada ❌"
                                            df_dia_futuro.at[idx, 'Boleta'] = "-"
                                            df_dia_futuro.at[idx, 'N° Sesión'] = "" 
                                            exito_agendar = guardar_dia("Clinica", f_str, df_dia_futuro)
                                            if exito_agendar:
                                                fechas_exitosas.append(fecha_iter.strftime("%d/%m/%Y"))
                                                sesiones_logradas += 1
                                                time.sleep(0.3)
                                        else: fechas_ocupadas.append(fecha_iter.strftime("%d/%m/%Y"))
                                fecha_iter += timedelta(days=1)
                                dias_buscados += 1
                                
                            if sesiones_logradas > 0 and m_direccion.strip() != "":
                                df_fichas_sync = cargar_tabla("Fichas")
                                if df_fichas_sync.empty or 'Paciente' not in df_fichas_sync.columns:
                                    df_fichas_sync = pd.DataFrame(columns=['Paciente', 'Teléfono', 'Edad', 'Diagnóstico', 'Notas Clínicas', 'Valor Sesión', 'Dirección', 'Valor Pauta', 'Billetera'])
                                if 'Dirección' not in df_fichas_sync.columns: df_fichas_sync['Dirección'] = ""
                                if 'Valor Pauta' not in df_fichas_sync.columns: df_fichas_sync['Valor Pauta'] = ""
                                if 'Billetera' not in df_fichas_sync.columns: df_fichas_sync['Billetera'] = 0.0
                                
                                mask_f = df_fichas_sync['Paciente'].astype(str).str.strip().str.upper() == m_paciente.strip().upper()
                                if mask_f.any():
                                    idx_f = df_fichas_sync[mask_f].index[0]
                                    if str(df_fichas_sync.at[idx_f, 'Dirección']).strip() != m_direccion.strip():
                                        df_fichas_sync.at[idx_f, 'Dirección'] = m_direccion.strip()
                                        guardar_tabla("Fichas", df_fichas_sync)
                                else:
                                    nueva_fila = pd.DataFrame({'Paciente': [m_paciente.strip().title()], 'Teléfono': [""], 'Edad': [""], 'Diagnóstico': [""], 'Notas Clínicas': [""], 'Valor Sesión': [""], 'Dirección': [m_direccion.strip()], 'Valor Pauta': [""], 'Billetera': [0.0]})
                                    df_fichas_sync = pd.concat([df_fichas_sync, nueva_fila], ignore_index=True)
                                    guardar_tabla("Fichas", df_fichas_sync)
                            
                            if ejecutar_barrido_billeteras():
                                st.toast("⛽ ¡El Tanque cubrió las sesiones agendadas automáticamente!")

                        if sesiones_logradas == m_sesiones: st.success("✅ ¡Agendado!")
                        else: st.warning(f"⚠️ Solo se agendaron {sesiones_logradas}.")
                        st.rerun()

            with tab_re:
                sesiones_activas = df_clinica[(df_clinica['Paciente'].str.strip() != "") & (df_clinica['Paciente'].str.upper() != "ALMUERZO")]
                opciones_citas = ["-- Selecciona --"] + [f"{str(r['Hora']).replace('🔴 ', '')} - {r['Paciente']}" for i, r in sesiones_activas.iterrows()]
                col_r1, col_r2, col_r3 = st.columns(3)
                with col_r1:
                    cita_origen = st.selectbox("Cita de hoy:", opciones_citas)
                    accion_reagendar = st.radio("Acción:", ["Mover", "Duplicar"])
                with col_r2:
                    fecha_destino = st.date_input("Nueva fecha:", value=st.session_state.app_fecha_sel + timedelta(days=1))
                    hora_destino = st.selectbox("Nueva hora:", horas_30_min, key="hora_destino_reagendar")
                with col_r3:
                    st.markdown("<br><br>", unsafe_allow_html=True)
                    btn_reagendar = st.button("🚀 Ejecutar", use_container_width=True)
                
                if btn_reagendar and cita_origen != "-- Selecciona --":
                    hora_origen = cita_origen.split(" - ")[0].replace("🔴 ", "").replace("🔴", "").strip()
                    idx_origen_list = df_clinica.index[df_clinica['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == hora_origen].tolist()
                    
                    if idx_origen_list:
                        fila_origen = df_clinica.iloc[idx_origen_list[0]].copy()
                        f_dest_str = fecha_destino.strftime("%Y-%m-%d")
                        
                        with st.spinner("Procesando reagendamiento..."):
                            es_mismo_dia = (f_dest_str == fecha_str)
                            
                            df_target = df_clinica.copy() if es_mismo_dia else cargar_datos_clinica(f_dest_str)
                            idx_dest_list = df_target.index[df_target['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == hora_destino].tolist()
                            
                            if idx_dest_list:
                                idx_dest = idx_dest_list[0]
                                paciente_dest = str(df_target.at[idx_dest, 'Paciente']).strip()
                                
                                if paciente_dest != "" and paciente_dest.upper() != "ALMUERZO":
                                    st.error("⚠️ La hora de destino ya está ocupada.")
                                else:
                                    # 1. PEGAR EN EL DESTINO
                                    df_target.at[idx_dest, 'Paciente'] = str(fila_origen['Paciente'])
                                    df_target.at[idx_dest, 'Detalle / Motivo'] = str(fila_origen['Detalle / Motivo'])
                                    df_target.at[idx_dest, 'Dirección'] = str(fila_origen['Dirección'])
                                    df_target.at[idx_dest, 'Minutos de Viaje'] = int(fila_origen.get('Minutos de Viaje', 0))
                                    df_target.at[idx_dest, 'Pago'] = "No pagada ❌"
                                    df_target.at[idx_dest, 'Boleta'] = "-"
                                    df_target.at[idx_dest, 'N° Sesión'] = "" 
                                    
                                    # 2. MODIFICAR EL ORIGEN (SI ES MOVER)
                                    df_origen = df_target if es_mismo_dia else df_clinica.copy()
                                    if accion_reagendar == "Mover":
                                        idx_orig = idx_origen_list[0]
                                        df_origen.at[idx_orig, 'Paciente'] = ""
                                        df_origen.at[idx_orig, 'Detalle / Motivo'] = "-"
                                        df_origen.at[idx_orig, 'Dirección'] = ""
                                        df_origen.at[idx_orig, 'Minutos de Viaje'] = 0
                                        df_origen.at[idx_orig, 'Pago'] = "-"
                                        df_origen.at[idx_orig, 'Boleta'] = "-"
                                        df_origen.at[idx_orig, 'N° Sesión'] = ""
                                        
                                    # 3. GUARDADO ANTI-CHOQUE (Una sola vez a Google Sheets)
                                    try:
                                        hoja_segura = obtener_hoja("Clinica")
                                        datos_seguros = hoja_segura.get_all_records()
                                        df_bd = pd.DataFrame(datos_seguros) if datos_seguros else pd.DataFrame()
                                        
                                        if not df_bd.empty and 'Fecha' in df_bd.columns:
                                            df_bd = df_bd[df_bd['Fecha'] != fecha_str]
                                            if not es_mismo_dia:
                                                df_bd = df_bd[df_bd['Fecha'] != f_dest_str]
                                                
                                        df_origen_guardar = df_origen.copy()
                                        df_origen_guardar['Hora'] = df_origen_guardar['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip()
                                        df_origen_guardar.insert(0, 'Fecha', fecha_str)
                                        
                                        if not es_mismo_dia:
                                            df_target_guardar = df_target.copy()
                                            df_target_guardar['Hora'] = df_target_guardar['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip()
                                            df_target_guardar.insert(0, 'Fecha', f_dest_str)
                                            df_final = pd.concat([df_bd, df_origen_guardar, df_target_guardar], ignore_index=True)
                                        else:
                                            df_final = pd.concat([df_bd, df_origen_guardar], ignore_index=True)
                                            
                                        guardar_tabla("Clinica", df_final)
                                        exito_r = True
                                    except Exception as e:
                                        st.error(f"Error en base de datos: {e}")
                                        exito_r = False
                                        
                                    if ejecutar_barrido_billeteras():
                                        st.toast("⛽ ¡El Tanque cubrió la reagendación automáticamente!")
                                        
                                    if exito_r:
                                        st.success("✅ ¡Listo! La cita ha sido reagendada a la perfección.")
                                        time.sleep(1.5)
                                        st.rerun()
                            else:
                                st.error(f"⚠️ No se encontró la hora {hora_destino} en el día destino.")

            with tab_del:
                sesiones_activas_del = df_clinica[(df_clinica['Paciente'].str.strip() != "") & (df_clinica['Paciente'].str.upper() != "ALMUERZO")]
                if sesiones_activas_del.empty:
                    st.info("🟢 No hay citas agendadas para este día.")
                else:
                    opciones_citas_del = ["-- Selecciona --"] + [f"{str(r['Hora']).replace('🔴 ', '')} - {r['Paciente']}" for i, r in sesiones_activas_del.iterrows()]
                    col_d1, col_d2 = st.columns([3, 1])
                    with col_d1:
                        cita_eliminar = st.selectbox("Selecciona la cita a eliminar:", opciones_citas_del)
                    with col_d2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        btn_eliminar_cita = st.button("🗑️ Eliminar Sesión", use_container_width=True, type="primary")
                    
                    if btn_eliminar_cita and cita_eliminar != "-- Selecciona --":
                        hora_eliminar = cita_eliminar.split(" - ")[0].replace("🔴 ", "").replace("🔴", "").strip()
                        idx_eliminar_list = df_clinica.index[df_clinica['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == hora_eliminar].tolist()
                        
                        if idx_eliminar_list:
                            idx_elim = idx_eliminar_list[0]
                            with st.spinner("Liberando la hora..."):
                                df_clinica.at[idx_elim, 'Paciente'] = ""
                                df_clinica.at[idx_elim, 'Detalle / Motivo'] = "-"
                                df_clinica.at[idx_elim, 'Dirección'] = ""
                                df_clinica.at[idx_elim, 'Minutos de Viaje'] = 0
                                df_clinica.at[idx_elim, 'Pago'] = "-"
                                df_clinica.at[idx_elim, 'Boleta'] = "-"
                                df_clinica.at[idx_elim, 'N° Sesión'] = ""
                                df_clinica.at[idx_elim, 'Abono ($)'] = ""
                                
                                guardar_dia("Clinica", fecha_str, df_clinica)
                                st.success("✅ ¡Cita eliminada y bloque liberado exitosamente!")
                                time.sleep(1)
                                st.rerun()

        with st.expander("🔍 Buscador de Pacientes"):
            lista_pacientes_buscador = obtener_lista_pacientes()
            if not lista_pacientes_buscador: st.info("No hay pacientes agendados.")
            else:
                paciente_buscar = st.selectbox("Selecciona un paciente:", ["-- Selecciona --"] + lista_pacientes_buscador, key="buscador_paciente_cal")
                if paciente_buscar != "-- Selecciona --":
                    df_full_clinica = cargar_tabla("Clinica")
                    if not df_full_clinica.empty and 'Paciente' in df_full_clinica.columns:
                        df_filtro = df_full_clinica[df_full_clinica['Paciente'].astype(str).str.strip().str.upper() == paciente_buscar.upper()]
                        if not df_filtro.empty:
                            df_resumen = df_filtro[['Fecha', 'Hora', 'Detalle / Motivo', 'Estado', 'Pago']].sort_values(by=['Fecha', 'Hora'])
                            st.dataframe(df_resumen, use_container_width=True, hide_index=True)
                            
                            st.markdown("🎯 **Ir directamente al día para editar:**")
                            col_b1, col_b2 = st.columns([3, 1])
                            with col_b1:
                                opciones_sesiones = ["-- Elige una sesión --"] + [f"{r['Fecha']} a las {r['Hora']} ({r['Pago']})" for i, r in df_resumen.iterrows()]
                                sesion_a_editar = st.selectbox("Seleccionar sesión", opciones_sesiones, label_visibility="collapsed")
                            with col_b2:
                                if st.button("🚀 Viajar al Día", use_container_width=True):
                                    if sesion_a_editar != "-- Elige una sesión --":
                                        fecha_destino_str = sesion_a_editar.split(" a las ")[0]
                                        try:
                                            fecha_obj = datetime.strptime(fecha_destino_str, "%Y-%m-%d").date()
                                            st.session_state.app_fecha_sel = fecha_obj
                                            st.session_state.app_mes_cal = fecha_obj.replace(day=1)
                                            st.session_state.app_vista = "dia"
                                            st.rerun()
                                        except: pass
                                    else: st.error("Selecciona una cita válida de la lista.")
                        else: st.warning("No se encontraron sesiones.")

        with st.expander("📲 Enviar a Google Calendar"):
            correo_cal = st.text_input("Tu correo de Google Calendar (al que compartiste el acceso):", value="")
            if st.button("🚀 Sincronizar este día", type="primary", use_container_width=True):
                if correo_cal.strip() == "":
                    st.error("Debes ingresar tu correo.")
                else:
                    try:
                        from googleapiclient.discovery import build
                        with st.spinner("Creando eventos en tu calendario..."):
                            service = build('calendar', 'v3', credentials=credenciales_gcp)
                            eventos_creados = 0
                            
                            for idx, row in df_clinica.iterrows():
                                pac = str(row['Paciente']).strip()
                                motivo = str(row['Detalle / Motivo']).strip()
                                
                                if pac != "" and pac.upper() != "ALMUERZO" and motivo != "Pauta Online 💻":
                                    hora = str(row['Hora']).replace("🔴", "").strip()
                                    direccion = str(row['Dirección']).strip()
                                    min_viaje = int(row['Minutos de Viaje'])
                                    
                                    h_ini = datetime.strptime(f"{fecha_str} {hora}", "%Y-%m-%d %H:%M")
                                    h_fin = h_ini + timedelta(minutes=45)
                                    minutos_aviso = 30 + min_viaje
                                    
                                    evento = {
                                        'summary': f'🩺 Kine: {pac}',
                                        'location': direccion,
                                        'description': f'Motivo: {motivo}',
                                        'start': {'dateTime': h_ini.strftime('%Y-%m-%dT%H:%M:%S'), 'timeZone': 'America/Santiago'},
                                        'end': {'dateTime': h_fin.strftime('%Y-%m-%dT%H:%M:%S'), 'timeZone': 'America/Santiago'},
                                        'reminders': {'useDefault': False, 'overrides': [{'method': 'popup', 'minutes': minutos_aviso}]},
                                    }
                                    service.events().insert(calendarId=correo_cal, body=evento).execute()
                                    eventos_creados += 1
                            if eventos_creados > 0:
                                st.success(f"✅ ¡Éxito! Se crearon {eventos_creados} eventos en tu Google Calendar para hoy.")
                            else:
                                st.info("No hay pacientes agendados para sincronizar hoy.")
                    except ImportError:
                        st.error("🚨 Falta instalar la librería. Ve a tu GitHub y agrega `google-api-python-client` en tu archivo `requirements.txt`.")
                    except Exception as e:
                        st.error(f"🚨 Error de permisos con Google: {e}")

        with st.expander("📍 Viajes y Tiempos"):
            ubicacion_gps = streamlit_geolocation()
            direccion_base = st.text_input("O escribe tu base:", value="Gomez Carreño, Viña del Mar")
            if st.button("⚡ Calcular Tiempos Automáticos de Hoy"):
                with st.spinner("Calculando..."):
                    origen_final = direccion_base
                    fallos = 0
                    if ubicacion_gps and ubicacion_gps.get('latitude') is not None: origen_final = (ubicacion_gps['latitude'], ubicacion_gps['longitude'])
                    for idx in df_clinica.index:
                        dir_paciente, hora_paciente = str(df_clinica.at[idx, 'Dirección']).strip(), str(df_clinica.at[idx, 'Hora']).replace("🔴 ", "").replace("🔴", "").strip()
                        if dir_paciente != "":
                            minutos_gps = calcular_tiempo_gps(origen_final, dir_paciente)
                            if minutos_gps > 0: df_clinica.at[idx, 'Minutos de Viaje'] = minutos_gps
                            else: fallos += 1
                    exito = guardar_dia("Clinica", fecha_str, df_clinica)
                    if exito: 
                        if fallos > 0: st.warning(f"Se calculó, pero el mapa falló en {fallos} dirección(es). Pon los minutos manualmente.")
                        else: st.success("¡Calculado!")
                    st.rerun()

        st.caption("💡 Tip: Si el pago incluyó Boleta SII, márcalo en la columna 'Boleta SII' para que el Dashboard separe la retención de tus ganancias líquidas.")
        df_clinica_editado = st.data_editor(
            df_clinica, use_container_width=True, hide_index=True, num_rows="dynamic", key=f"editor_clinica_{fecha_str}",
            column_order=("Hora", "Paciente", "Detalle / Motivo", "Dirección", "Minutos de Viaje", "Hora de Salida", "Ruta Maps", "Recordatorio", "Estado", "N° Sesión", "Pago", "Abono ($)", "Boleta"),
            column_config={
                "Hora": st.column_config.TextColumn("Hora", disabled=True),
                "Detalle / Motivo": st.column_config.SelectboxColumn("Motivo", options=["Rehabilitación", "Entrenamiento", "Preventivo", "Pauta Online 💻", "Personal / Trámite 🛑", "Gimnasio 🏋️", "-"]),
                "Dirección": st.column_config.TextColumn("Dirección"),
                "Minutos de Viaje": st.column_config.NumberColumn("Min. Viaje", min_value=0, step=1),
                "Hora de Salida": st.column_config.TextColumn("Salida", disabled=True),
                "Ruta Maps": st.column_config.LinkColumn("🗺️ Mapa", disabled=True, display_text="Ver Mapa"),
                "Recordatorio": st.column_config.LinkColumn("📲 WhatsApp", disabled=True, display_text="Enviar"),
                "Estado": st.column_config.TextColumn("Estado", disabled=True),
                "N° Sesión": st.column_config.TextColumn("Sesión", help="Calculado auto."),
                "Pago": st.column_config.SelectboxColumn("Pago", options=["No pagada ❌", "Pagada ✅", "Abono Parcial ⏳", "Descontar Billetera 💳", "Saldada con Billetera ✅", "Pagada con Billetera ✅", "Pagada (Excedente) ✅", "-"]),
                "Abono ($)": st.column_config.TextColumn("Abono Efectivo ($)", help="Escribe en miles (ej: 30)"),
                "Boleta": st.column_config.SelectboxColumn("Boleta SII", options=["Sí 🧾", "No 🚫", "-"], help="¿Emitiste Boleta de Honorarios para este ingreso?")
            }
        )
        if btn_guardar_clinica:
            df_fichas_sync = cargar_tabla("Fichas")
            if df_fichas_sync.empty or 'Paciente' not in df_fichas_sync.columns:
                df_fichas_sync = pd.DataFrame(columns=['Paciente', 'Teléfono', 'Edad', 'Diagnóstico', 'Notas Clínicas', 'Valor Sesión', 'Dirección', 'Valor Pauta', 'Billetera'])
            if 'Dirección' not in df_fichas_sync.columns: df_fichas_sync['Dirección'] = ""
            if 'Valor Pauta' not in df_fichas_sync.columns: df_fichas_sync['Valor Pauta'] = ""
            if 'Billetera' not in df_fichas_sync.columns: df_fichas_sync['Billetera'] = 0.0
            
            df_fichas_sync['Billetera'] = pd.to_numeric(df_fichas_sync['Billetera'], errors='coerce').fillna(0.0)
            
            cambios_fichas = False
            mapa_val = obtener_valor_por_paciente()
            mapa_pau = obtener_valor_pauta_por_paciente()
            
            for idx, r in df_clinica_editado.iterrows():
                pac = str(r['Paciente']).strip()
                dir_cal = str(r['Dirección']).strip()
                if pac != "" and pac.upper() != "ALMUERZO":
                    mask_f = df_fichas_sync['Paciente'].astype(str).str.strip().str.upper() == pac.upper()
                    if mask_f.any():
                        idx_f = df_fichas_sync[mask_f].index[0]
                        if dir_cal != "" and dir_cal != "-" and str(df_fichas_sync.at[idx_f, 'Dirección']).strip() != dir_cal:
                            df_fichas_sync.at[idx_f, 'Dirección'] = dir_cal
                            cambios_fichas = True
                    elif dir_cal != "" and dir_cal != "-":
                        nueva_fila = pd.DataFrame({'Paciente': [pac.title()], 'Teléfono': [""], 'Edad': [""], 'Diagnóstico': [""], 'Notas Clínicas': [""], 'Valor Sesión': [""], 'Dirección': [dir_cal], 'Valor Pauta': [""], 'Billetera': [0.0]})
                        df_fichas_sync = pd.concat([df_fichas_sync, nueva_fila], ignore_index=True)
                        cambios_fichas = True
                        idx_f = df_fichas_sync.index[-1]
                    else:
                        continue 
                        
                    pago_est = str(r['Pago']).strip()
                    abono_val = parse_dinero(r['Abono ($)'])
                    df_clinica_editado.at[idx, 'Abono ($)'] = str(int(abono_val)) if abono_val > 0 else ""

                    motivo = str(r['Detalle / Motivo']).strip()
                    val_ses = mapa_pau.get(pac.upper(), 0.0) if motivo == "Pauta Online 💻" else mapa_val.get(pac.upper(), 0.0)
                    billetera_act = float(df_fichas_sync.at[idx_f, 'Billetera'])
                    
                    if abono_val > val_ses and val_ses > 0 and pago_est not in ["Pagada (Excedente) ✅"]:
                        excedente = abono_val - val_ses
                        df_fichas_sync.at[idx_f, 'Billetera'] = billetera_act + excedente
                        df_clinica_editado.at[idx, 'Pago'] = "Pagada (Excedente) ✅"
                        cambios_fichas = True
                        st.toast(f"⛽ Se guardaron ${excedente:,.0f} en el tanque de {pac}")
                    elif abono_val == val_ses and val_ses > 0 and pago_est not in ["Pagada ✅", "Pagada (Excedente) ✅", "Saldada con Billetera ✅", "Pagada con Billetera ✅"]:
                        df_clinica_editado.at[idx, 'Pago'] = "Pagada ✅"
                    elif 0 < abono_val < val_ses and pago_est not in ["Abono Parcial ⏳", "Saldada con Billetera ✅", "Pagada con Billetera ✅"]:
                        df_clinica_editado.at[idx, 'Pago'] = "Abono Parcial ⏳"
            
            if cambios_fichas:
                guardar_tabla("Fichas", df_fichas_sync)

            exito1 = guardar_dia("Clinica", fecha_str, df_clinica_editado)
            exito2 = guardar_dia("Personal", fecha_str, df_personal)
            
            if exito1:
                if ejecutar_barrido_billeteras():
                    st.toast("⛽ 👋 El Tanque Mágico descontó sesiones impagas automáticamente!")
                        
            if exito1 and exito2:
                st.success("¡Agenda guardada y Tanque de Bencina sincronizado!")
                time.sleep(1.5)
                st.rerun()

    with tab2:
        col_p1, col_p2 = st.columns([3, 1])
        with col_p1: st.header(f"🕰️ Horario Personal - {fecha_visual}")
        with col_p2:
            st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
            btn_guardar_personal = st.button("💾 Guardar Personal", use_container_width=True, type="primary", key="btn_save_personal")
            
        with st.expander("⏳ Bloqueos de Agenda (Por Horas o Día Completo)"):
            tab_bloq_hora, tab_bloq_dia = st.tabs(["⏱️ Por Horas", "🚫 Día Completo"])
            
            with tab_bloq_hora:
                col_b1, col_b2, col_b3 = st.columns(3)
                with col_b1:
                    hora_inicio_b = st.selectbox("Desde las:", horas_30_min, key="h_ini_bloqueo")
                    duracion_b = st.selectbox("Duración:", ["30 minutos", "60 minutos (1 hora)", "90 minutos (1.5 horas)", "120 minutos (2 horas)", "180 minutos (3 horas)", "240 minutos (4 horas)"])
                with col_b2:
                    act_b = st.text_input("Actividad:")
                    cat_b = st.selectbox("Categoría:", ["Compras", "Salud", "Gimnasio", "Mascota", "Estudios", "Tiempo para mí", "Clínica", "General", "-"], key="cat_b")
                with col_b3:
                    st.markdown("<br><br>", unsafe_allow_html=True)
                    btn_aplicar_bloqueo = st.button("🚀 Aplicar Bloqueo", use_container_width=True)
                    
                if btn_aplicar_bloqueo:
                    if act_b.strip() == "": st.error("Escribe el nombre de la actividad.")
                    else:
                        slots_necesarios = int(duracion_b.split(" ")[0]) // 30
                        idx_inicio = df_personal.index[df_personal['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == hora_inicio_b].tolist()[0]
                        idx_fin = min(idx_inicio + slots_necesarios, len(df_personal))
                        
                        with st.spinner("Bloqueando..."):
                            for i in range(idx_inicio, idx_fin):
                                if not str(df_personal.at[i, 'Actividad']).startswith("🩺 Atendiendo"):
                                    df_personal.at[i, 'Actividad'] = act_b
                                    df_personal.at[i, 'Categoría'] = cat_b
                            guardar_dia("Personal", fecha_str, df_personal)
                            st.success(f"✅ ¡Bloqueo de {duracion_b} aplicado!")
                            time.sleep(1)
                            st.rerun()

            with tab_bloq_dia:
                motivo_dia = st.text_input("Motivo del bloqueo (ej: Feriado, Vacaciones, Trámites, Enfermedad):", key="motivo_dia_completo")
                col_bd1, col_bd2 = st.columns(2)
                with col_bd1:
                    btn_bloquear_dia = st.button("🚫 Bloquear Día Completo", use_container_width=True, type="primary")
                with col_bd2:
                    btn_desbloquear_dia = st.button("🔓 Liberar Día Completo", use_container_width=True)
                    
                if btn_bloquear_dia:
                    if motivo_dia.strip() == "": st.error("Escribe un motivo primero.")
                    else:
                        with st.spinner("Bloqueando todo el día..."):
                            for i in range(len(df_personal)):
                                if not str(df_personal.at[i, 'Actividad']).startswith("🩺 Atendiendo"):
                                    df_personal.at[i, 'Actividad'] = motivo_dia
                                    df_personal.at[i, 'Categoría'] = "General"
                            guardar_dia("Personal", fecha_str, df_personal)
                            st.success("✅ ¡Día bloqueado completo!")
                            time.sleep(1)
                            st.rerun()
                
                if btn_desbloquear_dia:
                    with st.spinner("Liberando el día..."):
                        for i in range(len(df_personal)):
                            if not str(df_personal.at[i, 'Actividad']).startswith("🩺 Atendiendo"):
                                df_personal.at[i, 'Actividad'] = ""
                                df_personal.at[i, 'Categoría'] = "-"
                        guardar_dia("Personal", fecha_str, df_personal)
                        st.success("✅ ¡Día liberado!")
                        time.sleep(1)
                        st.rerun()

        df_personal_editado = st.data_editor(
            df_personal, use_container_width=True, hide_index=True, num_rows="dynamic", key=f"editor_personal_{fecha_str}",
            column_order=("Hora", "Actividad", "Categoría", "Notas"),
            column_config={
                "Hora": st.column_config.TextColumn("Hora", disabled=True),
                "Actividad": st.column_config.TextColumn("Actividad"),
                "Categoría": st.column_config.SelectboxColumn("Categoría", options=["Compras", "Salud", "Gimnasio", "Mascota", "Estudios", "Tiempo para mí", "Clínica", "General", "-"]),
            }
        )
        if btn_guardar_personal:
            exito = guardar_dia("Personal", fecha_str, df_personal_editado)
            if exito:
                st.success("¡Guardado!")
                st.rerun()

    with tab3:
        st.header("📁 Fichas Clínicas")
        
        with st.expander("➕ Crear Nuevo Paciente", expanded=False):
            col_n1, col_n2 = st.columns([3, 1])
            with col_n1:
                nuevo_nombre_paciente = st.text_input("Nombre completo del nuevo paciente:", key="input_nuevo_paciente")
            with col_n2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("✨ Crear Ficha", use_container_width=True, type="primary"):
                    if nuevo_nombre_paciente.strip() == "":
                        st.error("Escribe un nombre.")
                    else:
                        nombre_limpio = nuevo_nombre_paciente.strip().title()
                        df_fichas_temp = cargar_tabla("Fichas")
                        if df_fichas_temp.empty or 'Paciente' not in df_fichas_temp.columns:
                            df_fichas_temp = pd.DataFrame(columns=['Paciente', 'Teléfono', 'Edad', 'Diagnóstico', 'Notas Clínicas', 'Valor Sesión', 'Dirección', 'Valor Pauta', 'Billetera'])
                        
                        if 'Valor Pauta' not in df_fichas_temp.columns: df_fichas_temp['Valor Pauta'] = ""
                        if 'Billetera' not in df_fichas_temp.columns: df_fichas_temp['Billetera'] = 0.0
                        
                        if nombre_limpio.upper() not in df_fichas_temp['Paciente'].astype(str).str.upper().values:
                            nueva_fila = pd.DataFrame({'Paciente': [nombre_limpio], 'Teléfono': [""], 'Edad': [""], 'Diagnóstico': [""], 'Notas Clínicas': [""], 'Valor Sesión': [""], 'Dirección': [""], 'Valor Pauta': [""], 'Billetera': [0.0]})
                            df_fichas_temp = pd.concat([df_fichas_temp, nueva_fila], ignore_index=True)
                            guardar_tabla("Fichas", df_fichas_temp)
                            st.success(f"✅ ¡{nombre_limpio} agregado al sistema!")
                            time.sleep(1)
                            st.rerun()
                        else:
                            st.warning("⚠️ Este paciente ya existe.")
        
        lista_pacientes = obtener_lista_pacientes()
        if not lista_pacientes: st.info("Agrega un paciente primero.")
        else:
            paciente_seleccionado = st.selectbox("🔍 Selecciona un paciente:", ["-- Selecciona --"] + lista_pacientes, key="selector_paciente_unico")
            if paciente_seleccionado != "-- Selecciona --":
                
                # --- NUEVA FUNCIÓN: RENOMBRAR / CORREGIR NOMBRE ---
                with st.expander("✏️ Renombrar / Corregir Nombre de este Paciente"):
                    col_ren1, col_ren2 = st.columns([3, 1])
                    with col_ren1:
                        nombre_corregido = st.text_input("Nuevo nombre completo:", value=paciente_seleccionado, key="input_rename_pac")
                    with col_ren2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        btn_renombrar = st.button("🔄 Actualizar Nombre", use_container_width=True)
                    
                    if btn_renombrar:
                        nuevo_limpio = nombre_corregido.strip().title()
                        if nuevo_limpio == "" or nuevo_limpio.upper() == paciente_seleccionado.upper():
                            st.warning("Escribe un nombre diferente.")
                        else:
                            with st.spinner("Actualizando registros clínicos..."):
                                # 1. Actualizar en Fichas
                                df_f_ren = cargar_tabla("Fichas")
                                mask_f_ren = df_f_ren['Paciente'].astype(str).str.strip().str.upper() == paciente_seleccionado.upper()
                                df_f_ren.loc[mask_f_ren, 'Paciente'] = nuevo_limpio
                                guardar_tabla("Fichas", df_f_ren)
                                
                                # 2. Actualizar en Clinica (citas pasadas, hoy y futuras)
                                df_c_ren = cargar_tabla("Clinica")
                                if not df_c_ren.empty and 'Paciente' in df_c_ren.columns:
                                    mask_c_ren = df_c_ren['Paciente'].astype(str).str.strip().str.upper() == paciente_seleccionado.upper()
                                    df_c_ren.loc[mask_c_ren, 'Paciente'] = nuevo_limpio
                                    guardar_tabla("Clinica", df_c_ren)
                                
                                st.success(f"✅ ¡Nombre actualizado a {nuevo_limpio} en todo el sistema!")
                                time.sleep(1.5)
                                st.rerun()

                df_fichas = cargar_tabla("Fichas")
                if df_fichas.empty or 'Paciente' not in df_fichas.columns: 
                    df_fichas = pd.DataFrame(columns=['Paciente', 'Teléfono', 'Edad', 'Diagnóstico', 'Notas Clínicas', 'Valor Sesión', 'Dirección'])
                if 'Valor Sesión' not in df_fichas.columns: df_fichas['Valor Sesión'] = "" 
                if 'Dirección' not in df_fichas.columns: df_fichas['Dirección'] = "" 
                if 'Valor Pauta' not in df_fichas.columns: df_fichas['Valor Pauta'] = "" 
                if 'Billetera' not in df_fichas.columns: df_fichas['Billetera'] = 0.0
                
                if paciente_seleccionado not in df_fichas['Paciente'].values:
                    nueva_fila = pd.DataFrame({'Paciente': [paciente_seleccionado], 'Teléfono': [""], 'Edad': [""], 'Diagnóstico': [""], 'Notas Clínicas': [""], 'Valor Sesión': [""], 'Dirección': [""], 'Valor Pauta': [""], 'Billetera': [0.0]})
                    df_fichas = pd.concat([df_fichas, nueva_fila], ignore_index=True)
                    guardar_tabla("Fichas", df_fichas)
                    
                idx_ficha = df_fichas.index[df_fichas['Paciente'] == paciente_seleccionado][0]
                tot_sesiones, tot_pagadas, tot_adeudadas = calcular_estadisticas_globales(paciente_seleccionado)
                
                billetera_paciente = parse_dinero(df_fichas.at[idx_ficha, 'Billetera'])
                
                col_met1, col_met2, col_met3, col_met4 = st.columns(4)
                col_met1.metric("Atenciones Totales", tot_sesiones)
                col_met2.metric("Pagadas ✅", tot_pagadas)
                col_met3.metric("Adeudadas ❌", tot_adeudadas)
                col_met4.metric("💳 Tanque a Favor", f"${billetera_paciente:,.0f}".replace(",", "."))

                st.markdown("---")
                
                # --- HISTORIAL DE ATENCIONES Y PAGOS EN LA FICHA ---
                st.markdown("### 🗓️ Historial de Atenciones y Pagos")
                df_full_clinica_hist = cargar_tabla("Clinica")
                if not df_full_clinica_hist.empty and 'Paciente' in df_full_clinica_hist.columns:
                    df_filtro_pac = df_full_clinica_hist[(df_full_clinica_hist['Paciente'].astype(str).str.strip().str.upper() == paciente_seleccionado.upper()) & (~df_full_clinica_hist['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"]))]
                    if not df_filtro_pac.empty:
                        if 'Boleta' not in df_filtro_pac.columns: df_filtro_pac['Boleta'] = "-"
                        
                        deuda_count = len(df_filtro_pac[df_filtro_pac['Pago'].isin(["No pagada ❌", "Abono Parcial ⏳"])])
                        if deuda_count > 0:
                            if st.button(f"✅ Marcar las {deuda_count} atenciones adeudadas como PAGADAS (Efectivo/Cash)", type="secondary", use_container_width=True):
                                with st.spinner(f"Procesando el pago manual de los {deuda_count} servicios..."):
                                    df_update = cargar_tabla("Clinica")
                                    mask_deuda = (df_update['Paciente'].astype(str).str.strip().str.upper() == paciente_seleccionado.upper()) & (df_update['Pago'].isin(["No pagada ❌", "Abono Parcial ⏳"]))
                                    df_update.loc[mask_deuda, 'Pago'] = "Pagada ✅"
                                    guardar_tabla("Clinica", df_update)
                                    st.success(f"✅ ¡Se han marcado {deuda_count} servicios como pagados!")
                                    time.sleep(1.5)
                                    st.rerun()
                                    
                        df_mostrar = df_filtro_pac[['Fecha', 'Hora', 'Detalle / Motivo', 'Pago', 'Abono ($)', 'Boleta']].copy()
                        df_mostrar = df_mostrar.sort_values(by=['Fecha', 'Hora'], ascending=[False, False]).reset_index(drop=True)
                        
                        mapa_val_t3 = obtener_valor_por_paciente()
                        mapa_pau_t3 = obtener_valor_pauta_por_paciente()
                        
                        def calcular_costo_visual(row):
                            motivo = str(row['Detalle / Motivo']).strip()
                            pac_norm = paciente_seleccionado.upper()
                            if motivo == "Pauta Online 💻":
                                val = mapa_pau_t3.get(pac_norm, 0.0)
                            else:
                                val = mapa_val_t3.get(pac_norm, 0.0)
                            return f"${val:,.0f}".replace(",", ".")
                            
                        df_mostrar['Valor ($)'] = df_mostrar.apply(calcular_costo_visual, axis=1)
                        
                        st.markdown("💡 *Edita 'Pago', 'Abono ($)' o si emitiste 'Boleta SII' de atenciones históricas.*")
                        
                        cols_order = ['Fecha', 'Hora', 'Detalle / Motivo', 'Valor ($)', 'Pago', 'Abono ($)', 'Boleta']
                        df_mostrar = df_mostrar[cols_order]
                        
                        df_editado_pagos = st.data_editor(
                            df_mostrar,
                            use_container_width=True,
                            hide_index=True,
                            key=f"editor_pagos_{paciente_seleccionado}",
                            column_config={
                                "Fecha": st.column_config.TextColumn("Fecha", disabled=True),
                                "Hora": st.column_config.TextColumn("Hora", disabled=True),
                                "Detalle / Motivo": st.column_config.TextColumn("Servicio", disabled=True),
                                "Valor ($)": st.column_config.TextColumn("Valor ($)", disabled=True),
                                "Pago": st.column_config.SelectboxColumn("Pago", options=["No pagada ❌", "Pagada ✅", "Abono Parcial ⏳", "Descontar Billetera 💳", "Saldada con Billetera ✅", "Pagada con Billetera ✅", "Pagada (Excedente) ✅", "-"]),
                                "Abono ($)": st.column_config.TextColumn("Abono ($)", help="Escribe en miles (ej: 30)"),
                                "Boleta": st.column_config.SelectboxColumn("Boleta SII", options=["Sí 🧾", "No 🚫", "-"])
                            }
                        )
                        
                        if st.button("💾 Guardar Cambios de Pagos", type="primary", use_container_width=True):
                            with st.spinner("Actualizando historial en la base de datos..."):
                                for index, row in df_editado_pagos.iterrows():
                                    hora_limpia = str(row['Hora']).replace("🔴 ", "").replace("🔴", "").strip()
                                    mask = (df_full_clinica_hist['Fecha'] == row['Fecha']) & \
                                           (df_full_clinica_hist['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == hora_limpia) & \
                                           (df_full_clinica_hist['Paciente'].astype(str).str.strip().str.upper() == paciente_seleccionado.upper())
                                    
                                    if not df_full_clinica_hist[mask].empty:
                                        idx_to_update = df_full_clinica_hist[mask].index[0]
                                        df_full_clinica_hist.at[idx_to_update, 'Pago'] = row['Pago']
                                        df_full_clinica_hist.at[idx_to_update, 'Boleta'] = row['Boleta']
                                        
                                        val_ab_hist = parse_dinero(row['Abono ($)'])
                                        df_full_clinica_hist.at[idx_to_update, 'Abono ($)'] = str(int(val_ab_hist)) if val_ab_hist > 0 else ""
                                        
                                guardar_tabla("Clinica", df_full_clinica_hist)
                                
                                if ejecutar_barrido_billeteras():
                                    st.toast("⛽ ¡El Tanque Mágico se activó tras tus ediciones!")
                                    
                                st.success("✅ ¡Historial de pagos actualizado!")
                                time.sleep(1.5)
                                st.rerun()
                    else:
                        st.info("No hay atenciones registradas en el calendario para este paciente.")
                
                st.markdown("---")
                
                # --- FORMULARIO DE FICHA CLÍNICA CON RUT Y ASISTENTE SII ---
                with st.form(key=f"form_ficha_{paciente_seleccionado}"):
                    col_f1, col_f2 = st.columns(2)
                    with col_f1:
                        nuevo_rut = st.text_input("🪪 RUT Paciente:", value=str(df_fichas.at[idx_ficha, 'RUT'] if 'RUT' in df_fichas.columns else '').replace('nan', ''), placeholder="12.345.678-9")
                        nuevo_tel = st.text_input("📞 Teléfono:", value=str(df_fichas.at[idx_ficha, 'Teléfono']).replace('nan', ''))
                        nueva_edad = st.text_input("🎂 Edad:", value=str(df_fichas.at[idx_ficha, 'Edad']).replace('nan', ''))
                        nuevo_dir = st.text_input("📍 Dirección Base:", value=str(df_fichas.at[idx_ficha, 'Dirección']).replace('nan', ''), help="Se rellenará automáticamente en el calendario.")
                        nueva_billetera = st.text_input("💳 Tanque a Favor:", value=str(df_fichas.at[idx_ficha, 'Billetera']).replace('nan', ''), help="Si escribes 30, el robot sabrá que son $30.000 y pagará tus deudas automáticamente al guardar.")
                    with col_f2:
                        nuevo_diag = st.text_input("🩺 Diagnóstico:", value=str(df_fichas.at[idx_ficha, 'Diagnóstico']).replace('nan', ''))
                        nuevo_valor = st.text_input("💰 Valor Sesión (CLP):", value=str(df_fichas.at[idx_ficha, 'Valor Sesión']).replace('nan', ''))
                        nuevo_valor_pauta = st.text_input("💻 Valor Pauta Online (CLP):", value=str(df_fichas.at[idx_ficha, 'Valor Pauta']).replace('nan', ''))
                        st.markdown("<br>", unsafe_allow_html=True) 
                        
                    num_sesion_evo = st.text_input("🔢 N° de Sesión (ej: 1/10):", value="", placeholder="Ej: 1/10")
                    nota_hoy = st.text_area("➕ Agregar evolución de hoy:", value="", height=100)
                    nuevas_notas = st.text_area("✍️ Historial Clínico Completo:", value=str(df_fichas.at[idx_ficha, 'Notas Clínicas']).replace('nan', ''), height=200)
                    
                    if st.form_submit_button("💾 Guardar Ficha"):
                        nueva_b = parse_dinero(nueva_billetera)

                        if 'RUT' not in df_fichas.columns: df_fichas['RUT'] = ""
                        df_fichas.at[idx_ficha, 'RUT'] = nuevo_rut
                        df_fichas.at[idx_ficha, 'Teléfono'] = nuevo_tel
                        df_fichas.at[idx_ficha, 'Edad'] = nueva_edad
                        df_fichas.at[idx_ficha, 'Dirección'] = nuevo_dir
                        df_fichas.at[idx_ficha, 'Billetera'] = nueva_b 
                        df_fichas.at[idx_ficha, 'Diagnóstico'] = nuevo_diag
                        
                        texto_final = nuevas_notas
                        if nota_hoy.strip() != "":
                            fecha_actual = date.today().strftime("%d/%m/%Y")
                            etiqueta_sesion = f" | Sesión {num_sesion_evo.strip()}" if num_sesion_evo.strip() != "" else ""
                            nueva_entrada = f"📅 [{fecha_actual}]{etiqueta_sesion} - {nota_hoy.strip()}"
                            
                            if texto_final.strip() != "":
                                texto_final = f"{texto_final.strip()}\n\n{nueva_entrada}"
                            else:
                                texto_final = nueva_entrada
                                
                        df_fichas.at[idx_ficha, 'Notas Clínicas'] = texto_final
                        df_fichas.at[idx_ficha, 'Valor Sesión'] = nuevo_valor
                        df_fichas.at[idx_ficha, 'Valor Pauta'] = nuevo_valor_pauta
                        guardar_tabla("Fichas", df_fichas)
                        
                        if ejecutar_barrido_billeteras():
                            st.toast("⛽ ¡El Tanque Mágico cubrió deudas pasadas automáticamente!")
                            
                        st.success("¡Ficha actualizada!")
                        time.sleep(1)
                        st.rerun()

                # --- ASISTENTE RÁPIDO PARA EMISIÓN DE BOLETA SII ---
                rut_actual = str(df_fichas.at[idx_ficha, 'RUT'] if 'RUT' in df_fichas.columns else '').strip()
                dir_actual = str(df_fichas.at[idx_ficha, 'Dirección'] if 'Dirección' in df_fichas.columns else '').strip()
                val_sesion_num = parse_dinero(df_fichas.at[idx_ficha, 'Valor Sesión'])

                # Contar sesiones pagadas sin boleta emitida aún
                cant_sin_boleta = 1
                if not df_full_clinica_hist.empty and 'Paciente' in df_full_clinica_hist.columns:
                    if 'Boleta' not in df_full_clinica_hist.columns:
                        df_full_clinica_hist['Boleta'] = "-"
                    mask_pend_bhe = (
                        (df_full_clinica_hist['Paciente'].astype(str).str.strip().str.upper() == paciente_seleccionado.upper()) &
                        (df_full_clinica_hist['Pago'].isin(["Pagada ✅", "Saldada con Billetera ✅", "Pagada con Billetera ✅", "Pagada (Excedente) ✅"])) &
                        (df_full_clinica_hist['Boleta'].astype(str).str.strip() != "Sí 🧾")
                    )
                    if mask_pend_bhe.sum() > 0:
                        cant_sin_boleta = int(mask_pend_bhe.sum())

                with st.expander("🧾 Emitir Boleta de Honorarios SII (Copiar en 1 Clic)"):
                    tasa_2026 = obtener_tasa_sii(date.today().year)
                    
                    col_cfg1, col_cfg2 = st.columns(2)
                    with col_cfg1:
                        cant_sesiones_bhe = st.number_input("N° de sesiones a boletear:", min_value=1, value=cant_sin_boleta, step=1, key=f"cant_bhe_{paciente_seleccionado}")
                    with col_cfg2:
                        tipo_calculo = st.radio("El valor ingresado es:", ["Líquido (lo que recibo)", "Bruto (antes de impuesto)"], index=0, key=f"tipo_bhe_{paciente_seleccionado}")

                    monto_base_total = val_sesion_num * cant_sesiones_bhe

                    if tipo_calculo == "Líquido (lo que recibo)":
                        m_liquido = monto_base_total
                        m_bruto = m_liquido / (1 - tasa_2026) if m_liquido > 0 else 0.0
                        m_retencion = m_bruto - m_liquido
                    else:
                        m_bruto = monto_base_total
                        m_retencion = m_bruto * tasa_2026
                        m_liquido = m_bruto - m_retencion

                    st.caption(f"Total por {cant_sesiones_bhe} sesión(es) — Retención 2026 ({tasa_2026*100:.2f}%): ${m_retencion:,.0f} | Líquido: ${m_liquido:,.0f}".replace(",", "."))

                    col_bhe1, col_bhe2 = st.columns(2)
                    with col_bhe1:
                        st.markdown("**1. RUT Receptor (toca para copiar):**")
                        st.code(rut_actual if rut_actual else "Sin RUT", language=None)
                        st.markdown("**2. Dirección Receptor (toca para copiar):**")
                        st.code(dir_actual if dir_actual else "Sin Dirección", language=None)
                    with col_bhe2:
                        st.markdown("**3. Monto Bruto Total a ingresar en SII:**")
                        st.code(f"{int(round(m_bruto))}", language=None)
                        st.markdown("**4. Glosa del servicio:**")
                        txt_ses = "1 sesión kinésica" if cant_sesiones_bhe == 1 else f"{cant_sesiones_bhe} sesiones kinésicas"
                        st.code(f"Atención kinésica integral ({txt_ses}) - {paciente_seleccionado}", language=None)

                    st.link_button("🚀 Abrir Portal BHE SII.cl", "https://www.sii.cl/servicios_online/1040-1287.html", type="primary", use_container_width=True)

                st.markdown("---")

                # --- VENDER NUEVA PAUTA ONLINE ---
                with st.expander("💻 Vender Nueva Pauta Online"):
                    val_pauta_def = parse_dinero(df_fichas.at[idx_ficha, 'Valor Pauta'])
                    with st.form(key=f"form_pauta_{paciente_seleccionado}"):
                        col_p1, col_p2 = st.columns(2)
                        with col_p1:
                            fecha_pauta = st.date_input("📅 Fecha de entrega / venta:", value=date.today())
                            hora_pauta = st.selectbox("🕒 Hora de registro:", horas_30_min, index=len(horas_30_min)-1)
                        with col_p2:
                            monto_pauta = st.number_input("💰 Valor Pauta (CLP):", min_value=0, value=int(val_pauta_def), step=1000)
                            estado_pago_pauta = st.selectbox("💳 Estado de Pago:", ["No pagada ❌", "Pagada ✅"])
                        
                        if st.form_submit_button("💾 Registrar Pauta Online"):
                            with st.spinner("Registrando Pauta Online..."):
                                df_full_c = cargar_tabla("Clinica")
                                if 'Abono ($)' not in df_full_c.columns: df_full_c['Abono ($)'] = ""
                                if 'Boleta' not in df_full_c.columns: df_full_c['Boleta'] = "-"
                                
                                nueva_fila_pauta = pd.DataFrame([{
                                    "Fecha": fecha_pauta.strftime("%Y-%m-%d"),
                                    "Hora": hora_pauta,
                                    "Paciente": paciente_seleccionado,
                                    "Detalle / Motivo": "Pauta Online 💻",
                                    "Dirección": "Online",
                                    "Minutos de Viaje": 0,
                                    "Hora de Salida": "",
                                    "Ruta Maps": "",
                                    "Alarma": "",
                                    "Estado": "Entregada 📩",
                                    "N° Sesión": "Pauta",
                                    "Pago": estado_pago_pauta,
                                    "Abono ($)": str(int(monto_pauta)) if (estado_pago_pauta == "Pagada ✅" and monto_pauta > 0) else "",
                                    "Boleta": "-",
                                    "Recordatorio": ""
                                }])
                                df_full_c = pd.concat([df_full_c, nueva_fila_pauta], ignore_index=True)
                                guardar_tabla("Clinica", df_full_c)
                                
                                if estado_pago_pauta == "No pagada ❌" and ejecutar_barrido_billeteras():
                                    st.toast("⛽ ¡El Tanque Mágico pagó esta pauta automáticamente!")
                                    
                                st.success("✅ ¡Pauta Online registrada en tu agenda y finanzas!")
                                time.sleep(1)
                                st.rerun()

                # --- ZONA DE PELIGRO: ELIMINAR PACIENTE ---
                st.markdown("---")
                with st.expander("⚠️ Zona de Peligro: Eliminar Paciente"):
                    st.warning(f"¿Estás seguro de que deseas eliminar completamente a **{paciente_seleccionado}**? Esto borrará su ficha y eliminará su nombre de todas las atenciones agendadas e históricas en tu calendario.")
                    if st.button("🚨 Eliminar Paciente Definitivamente", type="primary", use_container_width=True):
                        with st.spinner("Borrando registros..."):
                            df_f_del = cargar_tabla("Fichas")
                            df_f_del = df_f_del[df_f_del['Paciente'].astype(str).str.strip().str.upper() != paciente_seleccionado.upper()]
                            guardar_tabla("Fichas", df_f_del)
                            
                            df_c_del = cargar_tabla("Clinica")
                            mask_del = df_c_del['Paciente'].astype(str).str.strip().str.upper() == paciente_seleccionado.upper()
                            df_c_del.loc[mask_del, 'Paciente'] = ""
                            df_c_del.loc[mask_del, 'Detalle / Motivo'] = "-"
                            df_c_del.loc[mask_del, 'Dirección'] = ""
                            df_c_del.loc[mask_del, 'Pago'] = "-"
                            df_c_del.loc[mask_del, 'Abono ($)'] = ""
                            df_c_del.loc[mask_del, 'Boleta'] = "-"
                            df_c_del.loc[mask_del, 'N° Sesión'] = ""
                            guardar_tabla("Clinica", df_c_del)
                            
                            st.success(f"✅ ¡{paciente_seleccionado} fue eliminado del sistema!")
                            time.sleep(1.5)
                            st.rerun()

    with tab4:
        st.header("📊 Dashboard Financiero")
        
        meses_nombres = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
        año_actual = date.today().year
        
        st.markdown("### 📅 Seleccionar Periodo")
        col_m, col_a = st.columns(2)
        with col_m:
            mes_seleccionado = st.selectbox("Mes:", meses_nombres, index=st.session_state.app_fecha_sel.month - 1)
        with col_a:
            año_seleccionado = st.selectbox("Año:", [año_actual - 1, año_actual, año_actual + 1, año_actual + 2], index=1)
            
        mes_num = meses_nombres.index(mes_seleccionado) + 1
        mes_dashboard = date(año_seleccionado, mes_num, 1)
        
        stats = calcular_dashboard_mensual(mes_dashboard)
        
        df_fichas_billetera = cargar_tabla("Fichas")
        if not df_fichas_billetera.empty and 'Billetera' in df_fichas_billetera.columns:
            total_billetera_global = pd.to_numeric(df_fichas_billetera['Billetera'], errors='coerce').fillna(0).sum()
        else:
            total_billetera_global = 0.0
            
        tasa_sii_actual = obtener_tasa_sii(año_seleccionado)
        impuesto_estimado = stats['ingresos_boleta'] * tasa_sii_actual
        liquido_estimado = stats['ingresos'] - impuesto_estimado
        
        st.markdown(f"### 📊 Resultados de {mes_seleccionado} {año_seleccionado}")
        col_d1, col_d2, col_d3, col_d4 = st.columns(4)
        col_d1.metric("Atenciones totales", stats["total_sesiones"])
        col_d2.metric("💰 Ingresos Totales Mes", f"${stats['ingresos']:,.0f}".replace(",", "."))
        col_d3.metric("⏳ Deuda Pendiente", f"${stats['por_cobrar']:,.0f}".replace(",", "."))
        col_d4.metric("💳 Tanques a Favor", f"${total_billetera_global:,.0f}".replace(",", "."), help="Dinero adelantado por pacientes aún no consumido")
        
        st.markdown("---")
                st.markdown("---")

        # --- DEUDA TOTAL HISTÓRICA (TODOS LOS MESES) ---
        df_todo_hist = cargar_tabla("Clinica")
        deuda_total_historica = 0.0
        sesiones_impagas_hist = 0
        if not df_todo_hist.empty and 'Fecha' in df_todo_hist.columns:
            mapa_val_h = obtener_valor_por_paciente()
            mapa_pau_h = obtener_valor_pauta_por_paciente()
            df_valid_h = df_todo_hist[
                (~df_todo_hist['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"])) &
                (df_todo_hist['Paciente'].astype(str).str.strip() != "") &
                (df_todo_hist['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO")
            ].copy()
            if 'Abono ($)' not in df_valid_h.columns: df_valid_h['Abono ($)'] = ""
            for _, rh in df_valid_h.iterrows():
                p_norm = str(rh['Paciente']).strip().upper()
                es_pau = (str(rh['Detalle / Motivo']).strip() == "Pauta Online 💻")
                v_base = mapa_pau_h.get(p_norm, 0.0) if es_pau else mapa_val_h.get(p_norm, 0.0)
                est_p = str(rh['Pago']).strip()
                ab_v = parse_dinero(rh['Abono ($)'])
                if est_p == "No pagada ❌":
                    deuda_total_historica += v_base
                    sesiones_impagas_hist += 1
                elif est_p == "Abono Parcial ⏳":
                    deuda_total_historica += max(0.0, v_base - ab_v)
                    sesiones_impagas_hist += 1

        st.error(f"📌 **Deuda Total Acumulada (Todos los meses):** ${deuda_total_historica:,.0f} ({sesiones_impagas_hist} atención(es) pendiente(s))".replace(",", "."))

        # --- RESUMEN SEMANAL (LUNES A DOMINGO) ---
        st.markdown(f"#### 🗓️ Resumen Semanal — {mes_seleccionado} {año_seleccionado}")
        if not df_todo_hist.empty and 'Fecha' in df_todo_hist.columns:
            prefijo_sem = mes_dashboard.strftime("%Y-%m")
            df_sem_fin = df_todo_hist[
                (df_todo_hist['Fecha'].astype(str).str.startswith(prefijo_sem)) &
                (~df_todo_hist['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"])) &
                (df_todo_hist['Paciente'].astype(str).str.strip() != "") &
                (df_todo_hist['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO")
            ].copy()

            if not df_sem_fin.empty:
                if 'Abono ($)' not in df_sem_fin.columns: df_sem_fin['Abono ($)'] = ""
                df_sem_fin['Fecha_dt'] = pd.to_datetime(df_sem_fin['Fecha'], errors='coerce')
                df_sem_fin = df_sem_fin.dropna(subset=['Fecha_dt'])
                df_sem_fin['Lunes'] = df_sem_fin['Fecha_dt'].apply(lambda d: (d - timedelta(days=d.weekday())).date())

                mapa_val_s = obtener_valor_por_paciente()
                mapa_pau_s = obtener_valor_pauta_por_paciente()
                resumen_semanas = {}

                for _, rs in df_sem_fin.iterrows():
                    lun = rs['Lunes']
                    if lun not in resumen_semanas:
                        resumen_semanas[lun] = {"Atenciones": 0, "Plata": 0.0, "Deuda": 0.0}
                    p_norm = str(rs['Paciente']).strip().upper()
                    es_pau = (str(rs['Detalle / Motivo']).strip() == "Pauta Online 💻")
                    v_base = mapa_pau_s.get(p_norm, 0.0) if es_pau else mapa_val_s.get(p_norm, 0.0)
                    est_p = str(rs['Pago']).strip()
                    ab_v = parse_dinero(rs['Abono ($)'])

                    resumen_semanas[lun]["Atenciones"] += 1
                    if est_p == "Pagada ✅":
                        resumen_semanas[lun]["Plata"] += ab_v if ab_v > 0 else v_base
                    elif est_p in ["Pagada (Excedente) ✅", "Saldada con Billetera ✅", "Pagada con Billetera ✅"]:
                        resumen_semanas[lun]["Plata"] += ab_v
                    elif est_p == "Abono Parcial ⏳":
                        resumen_semanas[lun]["Plata"] += ab_v
                        resumen_semanas[lun]["Deuda"] += max(0.0, v_base - ab_v)
                    elif est_p == "No pagada ❌":
                        resumen_semanas[lun]["Deuda"] += v_base

                filas_sem = []
                for lun in sorted(resumen_semanas.keys()):
                    dom = lun + timedelta(days=6)
                    data_s = resumen_semanas[lun]
                    filas_sem.append({
                        "Semana": f"{lun.strftime('%d/%m')} - {dom.strftime('%d/%m')}",
                        "Atenciones": data_s["Atenciones"],
                        "Plata ($)": f"${data_s['Plata']:,.0f}".replace(",", "."),
                        "Deuda ($)": f"${data_s['Deuda']:,.0f}".replace(",", ".")
                    })
                st.dataframe(pd.DataFrame(filas_sem), use_container_width=True, hide_index=True)
            else:
                st.info(f"No hay atenciones registradas en {mes_seleccionado} {año_seleccionado}.")

        st.markdown("### 🏛️ Proyección de Impuestos SII (Boletas de Honorarios)")
        st.info(f"💡 Para el año {año_seleccionado}, la retención legal del SII es de **{tasa_sii_actual*100:.2f}%**. Esto solo se calcula sobre las sesiones que marcaste con `Sí 🧾` en la columna 'Boleta SII'.")
        
        col_sii1, col_sii2, col_sii3 = st.columns(3)
        col_sii1.metric("Monto Declarado (Con Boleta)", f"${stats['ingresos_boleta']:,.0f}".replace(",", "."))
        col_sii2.metric("🔴 Retención SII a Pagar", f"${impuesto_estimado:,.0f}".replace(",", "."))
        col_sii3.metric("🟢 Tu Bolsillo Real (Líquido Total)", f"${liquido_estimado:,.0f}".replace(",", "."), help="Suma de tus ingresos sin boleta + ingresos con boleta descontando el impuesto.")

        st.markdown("---")
        
                # --- DEUDA TOTAL HISTÓRICA (TODOS LOS MESES) ---
        df_todo_hist = cargar_tabla("Clinica")
        deuda_total_historica = 0.0
        sesiones_impagas_hist = 0
        if not df_todo_hist.empty and 'Fecha' in df_todo_hist.columns:
            mapa_val_h = obtener_valor_por_paciente()
            mapa_pau_h = obtener_valor_pauta_por_paciente()
            df_valid_h = df_todo_hist[
                (~df_todo_hist['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"])) &
                (df_todo_hist['Paciente'].astype(str).str.strip() != "") &
                (df_todo_hist['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO")
            ].copy()
            if 'Abono ($)' not in df_valid_h.columns: df_valid_h['Abono ($)'] = ""
            for _, rh in df_valid_h.iterrows():
                p_norm = str(rh['Paciente']).strip().upper()
                es_pau = (str(rh['Detalle / Motivo']).strip() == "Pauta Online 💻")
                v_base = mapa_pau_h.get(p_norm, 0.0) if es_pau else mapa_val_h.get(p_norm, 0.0)
                est_p = str(rh['Pago']).strip()
                ab_v = parse_dinero(rh['Abono ($)'])
                if est_p == "No pagada ❌":
                    deuda_total_historica += v_base
                    sesiones_impagas_hist += 1
                elif est_p == "Abono Parcial ⏳":
                    deuda_total_historica += max(0.0, v_base - ab_v)
                    sesiones_impagas_hist += 1

        st.error(f"📌 **Deuda Total Acumulada (Todos los meses):** ${deuda_total_historica:,.0f} ({sesiones_impagas_hist} atención(es) pendiente(s))".replace(",", "."))

        st.markdown("---")

        # --- RESUMEN SEMANAL (LUNES A DOMINGO) ---
        st.markdown(f"#### 🗓️ Resumen Semanal — {mes_seleccionado} {año_seleccionado}")
        if not df_todo_hist.empty and 'Fecha' in df_todo_hist.columns:
            prefijo_sem = mes_dashboard.strftime("%Y-%m")
            df_sem_fin = df_todo_hist[
                (df_todo_hist['Fecha'].astype(str).str.startswith(prefijo_sem)) &
                (~df_todo_hist['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"])) &
                (df_todo_hist['Paciente'].astype(str).str.strip() != "") &
                (df_todo_hist['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO")
            ].copy()

            if not df_sem_fin.empty:
                if 'Abono ($)' not in df_sem_fin.columns: df_sem_fin['Abono ($)'] = ""
                df_sem_fin['Fecha_dt'] = pd.to_datetime(df_sem_fin['Fecha'], errors='coerce')
                df_sem_fin = df_sem_fin.dropna(subset=['Fecha_dt'])
                df_sem_fin['Lunes'] = df_sem_fin['Fecha_dt'].apply(lambda d: (d - timedelta(days=d.weekday())).date())

                mapa_val_s = obtener_valor_por_paciente()
                mapa_pau_s = obtener_valor_pauta_por_paciente()
                resumen_semanas = {}

                for _, rs in df_sem_fin.iterrows():
                    lun = rs['Lunes']
                    if lun not in resumen_semanas:
                        resumen_semanas[lun] = {"Atenciones": 0, "Plata": 0.0, "Deuda": 0.0}
                    p_norm = str(rs['Paciente']).strip().upper()
                    es_pau = (str(rs['Detalle / Motivo']).strip() == "Pauta Online 💻")
                    v_base = mapa_pau_s.get(p_norm, 0.0) if es_pau else mapa_val_s.get(p_norm, 0.0)
                    est_p = str(rs['Pago']).strip()
                    ab_v = parse_dinero(rs['Abono ($)'])

                    resumen_semanas[lun]["Atenciones"] += 1
                    if est_p == "Pagada ✅":
                        resumen_semanas[lun]["Plata"] += ab_v if ab_v > 0 else v_base
                    elif est_p in ["Pagada (Excedente) ✅", "Saldada con Billetera ✅", "Pagada con Billetera ✅"]:
                        resumen_semanas[lun]["Plata"] += ab_v
                    elif est_p == "Abono Parcial ⏳":
                        resumen_semanas[lun]["Plata"] += ab_v
                        resumen_semanas[lun]["Deuda"] += max(0.0, v_base - ab_v)
                    elif est_p == "No pagada ❌":
                        resumen_semanas[lun]["Deuda"] += v_base

                filas_sem = []
                for lun in sorted(resumen_semanas.keys()):
                    dom = lun + timedelta(days=6)
                    data_s = resumen_semanas[lun]
                    filas_sem.append({
                        "Semana": f"{lun.strftime('%d/%m')} - {dom.strftime('%d/%m')}",
                        "Atenciones": data_s["Atenciones"],
                        "Plata ($)": f"${data_s['Plata']:,.0f}".replace(",", "."),
                        "Deuda ($)": f"${data_s['Deuda']:,.0f}".replace(",", ".")
                    })
                st.dataframe(pd.DataFrame(filas_sem), use_container_width=True, hide_index=True)
            else:
                st.info(f"No hay atenciones registradas en {mes_seleccionado} {año_seleccionado}.")

        st.markdown("---")

        st.markdown("#### 🔍 Desglose de Contabilidad")
        col_des1, col_des2 = st.columns(2)
        with col_des1:
            st.success(f"**Ingresos por Sesiones Clínicas:** ${stats['ingresos_sesiones']:,.0f}".replace(",", "."))
            st.success(f"**Ingresos por Pautas Online:** ${stats['ingresos_pautas']:,.0f}".replace(",", "."))
        with col_des2:
            st.warning(f"**Deuda por Sesiones Clínicas:** ${stats['deuda_sesiones']:,.0f}".replace(",", "."))
            st.warning(f"**Deuda por Pautas Online:** ${stats['deuda_pautas']:,.0f}".replace(",", "."))

        st.markdown("---")
        
        st.markdown(f"### 📋 Detalle de Atenciones - {mes_seleccionado} {año_seleccionado}")
        df_completo_dash = cargar_tabla("Clinica")
        if not df_completo_dash.empty and 'Fecha' in df_completo_dash.columns:
            prefijo_mes_sel = mes_dashboard.strftime("%Y-%m")
            df_mes_det = df_completo_dash[df_completo_dash['Fecha'].astype(str).str.startswith(prefijo_mes_sel)].copy()
            df_mes_det = df_mes_det[~df_mes_det['Detalle / Motivo'].isin(["Personal / Trámite 🛑", "Gimnasio 🏋️"])]
            df_mes_det = df_mes_det[(df_mes_det['Paciente'].astype(str).str.strip() != "") & (df_mes_det['Paciente'].astype(str).str.strip().str.upper() != "ALMUERZO")]
            
            if not df_mes_det.empty:
                mapa_val_dash = obtener_valor_por_paciente()
                mapa_pau_dash = obtener_valor_pauta_por_paciente()
                df_mes_det['Paciente_norm'] = df_mes_det['Paciente'].astype(str).str.strip().str.upper()
                
                df_mes_det['Hora'] = df_mes_det['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip()
                if 'Abono ($)' not in df_mes_det.columns: df_mes_det['Abono ($)'] = ""
                if 'Boleta' not in df_mes_det.columns: df_mes_det['Boleta'] = "-"
                
                def asignar_valor_str(row):
                    if str(row['Detalle / Motivo']).strip() == "Pauta Online 💻":
                        val = mapa_pau_dash.get(row['Paciente_norm'], 0.0)
                    else:
                        val = mapa_val_dash.get(row['Paciente_norm'], 0.0)
                    return f"${val:,.0f}".replace(",", ".")
                
                df_mes_det['Costo Sesión'] = df_mes_det.apply(asignar_valor_str, axis=1)
                
                df_mostrar_dash = df_mes_det[['Fecha', 'Hora', 'Paciente', 'Detalle / Motivo', 'Costo Sesión', 'Pago', 'Abono ($)', 'Boleta']].sort_values(by=['Fecha', 'Hora'])
                
                st.markdown("💡 *Si editas el Pago, Abono o la emisión de Boleta aquí, se recalculará automáticamente tu contabilidad al guardar.*")
                
                df_editado_dash = st.data_editor(
                    df_mostrar_dash,
                    use_container_width=True,
                    hide_index=True,
                    key=f"editor_dash_{mes_seleccionado}_{año_seleccionado}",
                    column_config={
                        "Fecha": st.column_config.TextColumn("Fecha", disabled=True),
                        "Hora": st.column_config.TextColumn("Hora", disabled=True),
                        "Paciente": st.column_config.TextColumn("Paciente", disabled=True),
                        "Detalle / Motivo": st.column_config.TextColumn("Motivo", disabled=True),
                        "Costo Sesión": st.column_config.TextColumn("Valor Base ($)", disabled=True), 
                        "Pago": st.column_config.SelectboxColumn("Pago", options=["No pagada ❌", "Pagada ✅", "Abono Parcial ⏳", "Descontar Billetera 💳", "Saldada con Billetera ✅", "Pagada con Billetera ✅", "Pagada (Excedente) ✅", "-"]),
                        "Abono ($)": st.column_config.TextColumn("Abono Efectivo ($)", help="Escribe en miles (ej: 30)"),
                        "Boleta": st.column_config.SelectboxColumn("Boleta SII", options=["Sí 🧾", "No 🚫", "-"])
                    }
                )
                
                if st.button("💾 Guardar Cambios del Mes", type="primary", use_container_width=True):
                    with st.spinner("Guardando pagos..."):
                        df_full_clinica_dash = cargar_tabla("Clinica")
                        if 'Abono ($)' not in df_full_clinica_dash.columns: df_full_clinica_dash['Abono ($)'] = ""
                        if 'Boleta' not in df_full_clinica_dash.columns: df_full_clinica_dash['Boleta'] = "-"
                        
                        for index, row in df_editado_dash.iterrows():
                            hora_limpia = str(row['Hora']).replace("🔴 ", "").replace("🔴", "").strip()
                            mask_clinica = (df_full_clinica_dash['Fecha'] == row['Fecha']) & \
                                           (df_full_clinica_dash['Hora'].astype(str).str.replace("🔴 ", "").str.replace("🔴", "").str.strip() == hora_limpia) & \
                                           (df_full_clinica_dash['Paciente'].astype(str).str.strip().str.upper() == str(row['Paciente']).strip().upper())
                                           
                            if not df_full_clinica_dash[mask_clinica].empty:
                                idx_clin = df_full_clinica_dash[mask_clinica].index[0]
                                df_full_clinica_dash.at[idx_clin, 'Pago'] = row['Pago']
                                df_full_clinica_dash.at[idx_clin, 'Boleta'] = row['Boleta']
                                
                                val_abono_parsed = parse_dinero(row['Abono ($)'])
                                df_full_clinica_dash.at[idx_clin, 'Abono ($)'] = str(int(val_abono_parsed)) if val_abono_parsed > 0 else ""

                        guardar_tabla("Clinica", df_full_clinica_dash)
                        if ejecutar_barrido_billeteras():
                            st.toast("⛽ 👋 El Tanque Mágico descontó sesiones impagas automáticamente!")
                        st.success("✅ ¡Cambios guardados con éxito! Los números de arriba ya están actualizados.")
                        time.sleep(1.5)
                        st.rerun()
            else:
                st.info(f"No hay atenciones registradas para {mes_seleccionado} {año_seleccionado}.")
        else:
            st.info("No hay datos en la clínica aún.")

        st.markdown("---")
        
        st.markdown(f"### 📈 Resumen Anual {año_seleccionado}")
        
        datos_anuales = []
        for m in range(1, 13):
            stats_m = calcular_dashboard_mensual(date(año_seleccionado, m, 1))
            if stats_m["total_sesiones"] > 0 or stats_m["ingresos"] > 0 or stats_m["por_cobrar"] > 0:
                datos_anuales.append({
                    "Mes": meses_nombres[m-1],
                    "Atenciones": stats_m["total_sesiones"],
                    "Ingresos Totales": stats_m['ingresos'],
                    "Deuda Pendiente": stats_m['por_cobrar'],
                    "Retención SII Proyectada": stats_m['ingresos_boleta'] * tasa_sii_actual
                })
        
        if datos_anuales:
            df_anual = pd.DataFrame(datos_anuales)
            df_anual_visual = df_anual.copy()
            for col in ["Ingresos Totales", "Deuda Pendiente", "Retención SII Proyectada"]:
                df_anual_visual[col] = df_anual_visual[col].apply(lambda x: f"${x:,.0f}".replace(",", "."))
            st.dataframe(df_anual_visual, use_container_width=True, hide_index=True)
        else:
            st.info(f"No hay movimientos financieros registrados en el sistema durante {año_seleccionado}.")

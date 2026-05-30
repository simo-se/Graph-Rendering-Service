from fastapi import FastAPI, Response, HTTPException, Security, Depends
from fastapi.security.api_key import APIKeyHeader
from starlette.status import HTTP_403_FORBIDDEN
import oracledb
import os
import matplotlib
matplotlib.use('Agg') 
import matplotlib.pyplot as plt
from io import BytesIO
import logging
import numpy as np
from scipy.interpolate import make_interp_spline
from scipy.interpolate import PchipInterpolator
from datetime import datetime


# Configurazione logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("saas-backend")

app = FastAPI()

# Debug flag
debug_flag = os.getenv("DEBUG")

# Chiave API per integrazioni esterne
#API_KEY_NAME = "X-Price-SaaS-Key"
#api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=True)
#
#VALID_API_KEY = os.getenv("SAAS_SECRET_KEY")
#
#async def verify_api_key(api_key: str = Security(api_key_header)):
#    if api_key == VALID_API_KEY:
#        return api_key
#    raise HTTPException(
#        status_code=HTTP_403_FORBIDDEN, detail="Accesso Negato: API Key non valida"
#    )

# Bypass controllo API key per test/sviluppo
async def verify_api_key():
    return 0

# Utility e calcoli

def get_db_connection():
    return oracledb.connect(
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        dsn=os.getenv("DB_DSN"),
        config_dir="/app/oracle_wallet",
        wallet_location="/app/oracle_wallet",
        wallet_password=os.getenv("WALLET_PASSWORD")
    )

def smooth_curve(x_dates, y_values):
    """Smussa la curva dei prezzi (pchip evita oscillazioni strane)"""
    if len(x_dates) < 3:
        return x_dates, y_values
    
    # Conversione date in timestamp per il fit
    x_numeric = np.array([d.timestamp() for d in x_dates])
    
    # Risoluzione a 300 punti
    x_smooth = np.linspace(x_numeric.min(), x_numeric.max(), 300)
    
    # Pchip conserva la forma senza overshoot artificiali
    interp_func = PchipInterpolator(x_numeric, y_values)
    y_smooth = interp_func(x_smooth)
    
    # Riconverte timestamp in date
    x_smooth_dates = [datetime.fromtimestamp(ts) for ts in x_smooth]
    return x_smooth_dates, y_smooth

def smooth_curve_OLD(x_dates, y_values):
    """Interpolazione spline classica (legacy)"""
    if len(x_dates) < 3:
        return x_dates, y_values
    
    x_numeric = np.array([d.timestamp() for d in x_dates])
    x_smooth = np.linspace(x_numeric.min(), x_numeric.max(), 300) 
    
    spline = make_interp_spline(x_numeric, y_values, k=3)
    y_smooth = spline(x_smooth)
    
    x_smooth_dates = [datetime.fromtimestamp(ts) for ts in x_smooth]
    return x_smooth_dates, y_smooth

def generate_pricing_chart(brand, model, dates, p_max, p_avg, p_min, debug=False):
    plt.figure(figsize=(12, 6))
    ax = plt.gca()

    # Disegna le curve per Max, Med, Min
    for label, data, color in [
        ("Max", p_max, "#e74c3c"), 
        ("Med", p_avg, "#f1c40f"), 
        ("Min", p_min, "#2ecc71")
    ]:
        x_smooth, y_smooth = smooth_curve(dates, data)
        plt.plot(x_smooth, y_smooth, color=color, linewidth=2, antialiased=True)

        # Evidenzia i punti reali se siamo in debug
        if debug:
            plt.scatter(dates, data, color=color, s=40, zorder=5, edgecolors='black', alpha=0.8)

    # Riempie l'area tra min e max
    # Nota: ricalcoliamo x_smooth coerente per fill_between
    x_s, y_max_s = smooth_curve(dates, p_max)
    _, y_min_s = smooth_curve(dates, p_min)
    plt.fill_between(x_s, y_min_s, y_max_s, color='gray', alpha=0.1)

    # Watermark di sicurezza
    plt.text(0.5, 0.5, 'PROPRIETÀ RISERVATA - NON SI TOCCA!', 
             transform=ax.transAxes, fontsize=20, color='gray', 
             alpha=0.15, ha='center', va='center', rotation=30)
    
    # Stile grafico
    plt.title(f"Price History: {brand} {model}", fontsize=14, color='#333', pad=20)
    plt.grid(True, linestyle=':', alpha=0.6)
    
    # Legenda disattivata su richiesta
    # plt.legend() 

    # Buffer di memoria
    buf = BytesIO()
    plt.savefig(buf, format='png', dpi=110, bbox_inches='tight')
    plt.close()
    buf.seek(0)
    return buf

# --- ENDPOINT API ---

@app.get("/v1/chart/")
async def get_vehicle_chart(
    brand: str, 
    model: str, 
    year: int, 
    api_key: str = Depends(verify_api_key)
):
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Aggiunge v.production_year (indice 2)
        query = """
            SELECT v.brand, v.model, v.production_year, ph.reference_date, 
                   ph.price_a_plus, ph.price_ab, ph.price_b_plus, v.vehicle_id
            FROM RC.vehicles v
            JOIN RC.price_history ph ON v.vehicle_id = ph.vehicle_id
            WHERE UPPER(v.brand) = UPPER(:brand)
              AND UPPER(v.model) = UPPER(:model)
              AND :chosen_year BETWEEN 
                  TO_NUMBER(SUBSTR(v.production_year, 1, 4))
                  AND 
                  (CASE 
                      WHEN LENGTH(SUBSTR(v.production_year, INSTR(v.production_year, '-') + 1)) = 4 
                      THEN TO_NUMBER(SUBSTR(v.production_year, INSTR(v.production_year, '-') + 1))
                      ELSE (
                          CASE 
                            WHEN TO_NUMBER(SUBSTR(v.production_year, INSTR(v.production_year, '-') + 1)) < TO_NUMBER(SUBSTR(v.production_year, 3, 2))
                            THEN (TO_NUMBER(SUBSTR(v.production_year, 1, 2)) + 1) * 100 + TO_NUMBER(SUBSTR(v.production_year, INSTR(v.production_year, '-') + 1))
                            ELSE TO_NUMBER(SUBSTR(v.production_year, 1, 2)) * 100 + TO_NUMBER(SUBSTR(v.production_year, INSTR(v.production_year, '-') + 1))
                          END
                      )
                  END)
            ORDER BY ph.reference_date ASC
        """
        
        cursor.execute(query, brand=brand, model=model, chosen_year=year)
        logger.info("=== chart debug ===")
        logger.info(cursor.statement)
        rows = cursor.fetchall()

        logger.info(f"--- DEBUG DATA DUMP (Anno scelto: {year}) ---")
        if not rows:
            logger.info("Nessun record ha fatto match con la query SQL.")
            raise HTTPException(status_code=404, detail="Nessun dato storico per l'anno selezionato")
        else:
            # Mapping colonne: 0=brand, 1=model, 2=year, 3=date, 4=max, 5=avg, 6=min, 7=id
            logger.info(f"{'ID':<8} | {'Range':<10} | {'Brand':<12} | {'Model':<20} | {'Date':<12} | {'Price':<8}")
            logger.info("-" * 85)
            
            for r in rows:
                logger.info(f"{str(r[7]):<8} | {str(r[2]):<10} | {str(r[0]):<12} | {str(r[1]):<20} | {str(r[3]):<12} | {str(r[4]):<8}")
        
        matched_ids = list(set([r[7] for r in rows]))
        logger.info(f"FINE DUMP - Match totali: {len(rows)} (IDs unici: {matched_ids})")
        logger.info(f"--------------------------------------------")

        # Estrae i dati per il grafico
        brand_label = rows[0][0]
        model_label = f"{rows[0][1]} ({year})"
        
        # Gli indici slittano di 1 per via di production_year
        dates = [r[3] for r in rows]
        p_max = [r[4] for r in rows]
        p_avg = [r[5] for r in rows]
        p_min = [r[6] for r in rows]

        image_buf = generate_pricing_chart(brand_label, model_label, dates, p_max, p_avg, p_min, debug=debug_flag)
        
        return Response(content=image_buf.getvalue(), media_type="image/png")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Errore generazione chart: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Errore interno al server")
    finally:
        if conn: conn.close()



@app.get("/v1/searchBrand")
async def search_brand(q: str, api_key: str = Depends(verify_api_key)):
    """Ritorna brand univoci filtrati (es: 'Fia' -> 'FIAT')"""
    if len(q) < 2: return []
    
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Estrae i brand puliti eliminando duplicati
        query = """
            SELECT brand FROM (
                SELECT DISTINCT TRIM(brand) as brand
                FROM RC.vehicles
                WHERE UPPER(brand) LIKE UPPER(:q)
                ORDER BY 1
            )
            WHERE ROWNUM <= 10
        """

        cursor.execute(query, q=f"%{q}%")
        rows = cursor.fetchall()
        return [{"text": r[0]} for r in rows]
    finally:
        if conn: conn.close()

@app.get("/v1/searchModel")
async def search_model(q: str, brand: str = None, api_key: str = Depends(verify_api_key)):
    """Cerca modelli (opzionalmente filtrati per brand)"""
    if len(q) < 1 and not brand: return []
    
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Filtro dinamico su brand
        sql = "SELECT vehicle_id, brand, model, production_year FROM RC.vehicles WHERE UPPER(model) LIKE UPPER(:q)"
        params = {"q": f"%{q}%"}
        
        if brand:
            sql += " AND UPPER(brand) = UPPER(:brand)"
            params["brand"] = brand
            
        sql += " AND ROWNUM <= 10 ORDER BY model"
        
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        return [{"id": r[0], "brand": r[1], "model": r[2], "production_year": r[3]} for r in rows]
    finally:
        if conn: conn.close()

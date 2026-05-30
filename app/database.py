import oracledb
import os
from dotenv import load_dotenv

load_dotenv()

# Carica variabili d'ambiente (.env)
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_DSN = os.getenv("DB_DSN")
WALLET_PATH = "/app/oracle_wallet" # Path montato nel container Docker
WALLET_PWD = os.getenv("WALLET_PASSWORD")

def get_connection():
    # Connessione thin (non serve installare instant client)
    return oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=DB_DSN,
        config_dir=WALLET_PATH,
        wallet_location=WALLET_PATH,
        wallet_password=WALLET_PWD
    )

def fetch_price_data(vehicle_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT reference_date, price_a_plus, price_ab, price_b_plus 
        FROM RC.price_history 
        WHERE vehicle_id = :v_id 
        ORDER BY reference_date ASC
    """
    
    cursor.execute(query, v_id=vehicle_id)
    columns = [col[0] for col in cursor.description]
    data = [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    cursor.close()
    conn.close()
    return data

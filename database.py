import oracledb

def get_connection():
    # Credenziali basate sul tuo Docker e sui tuoi script SQL
    user = "greencare_service"
    password = "greencare"
    # Prova XE in maiuscolo come indicato nel tuo docker-compose
    dsn = "localhost:1521/XEPDB1" 
    
    try:
        # Questa riga stabilisce la connessione vera e propria
        conn = oracledb.connect(user=user, password=password, dsn=dsn)
        return conn
    except Exception as e:
        # Se vedi "Errore Database" sul sito, controlla qui nel terminale di VS Code!
        print(f"ERRORE REALE: {e}")
        return None
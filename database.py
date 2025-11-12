import pymysql
from pymysql.connections import Connection
from contextlib import contextmanager
import os
from dotenv import load_dotenv

load_dotenv()


class Database:
    """Clase para manejar conexiones a la base de datos MySQL"""
    
    def __init__(self):
        self.config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', '3306')),
            'database': os.getenv('DB_NAME', 'airportdb'),
            'user': os.getenv('DB_USER', 'root'),
            'password': os.getenv('DB_PASSWORD', ''),
            'charset': 'utf8mb4',
            'cursorclass': pymysql.cursors.DictCursor
        }
    
    def get_connection(self) -> Connection:
        """Obtiene una nueva conexión a la base de datos"""
        return pymysql.connect(**self.config)
    
    @contextmanager
    def get_transaction(self):
        """Context manager para manejar transacciones con commit/rollback automático"""
        conn = self.get_connection()
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()


# Instancia global de la base de datos
db = Database()

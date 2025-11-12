"""
Configuración centralizada de la aplicación
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Configuración de la aplicación"""
    
    # Base de datos
    DB_HOST: str = os.getenv('DB_HOST', 'localhost')
    DB_PORT: str = os.getenv('DB_PORT', '5432')
    DB_NAME: str = os.getenv('DB_NAME', 'airportdb')
    DB_USER: str = os.getenv('DB_USER', 'postgres')
    DB_PASSWORD: str = os.getenv('DB_PASSWORD', '')
    
    # Visa DPS
    VISA_API_URL: str = os.getenv('VISA_API_URL', 'https://sandbox.api.visa.com')
    VISA_API_KEY: str = os.getenv('VISA_API_KEY', '')
    VISA_SHARED_SECRET: str = os.getenv('VISA_SHARED_SECRET', '')
    VISA_USER_ID: str = os.getenv('VISA_USER_ID', 'merchant_001')
    VISA_KEY_ID: str = os.getenv('VISA_KEY_ID', '')
    
    # Certificados
    VISA_PRIVATE_KEY_PATH: str = os.getenv('VISA_PRIVATE_KEY_PATH', '../backend/privateKey-b4c292ac-a3bb-466a-a55a-c61810350a54.pem')
    VISA_CERT_PATH: str = os.getenv('VISA_CERT_PATH', '../backend/public_key.pem')
    
    # API
    API_TITLE: str = "Airport Booking API"
    API_VERSION: str = "1.0.0"
    API_DESCRIPTION: str = "API para reserva de vuelos con integración Visa DPS"
    
    # CORS
    CORS_ORIGINS: list = ["http://localhost:3000", "http://localhost:5173", "http://localhost:5174"]
    
    # Ambiente
    ENVIRONMENT: str = os.getenv('ENVIRONMENT', 'development')
    DEBUG: bool = os.getenv('DEBUG', 'True').lower() == 'true'
    
    @property
    def database_url(self) -> str:
        """Construye la URL de conexión a la base de datos"""
        return f"postgresql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"


settings = Settings()

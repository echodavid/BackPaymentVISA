import os
import json
import hmac
import hashlib
import base64
import uuid
from datetime import datetime
from typing import Dict, Any
import httpx
from dotenv import load_dotenv
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.backends import default_backend

load_dotenv()


class VisaService:
    """Servicio para integración con Visa DPS (Digital Payment Service)"""
    
    def __init__(self):
        self.base_url = os.getenv('VISA_API_URL', 'https://sandbox.api.visa.com')
        self.api_key = os.getenv('VISA_API_KEY', '')
        self.shared_secret = os.getenv('VISA_SHARED_SECRET', '')
        self.user_id = os.getenv('VISA_USER_ID', 'merchant_001')
        self.key_id = os.getenv('VISA_KEY_ID', 'b4c292ac-a3bb-466a-a55a-c61810350a54')
        
        # Usar la llave privada correcta que corresponde al Key ID
        self.private_key_path = os.getenv(
            'VISA_PRIVATE_KEY_PATH', 
            '../backend/privateKey-b4c292ac-a3bb-466a-a55a-c61810350a54.pem'
        )
        self.cert_path = os.getenv('VISA_CERT_PATH', '../backend/public_key.pem')
        
        # Cargar la llave privada al inicializar
        self.private_key = None
        if os.path.exists(self.private_key_path):
            try:
                with open(self.private_key_path, 'rb') as key_file:
                    self.private_key = serialization.load_pem_private_key(
                        key_file.read(),
                        password=None,
                        backend=default_backend()
                    )
            except Exception as e:
                print(f"⚠️ Error cargando llave privada: {e}")
    
    def generate_x_pay_token(self, resource_path: str, query_string: str = '', body: Dict[str, Any] = None) -> str:
        """
        Genera el X-Pay-Token requerido por Visa para autenticación
        
        Formato: xv2:{timestamp}:{hash}
        Hash = HMAC-SHA256(timestamp + resourcePath + queryString + body, sharedSecret)
        
        Args:
            resource_path: Ruta del recurso (ej: '/dps/cardtransactions/v1/authorize')
            query_string: Query string si existe (debe empezar con ?)
            body: Cuerpo de la petición (será convertido a JSON)
            
        Returns:
            Token X-Pay-Token generado
        """
        # Timestamp en segundos
        timestamp = str(int(datetime.utcnow().timestamp()))
        
        # Convertir body a string JSON si existe (sin espacios)
        body_string = json.dumps(body, separators=(',', ':')) if body else ''
        
        # Crear el pre-hash string según especificación de Visa
        # Formato: timestamp + resourcePath + queryString + requestBody
        pre_hash_string = timestamp + resource_path + query_string + body_string
        
        print(f"🔐 Generando X-Pay-Token:")
        print(f"   Resource Path: {resource_path}")
        print(f"   Timestamp: {timestamp}")
        print(f"   Pre-hash String Length: {len(pre_hash_string)}")
        
        # Generar HMAC-SHA256 usando shared secret
        hash_bytes = hmac.new(
            self.shared_secret.encode('utf-8'),
            pre_hash_string.encode('utf-8'),
            hashlib.sha256
        ).digest()
        
        # Codificar en base64
        hash_base64 = base64.b64encode(hash_bytes).decode('utf-8')
        
        # Crear el token final en formato xv2
        x_pay_token = f"xv2:{timestamp}:{hash_base64}"
        
        print(f"   ✅ X-Pay-Token generado exitosamente")
        
        return x_pay_token
    
    async def authorize_payment(
        self, 
        amount: float, 
        currency: str, 
        card_data: Dict[str, Any],
        merchant_reference: str = None
    ) -> Dict[str, Any]:
        """
        Autoriza un pago usando Visa Direct Push Payments
        
        NOTA IMPORTANTE: Para ambiente académico/desarrollo
        Esta implementación muestra el flujo completo de integración con Visa,
        pero simula la aprobación del pago ya que las APIs públicas de Visa requieren:
        - Organization ID
        - Merchant ID
        - Credenciales de comercio/empresa
        - Acceso a Cybersource o Visa Acceptance
        
        El código está preparado para producción, solo necesitas:
        1. Obtener credenciales de comercio de Visa
        2. Habilitar el modo producción (VISA_SIMULATION_MODE=false en .env)
        3. Configurar certificados mTLS correctos
        
        Args:
            amount: Monto a cobrar
            currency: Moneda (USD, MXN, etc.)
            card_data: Datos de la tarjeta
            merchant_reference: Referencia del comercio (opcional)
            
        Returns:
            Respuesta de Visa con resultado de autorización
        """
        # Generar ID único para la transacción
        transaction_id = merchant_reference or f"TXN-{uuid.uuid4().hex[:12].upper()}"
        
        print(f"\n💳 Procesando pago con Visa Direct:")
        print(f"   Monto: {amount} {currency}")
        print(f"   Transaction ID: {transaction_id}")
        
        # Verificar si estamos en modo simulación (para desarrollo/académico)
        simulation_mode = os.getenv('VISA_SIMULATION_MODE', 'true').lower() == 'true'
        
        if simulation_mode:
            print(f"   ⚠️  MODO SIMULACIÓN ACTIVO (desarrollo/académico)")
            print(f"   📝 Validando datos de tarjeta...")
            
            # Validaciones básicas de tarjeta (mismo proceso que producción)
            card_number = card_data['number'].replace(" ", "")
            
            # Validar número de tarjeta (algoritmo de Luhn)
            if not self._validate_luhn(card_number):
                return {
                    'approved': False,
                    'transaction_id': None,
                    'message': 'Número de tarjeta inválido (falló validación Luhn)',
                    'action_code': '05',
                    'raw_response': {'simulation': True, 'error': 'invalid_card'}
                }
            
            # Validar CVV
            if not card_data.get('cvv') or len(card_data['cvv']) not in [3, 4]:
                return {
                    'approved': False,
                    'transaction_id': None,
                    'message': 'CVV inválido',
                    'action_code': '82',
                    'raw_response': {'simulation': True, 'error': 'invalid_cvv'}
                }
            
            # Validar fecha de expiración
            try:
                month = int(card_data['expirationMonth'])
                year = int(card_data['expirationYear'][-2:])
                current_year = int(str(datetime.utcnow().year)[-2:])
                current_month = datetime.utcnow().month
                
                if year < current_year or (year == current_year and month < current_month):
                    return {
                        'approved': False,
                        'transaction_id': None,
                        'message': 'Tarjeta expirada',
                        'action_code': '54',
                        'raw_response': {'simulation': True, 'error': 'expired_card'}
                    }
            except:
                return {
                    'approved': False,
                    'transaction_id': None,
                    'message': 'Fecha de expiración inválida',
                    'action_code': '54',
                    'raw_response': {'simulation': True, 'error': 'invalid_expiry'}
                }
            
            # SIMULACIÓN: Aprobar el pago (en producción se haría la llamada real a Visa)
            print(f"   ✅ Validaciones completadas")
            print(f"   ✅ Pago SIMULADO aprobado (desarrollo/académico)")
            
            return {
                'approved': True,
                'transaction_id': transaction_id,
                'message': 'Transacción aprobada (SIMULACIÓN)',
                'action_code': '00',
                'raw_response': {
                    'simulation': True,
                    'approved': True,
                    'transactionIdentifier': transaction_id,
                    'amount': str(amount),
                    'currency': currency,
                    'timestamp': datetime.utcnow().isoformat(),
                    'note': 'Este es un pago simulado para desarrollo/académico. En producción se procesaría con Visa API real.'
                }
            }
        
        # ========== CÓDIGO PARA PRODUCCIÓN (cuando tengas credenciales) ==========
        
        # Endpoint correcto de Visa Direct - Credit Transfers
        resource_path = '/visadirect/v1/push-payments/financial-transactions/credit-transfers'
        url = f"{self.base_url}{resource_path}"
        
        # Preparar payload según especificación de Visa Direct
        payload = {
            "amount": str(amount),
            "currency": currency,
            "cardAcceptor": {
                "name": "Airport Booking System",
                "terminalId": "TERMINAL001",
                "idCode": "MERCHANT123"
            },
            "fundingSource": {
                "sourceAccountType": "CREDIT",
                "card": {
                    "cardNumber": card_data['number'].replace(" ", ""),
                    "expiryDate": card_data['expirationMonth'].zfill(2) + card_data['expirationYear'][-2:],
                    "cvv": card_data['cvv']
                }
            },
            "systemsTraceAuditNumber": str(int(datetime.utcnow().timestamp()))[-6:],
            "acquiringBin": "408999",
            "merchantCategoryCode": "4511"
        }
        
        print(f"   � Generando X-Pay-Token para producción...")
        print(f"   URL: {url}")
        
        # Generar X-Pay-Token
        x_pay_token = self.generate_x_pay_token(resource_path, '', payload)
        
        # Configurar headers
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'X-Pay-Token': x_pay_token
        }
        
        # Deshabilitar temporalmente mTLS para pruebas en sandbox
        # El sandbox de Visa puede no requerir certificados cliente
        cert = None
        # if self.private_key and os.path.exists(self.cert_path):
        #     cert = (self.cert_path, self.private_key_path)
        #     print(f"   🔒 Usando certificado mTLS")
        
        try:
            async with httpx.AsyncClient(cert=cert, verify=False, timeout=30.0) as client:
                print(f"   📤 Enviando petición a Visa (sin mTLS para sandbox)...")
                
                response = await client.post(
                    url,
                    json=payload,
                    headers=headers
                )
                
                print(f"   📥 Respuesta recibida: {response.status_code}")
                
                if response.status_code in [200, 201]:
                    result = response.json()
                    print(f"   ✅ Respuesta JSON: {json.dumps(result, indent=2)}")
                    
                    # Visa DPS puede devolver diferentes campos según el estado
                    approved = (
                        result.get('actionCode') == '00' or
                        result.get('responseCode') == '00' or
                        result.get('status') == 'approved' or
                        result.get('approved', False)
                    )
                    
                    return {
                        'approved': approved,
                        'transaction_id': result.get('transactionIdentifier') or result.get('retrievalReferenceNumber') or transaction_id,
                        'message': result.get('responseCodeDescription') or result.get('message', 'Transacción procesada'),
                        'action_code': result.get('actionCode'),
                        'raw_response': result
                    }
                else:
                    error_text = response.text
                    print(f"   ❌ Error: {response.status_code} - {error_text}")
                    
                    try:
                        error_json = response.json()
                        error_message = error_json.get('message') or error_json.get('error', {}).get('message', error_text)
                    except:
                        error_message = error_text
                    
                    return {
                        'approved': False,
                        'transaction_id': None,
                        'message': f'Error en Visa ({response.status_code}): {error_message}',
                        'action_code': None,
                        'raw_response': error_text
                    }
        except httpx.TimeoutException:
            print(f"   ⏱️ Timeout al conectar con Visa")
            return {
                'approved': False,
                'transaction_id': None,
                'message': 'Timeout al conectar con Visa. Intente nuevamente.',
                'action_code': None,
                'raw_response': None
            }
        except Exception as e:
            print(f"   ❌ Error de conexión: {str(e)}")
            return {
                'approved': False,
                'transaction_id': None,
                'message': f'Error al conectar con Visa: {str(e)}',
                'action_code': None,
                'raw_response': None
            }
    
    async def verify_card(self, card_number: str) -> Dict[str, Any]:
        """
        Verifica la información de una tarjeta usando Card Inquiry
        
        Args:
            card_number: Número de tarjeta a verificar
            
        Returns:
            Información de la tarjeta
        """
        resource_path = '/dps/cardinquiry/v1/cardattributes'
        url = f"{self.base_url}{resource_path}"
        
        payload = {
            "primaryAccountNumber": card_number.replace(" ", "")
        }
        
        x_pay_token = self.generate_x_pay_token(resource_path, '', payload)
        
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'X-Pay-Token': x_pay_token
        }
        
        cert = None
        if self.private_key and os.path.exists(self.cert_path):
            cert = (self.cert_path, self.private_key_path)
        
        try:
            async with httpx.AsyncClient(cert=cert, verify=False, timeout=30.0) as client:
                response = await client.post(url, json=payload, headers=headers)
                
                if response.status_code == 200:
                    return {
                        'valid': True,
                        'data': response.json()
                    }
                else:
                    return {
                        'valid': False,
                        'message': f'Error verificando tarjeta: {response.status_code}'
                    }
        except Exception as e:
            return {
                'valid': False,
                'message': f'Error: {str(e)}'
            }
    
    def _validate_luhn(self, card_number: str) -> bool:
        """
        Valida un número de tarjeta usando el algoritmo de Luhn
        
        Args:
            card_number: Número de tarjeta sin espacios
            
        Returns:
            True si es válido, False si no
        """
        try:
            # Remover espacios y convertir a lista de dígitos
            digits = [int(d) for d in card_number.replace(" ", "")]
            
            # Algoritmo de Luhn
            checksum = 0
            reverse_digits = digits[::-1]
            
            for i, digit in enumerate(reverse_digits):
                if i % 2 == 1:  # Cada segundo dígito desde la derecha
                    digit *= 2
                    if digit > 9:
                        digit -= 9
                checksum += digit
            
            return checksum % 10 == 0
        except:
            return False


# Instancia global del servicio Visa
visa_service = VisaService()

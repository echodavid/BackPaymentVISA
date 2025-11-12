"""
Servicio de lógica de negocio para reservas
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class BookingService:
    """Servicio para manejar la lógica de reservas"""
    
    @staticmethod
    def validate_passenger_data(passenger: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """
        Valida los datos del pasajero
        
        Returns:
            (is_valid, error_message)
        """
        if not passenger.get('passportno'):
            return False, "Número de pasaporte requerido"
        
        if not passenger.get('firstname'):
            return False, "Nombre requerido"
        
        if not passenger.get('lastname'):
            return False, "Apellido requerido"
        
        # Validar formato de pasaporte (ejemplo simple)
        passport = passenger['passportno']
        if len(passport) < 6 or len(passport) > 20:
            return False, "Formato de pasaporte inválido"
        
        return True, None
    
    @staticmethod
    def validate_payment_data(payment: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """
        Valida los datos de pago
        
        Returns:
            (is_valid, error_message)
        """
        # Validar número de tarjeta
        card_number = payment.get('card_number', '').replace(' ', '')
        if not card_number.isdigit():
            return False, "Número de tarjeta inválido"
        
        if len(card_number) < 13 or len(card_number) > 19:
            return False, "Longitud de tarjeta inválida"
        
        # Validar algoritmo de Luhn
        if not BookingService._luhn_check(card_number):
            return False, "Número de tarjeta inválido (Luhn check)"
        
        # Validar CVV
        cvv = payment.get('cvv', '')
        if not cvv.isdigit() or len(cvv) not in [3, 4]:
            return False, "CVV inválido"
        
        # Validar fecha de expiración
        exp_month = payment.get('expiration_month', '')
        exp_year = payment.get('expiration_year', '')
        
        try:
            month = int(exp_month)
            year = int(exp_year)
            
            if month < 1 or month > 12:
                return False, "Mes de expiración inválido"
            
            # Verificar que no esté vencida
            current_year = datetime.now().year
            current_month = datetime.now().month
            
            if year < current_year or (year == current_year and month < current_month):
                return False, "Tarjeta vencida"
            
        except ValueError:
            return False, "Fecha de expiración inválida"
        
        return True, None
    
    @staticmethod
    def _luhn_check(card_number: str) -> bool:
        """
        Implementa el algoritmo de Luhn para validar números de tarjeta
        """
        def digits_of(n):
            return [int(d) for d in str(n)]
        
        digits = digits_of(card_number)
        odd_digits = digits[-1::-2]
        even_digits = digits[-2::-2]
        checksum = sum(odd_digits)
        
        for d in even_digits:
            checksum += sum(digits_of(d * 2))
        
        return checksum % 10 == 0
    
    @staticmethod
    def validate_seat_format(seat: str) -> tuple[bool, Optional[str]]:
        """
        Valida el formato del asiento (ej: 12A, 5B, etc.)
        """
        if not seat or len(seat) < 2:
            return False, "Formato de asiento inválido"
        
        # Extraer número y letra
        row = seat[:-1]
        letter = seat[-1]
        
        if not row.isdigit():
            return False, "Número de fila inválido"
        
        if not letter.isalpha():
            return False, "Letra de asiento inválida"
        
        row_num = int(row)
        if row_num < 1 or row_num > 60:
            return False, "Número de fila fuera de rango"
        
        if letter.upper() not in 'ABCDEFGHIJK':
            return False, "Letra de asiento inválida"
        
        return True, None
    
    @staticmethod
    def calculate_total_price(base_price: float, taxes: float = 0.0, fees: float = 0.0) -> float:
        """
        Calcula el precio total de una reserva
        """
        return round(base_price + taxes + fees, 2)
    
    @staticmethod
    def format_booking_reference(booking_id: int) -> str:
        """
        Genera una referencia de reserva legible
        """
        # Formato: BK-XXXXXX
        return f"BK-{booking_id:06d}"
    
    @staticmethod
    def get_card_type(card_number: str) -> str:
        """
        Identifica el tipo de tarjeta por su número
        """
        card_number = card_number.replace(' ', '')
        
        if card_number.startswith('4'):
            return 'VISA'
        elif card_number.startswith('5'):
            return 'MASTERCARD'
        elif card_number.startswith('3'):
            if card_number[1] in ['4', '7']:
                return 'AMEX'
        elif card_number.startswith('6'):
            return 'DISCOVER'
        
        return 'UNKNOWN'


booking_service = BookingService()

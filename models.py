from typing import Optional
from pydantic import BaseModel, Field
from datetime import datetime


class MsgPayload(BaseModel):
    msg_id: Optional[int]
    msg_name: str


# Modelos para el endpoint de compra
class PassengerData(BaseModel):
    passenger_id: Optional[int] = None
    passportno: str = Field(..., description="Número de pasaporte")
    firstname: str = Field(..., description="Nombre del pasajero")
    lastname: str = Field(..., description="Apellido del pasajero")


class PaymentData(BaseModel):
    card_number: str = Field(..., description="Número de tarjeta")
    expiration_month: str = Field(..., description="Mes de expiración (MM)")
    expiration_year: str = Field(..., description="Año de expiración (YYYY)")
    cvv: str = Field(..., description="CVV de la tarjeta")


class PurchaseRequest(BaseModel):
    flight_id: int = Field(..., description="ID del vuelo")
    passenger: PassengerData
    seat: str = Field(..., description="Asiento seleccionado")
    price: float = Field(..., description="Precio del boleto")
    payment: PaymentData


class PurchaseResponse(BaseModel):
    success: bool
    booking_id: Optional[int] = None
    message: str
    transaction_id: Optional[str] = None


# Modelos para Visa DPS
class VisaCardData(BaseModel):
    number: str
    expirationMonth: str
    expirationYear: str
    cvv: str


class VisaPaymentData(BaseModel):
    card: VisaCardData


class VisaAuthorizationRequest(BaseModel):
    amount: float
    currency: str = "USD"
    payment: VisaPaymentData


class VisaAuthorizationResponse(BaseModel):
    approved: bool
    transaction_id: Optional[str] = None
    message: Optional[str] = None

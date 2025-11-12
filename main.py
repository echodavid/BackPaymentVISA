from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from models import (
    MsgPayload, 
    PurchaseRequest, 
    PurchaseResponse,
    VisaCardData
)
from database import db
from visa_service import visa_service
from services.booking_service import booking_service
from config import settings
import logging

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.API_TITLE,
    description=settings.API_DESCRIPTION,
    version=settings.API_VERSION
)

# Configurar CORS para permitir peticiones desde el frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS + ["*"],  # En producción, solo orígenes específicos
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

messages_list: dict[int, MsgPayload] = {}


@app.get("/")
def root() -> dict[str, str]:
    return {
        "message": "Airport Booking API - Sistema de reserva de vuelos",
        "version": settings.API_VERSION,
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    """Endpoint para verificar el estado de la API"""
    try:
        # Verificar conexión a BD
        with db.get_transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"
        logger.error(f"Database health check failed: {e}")
    
    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": "airport-booking-api",
        "database": db_status,
        "visa_configured": "yes" if settings.VISA_API_KEY else "no",
        "environment": settings.ENVIRONMENT
    }


# ==================== ENDPOINT PRINCIPAL DE COMPRA ====================
@app.post("/purchase", response_model=PurchaseResponse, status_code=status.HTTP_200_OK)
async def purchase_ticket(request: PurchaseRequest) -> PurchaseResponse:
    """
    Endpoint principal para compra de boletos de avión
    
    Proceso:
    1. Valida datos de entrada
    2. Inicia transacción en BD
    3. Inserta/actualiza pasajero
    4. Crea reserva provisional
    5. Autoriza pago con Visa DPS
    6. Confirma o cancela según resultado
    7. Retorna respuesta al cliente
    """
    logger.info(f"🎫 Iniciando compra para vuelo {request.flight_id}")
    
    # ===== VALIDACIONES PREVIAS =====
    # Validar datos del pasajero
    valid_passenger, error_msg = booking_service.validate_passenger_data(
        request.passenger.model_dump()
    )
    if not valid_passenger:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Datos de pasajero inválidos: {error_msg}"
        )
    
    # Validar datos de pago
    valid_payment, error_msg = booking_service.validate_payment_data(
        request.payment.model_dump()
    )
    if not valid_payment:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Datos de pago inválidos: {error_msg}"
        )
    
    # Validar formato de asiento
    valid_seat, error_msg = booking_service.validate_seat_format(request.seat)
    if not valid_seat:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Asiento inválido: {error_msg}"
        )
    
    # Validar monto
    if request.price <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El precio debe ser mayor a 0"
        )
    
    logger.info(f"✅ Validaciones previas completadas")
    
    try:
        with db.get_transaction() as conn:
            cursor = conn.cursor()
            
            # ===== PASO 1: Gestionar Pasajero =====
            passenger_id = request.passenger.passenger_id
            
            if not passenger_id:
                # Verificar si el pasajero ya existe por número de pasaporte
                cursor.execute(
                    "SELECT passenger_id FROM passenger WHERE passportno = %s",
                    (request.passenger.passportno,)
                )
                existing = cursor.fetchone()
                
                if existing:
                    passenger_id = existing['passenger_id']
                    logger.info(f"👤 Pasajero existente encontrado: {passenger_id}")
                else:
                    # Insertar nuevo pasajero (MySQL no soporta RETURNING)
                    cursor.execute(
                        """
                        INSERT INTO passenger (passportno, firstname, lastname)
                        VALUES (%s, %s, %s)
                        """,
                        (
                            request.passenger.passportno,
                            request.passenger.firstname,
                            request.passenger.lastname
                        )
                    )
                    passenger_id = cursor.lastrowid
                    logger.info(f"👤 Nuevo pasajero creado: {passenger_id}")
            
            # ===== PASO 2: Verificar disponibilidad del vuelo =====
            cursor.execute(
                """
                SELECT flight_id, flightno, departure, arrival
                FROM flight
                WHERE flight_id = %s
                """,
                (request.flight_id,)
            )
            flight = cursor.fetchone()
            
            if not flight:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Vuelo {request.flight_id} no encontrado"
                )
            
            logger.info(f"✈️  Vuelo encontrado: {flight['flightno']}")
            
            # ===== PASO 3: Verificar disponibilidad del asiento =====
            cursor.execute(
                """
                SELECT booking_id FROM booking
                WHERE flight_id = %s AND seat = %s
                """,
                (request.flight_id, request.seat)
            )
            seat_taken = cursor.fetchone()
            
            if seat_taken:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"El asiento {request.seat} ya está reservado para este vuelo"
                )
            
            logger.info(f"💺 Asiento {request.seat} disponible")
            
            # ===== PASO 4: Crear reserva provisional =====
            cursor.execute(
                """
                INSERT INTO booking (flight_id, seat, passenger_id, price)
                VALUES (%s, %s, %s, %s)
                """,
                (request.flight_id, request.seat, passenger_id, request.price)
            )
            booking_id = cursor.lastrowid
            booking_reference = booking_service.format_booking_reference(booking_id)
            logger.info(f"📝 Reserva provisional creada: {booking_reference}")
            
            # ===== PASO 5: Autorizar pago con Visa DPS =====
            logger.info("💳 Iniciando autorización de pago con Visa DPS...")
            
            card_data = {
                'number': request.payment.card_number,
                'expirationMonth': request.payment.expiration_month,
                'expirationYear': request.payment.expiration_year,
                'cvv': request.payment.cvv
            }
            
            card_type = booking_service.get_card_type(request.payment.card_number)
            logger.info(f"💳 Tipo de tarjeta: {card_type}")
            
            visa_response = await visa_service.authorize_payment(
                amount=request.price,
                currency='USD',
                card_data=card_data,
                merchant_reference=booking_reference
            )
            
            # ===== PASO 6: Procesar resultado de Visa =====
            if visa_response['approved']:
                # Pago aprobado - Confirmar transacción
                transaction_id = visa_response.get('transaction_id')
                logger.info(f"✅ Pago aprobado! Transaction ID: {transaction_id}")
                logger.info(f"✅ Reserva confirmada: {booking_reference}")
                
                # Aquí podrías actualizar un campo de estado en booking si lo tienes
                # cursor.execute(
                #     "UPDATE booking SET status = 'confirmed', transaction_id = %s WHERE booking_id = %s",
                #     (transaction_id, booking_id)
                # )
                
                return PurchaseResponse(
                    success=True,
                    booking_id=booking_id,
                    message=f"¡Compra exitosa! Referencia: {booking_reference}",
                    transaction_id=transaction_id
                )
            else:
                # Pago rechazado - Hacer rollback
                error_message = visa_response.get('message', 'Pago rechazado')
                logger.warning(f"❌ Pago rechazado: {error_message}")
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail=f"Pago rechazado: {error_message}"
                )
    
    except HTTPException:
        # Re-lanzar excepciones HTTP
        raise
    except Exception as e:
        logger.error(f"❌ Error en proceso de compra: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error interno del servidor: {str(e)}"
        )


# ==================== ENDPOINTS AUXILIARES ====================
@app.get("/flights")
async def get_flights(origin: str = None, destination: str = None):
    """Obtiene lista de vuelos disponibles"""
    try:
        with db.get_transaction() as conn:
            cursor = conn.cursor()
            
            query = """
                SELECT f.flight_id, f.flightno, f.departure, f.arrival,
                       ao.name as origin_airport, ad.name as destination_airport,
                       f.aircraft_code
                FROM flight f
                JOIN airport ao ON f.departure_airport = ao.iata_code
                JOIN airport ad ON f.arrival_airport = ad.iata_code
                WHERE 1=1
            """
            params = []
            
            if origin:
                query += " AND f.departure_airport = %s"
                params.append(origin)
            
            if destination:
                query += " AND f.arrival_airport = %s"
                params.append(destination)
            
            query += " LIMIT 100"
            
            cursor.execute(query, params)
            flights = cursor.fetchall()
            
            return {
                "flights": [
                    {
                        "flight_id": f['flight_id'],
                        "flightno": f['flightno'],
                        "departure": f['departure'].isoformat() if f.get('departure') else None,
                        "arrival": f['arrival'].isoformat() if f.get('arrival') else None,
                        "origin": f['departure_airport'],
                        "destination": f['arrival_airport'],
                        "aircraft": f.get('aircraft_code')
                    }
                    for f in flights
                ]
            }
    except Exception as e:
        logger.error(f"Error obteniendo vuelos: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@app.get("/booking/{booking_id}")
async def get_booking(booking_id: int):
    """Obtiene detalles de una reserva"""
    try:
        with db.get_transaction() as conn:
            cursor = conn.cursor()
            
            cursor.execute(
                """
                SELECT b.booking_id, b.flight_id, b.seat, b.price,
                       p.firstname, p.lastname, p.passportno,
                       f.flightno
                FROM booking b
                JOIN passenger p ON b.passenger_id = p.passenger_id
                JOIN flight f ON b.flight_id = f.flight_id
                WHERE b.booking_id = %s
                """,
                (booking_id,)
            )
            booking = cursor.fetchone()
            
            if not booking:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Reserva no encontrada"
                )
            
            return {
                "booking_id": booking['booking_id'],
                "flight_id": booking['flight_id'],
                "seat": booking['seat'],
                "price": float(booking['price']),
                "passenger": {
                    "firstname": booking['firstname'],
                    "lastname": booking['lastname'],
                    "passportno": booking['passportno']
                },
                "flight_number": booking['flightno']
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error obteniendo reserva: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== ENDPOINTS DE EJEMPLO (Mantener si son útiles) ====================
@app.get("/about")
def about() -> dict[str, str]:
    return {"message": "Airport Booking API - Sistema de reserva de vuelos con Visa DPS"}


@app.post("/messages/{msg_name}/")
def add_msg(msg_name: str) -> dict[str, MsgPayload]:
    msg_id = max(messages_list.keys()) + 1 if messages_list else 0
    messages_list[msg_id] = MsgPayload(msg_id=msg_id, msg_name=msg_name)
    return {"message": messages_list[msg_id]}


@app.get("/messages")
def message_items() -> dict[str, dict[int, MsgPayload]]:
    return {"messages:": messages_list}

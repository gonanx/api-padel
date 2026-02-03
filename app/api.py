import os
from datetime import datetime
from decimal import Decimal

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .models import Usuario, Pista, Horario, Extra, Reserva, HorarioReserva

api_bp = Blueprint("api", __name__)

def _user_id() -> int:
    """Extrae el ID del usuario del token JWT."""
    return int(get_jwt_identity())

# --- PERFIL DE USUARIO ---
@api_bp.get("/me")
@jwt_required()
def get_me():
    """Retorna los datos del usuario autenticado para el Dashboard."""
    user = db.session.get(Usuario, _user_id())
    if not user:
        return {"error": "Usuario no encontrado"}, 404
    
    return {
        "id": user.id,
        "nombre": user.nombre,
        "email": user.email,
        "rol": getattr(user, 'rol', 'Usuario')
    }, 200

# --- PISTAS Y HORARIOS ---
@api_bp.get("/pistas")
@jwt_required()
def get_pistas():
    """Lista todas las pistas disponibles."""
    pistas = Pista.query.all()
    result = []
    for p in pistas:
        result.append({
            "id": p.id,
            "nombre": p.nombre,
            "cubierta": p.cubierta,
            "precio_base": f"{p.precio_base:.2f}",
            "fotos": getattr(p, "fotos", []) # Fotos dinámicas si existen
        })
    return {"pistas": result}, 200

@api_bp.get("/horarios")
@jwt_required()
def get_horarios():
    """Lista el catálogo maestro de horarios."""
    horarios = Horario.query.all()
    return {"horarios": [{"id": h.id, "franja": h.franja, "turno": h.turno} for h in horarios]}, 200

# --- DISPONIBILIDAD ---
@api_bp.post("/disponibilidadpista")
@jwt_required()
def get_disponibilidad_pista():
    """Busca horarios libres para una pista y fecha específica."""
    data = request.get_json(silent=True) or {}
    pista_id = data.get("pista_id")
    fecha = data.get("fecha")

    if not pista_id or not fecha:
        return {"error": "pista_id y fecha son obligatorios"}, 400

    try:
        fecha_dt = datetime.strptime(fecha, "%Y-%m-%d").date()
    except ValueError:
        return {"error": "Formato de fecha inválido (YYYY-MM-DD)"}, 400

    todos_horarios = Horario.query.all()
    
    # Obtenemos IDs de horarios ya reservados para evitar duplicados
    reservados = (
        db.session.query(HorarioReserva.horario_id)
        .join(Reserva)
        .filter(Reserva.pista_id == pista_id, Reserva.fecha == fecha_dt)
        .all()
    )
    reservados_ids = {r[0] for r in reservados}

    disponibles = [
        {"id": h.id, "franja": h.franja, "turno": h.turno}
        for h in todos_horarios if h.id not in reservados_ids
    ]

    return {"disponibilidades": disponibles}, 200

# --- CÁLCULO DE PRECIO ---
@api_bp.post("/calcular_precio")
@jwt_required()
def calcular_precio():
    """Calcula el coste total antes de confirmar la reserva."""
    data = request.get_json(silent=True) or {}
    pista_id = data.get("pista_id")
    fecha = data.get("fecha")
    horario_ids = data.get("horario_ids", [])

    if not pista_id or not fecha or not horario_ids:
        return {"error": "Datos incompletos para calcular"}, 400

    pista = db.session.get(Pista, pista_id)
    if not pista: return {"error": "Pista no encontrada"}, 404

    try:
        fecha_dt = datetime.strptime(fecha, "%Y-%m-%d").date()
    except ValueError: return {"error": "Fecha inválida"}, 400

    precio_franja = Decimal(str(pista.precio_base))
    total_precio = precio_franja * Decimal(len(horario_ids))

    # Lógica de recargo por fin de semana
    extra_aplicado = None
    if fecha_dt.weekday() >= 5: # 5=Sábado, 6=Domingo
        extra = Extra.query.filter(db.func.lower(Extra.nombre).contains("fin")).first()
        if extra:
            total_precio += Decimal(str(extra.precio_extra))
            extra_aplicado = {"nombre": extra.nombre, "precio": f"{extra.precio_extra:.2f}"}

    return {
        "total_precio": f"{total_precio:.2f}",
        "precio_por_franja": f"{precio_franja:.2f}",
        "extra_aplicado": extra_aplicado
    }, 200

# --- RESERVAR ---
@api_bp.post("/reservar")
@jwt_required()
def reservar():
    """Crea una reserva y sus detalles horarios asociados."""
    user_id = _user_id()
    data = request.get_json(silent=True) or {}
    pista_id = data.get("pista_id")
    fecha_str = data.get("fecha")
    horario_ids = list(set(data.get("horario_ids", []))) # Evitar duplicados

    if not all([pista_id, fecha_str, horario_ids]):
        return {"error": "Faltan datos obligatorios"}, 400

    try:
        fecha_dt = datetime.strptime(fecha_str, "%Y-%m-%d").date()
        pista = db.session.get(Pista, pista_id)
        
        # 1. Validación de seguridad: Verificar conflictos de última hora
        conflictos = db.session.query(HorarioReserva).join(Reserva).filter(
            Reserva.pista_id == pista_id,
            Reserva.fecha == fecha_dt,
            HorarioReserva.horario_id.in_(horario_ids)
        ).first()
        
        if conflictos:
            return {"error": "Uno o más horarios ya han sido ocupados"}, 409

        # 2. Cabecera de reserva
        reserva = Reserva(usuario_id=user_id, pista_id=pista_id, fecha=fecha_dt)
        
        precio_f = Decimal(str(pista.precio_base))
        total = precio_f * len(horario_ids)
        
        # Si el modelo tiene el campo total_precio, lo guardamos directamente
        if hasattr(Reserva, 'total_precio'):
            reserva.total_precio = total

        db.session.add(reserva)
        db.session.flush() # Generar ID de reserva sin cerrar transacción

        # 3. Detalle de los horarios reservados
        for hid in horario_ids:
            db.session.add(HorarioReserva(reserva_id=reserva.id, horario_id=hid, precio=precio_f))

        db.session.commit()
        return {"message": "Reserva creada con éxito", "reserva_id": reserva.id}, 201

    except Exception as e:
        db.session.rollback()
        return {"error": "Error interno", "detail": str(e)}, 500

# --- MIS RESERVAS ---
@api_bp.get("/mis_reservas")
@jwt_required()
def get_mis_reservas():
    """Retorna el historial de reservas del usuario logueado."""
    user_id = _user_id()
    reservas = Reserva.query.filter_by(usuario_id=user_id).order_by(Reserva.fecha.desc()).all()
    
    result = []
    for r in reservas:
        result.append({
            "id": r.id,
            "pista_nombre": r.pista.nombre,
            "fecha": r.fecha.strftime("%Y-%m-%d"),
            "total": f"{sum(Decimal(str(hr.precio)) for hr in r.horarios):.2f}",
            "horarios": [{"franja": hr.horario.franja} for hr in r.horarios]
        })
    return {"reservas": result}, 200

# --- CANCELAR ---
@api_bp.post("/cancelar_reserva")
@jwt_required()
def cancelar_reserva():
    """Cancela una reserva si pertenece al usuario."""
    user_id = _user_id()
    reserva_id = request.get_json().get("reserva_id")
    
    reserva = db.session.get(Reserva, reserva_id)
    if not reserva or reserva.usuario_id != user_id:
        return {"error": "No tienes permiso para cancelar esta reserva"}, 404

    # Limpiar detalles y cabecera
    HorarioReserva.query.filter_by(reserva_id=reserva.id).delete()
    db.session.delete(reserva)
    db.session.commit()
    return {"message": "Reserva cancelada correctamente"}, 200

# --- PANEL ADMIN ---
@api_bp.get("/admin/todas_reservas")
@jwt_required()
def get_all_bookings():
    """Acceso exclusivo para administradores."""
    if get_jwt().get("rol") != "Administrador":
        return {"error": "Acceso restringido"}, 403
        
    todas = Reserva.query.order_by(Reserva.fecha.desc()).all()
    result = []
    for r in todas:
        result.append({
            "id": r.id,
            "fecha": r.fecha.strftime("%Y-%m-%d"),
            "usuario": r.usuario.nombre,
            "pista": r.pista.nombre,
            "total": f"{sum(Decimal(str(hr.precio)) for hr in r.horarios):.2f}"
        })
    return {"reservas": result}, 200
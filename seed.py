from datetime import datetime, date
from decimal import Decimal
from app import create_app 
from app.extensions import db
from app.models import Rol, Pista, Horario, Extra, Usuario, Reserva, HorarioReserva
from werkzeug.security import generate_password_hash

app = create_app()

def seed_data():
    with app.app_context():
        print("🌱 Iniciando siembra masiva de datos...")

        # 1. ROLES
        roles_nombres = ["Administrador", "Cliente", "Premium", "Mantenimiento"]
        for nombre in roles_nombres:
            if not Rol.query.filter_by(nombre=nombre).first():
                db.session.add(Rol(nombre=nombre))
        db.session.commit()
        print("- Roles configurados.")

        # 2. PISTAS (Más variedad)
        if not Pista.query.first():
            pistas = [
                Pista(nombre="Pista Central (Cristal)", cubierta=True, plazas=4, precio_base=Decimal("25.00")),
                Pista(nombre="Pista 2 (Muro)", cubierta=False, plazas=4, precio_base=Decimal("15.00")),
                Pista(nombre="Pista 3 (Panorámica)", cubierta=True, plazas=4, precio_base=Decimal("22.50")),
                Pista(nombre="Pista 4 (Individual)", cubierta=True, plazas=2, precio_base=Decimal("12.00")),
                Pista(nombre="Pista 5 (Niños)", cubierta=False, plazas=4, precio_base=Decimal("10.00")),
                Pista(nombre="Pista VIP", cubierta=True, plazas=4, precio_base=Decimal("35.00")),
            ]
            db.session.add_all(pistas)
            print("- 6 Pistas creadas.")

        # 3. HORARIOS (Todo el día en bloques de 1.5h)
        if not Horario.query.first():
            bloques = [
                # Mañana
                ("08:00-09:30", "mañana"), ("09:30-11:00", "mañana"), ("11:00-12:30", "mañana"), ("12:30-14:00", "mañana"),
                # Tarde
                ("15:30-17:00", "tarde"), ("17:00-18:30", "tarde"), ("18:30-20:00", "tarde"),
                # Noche
                ("20:00-21:30", "noche"), ("21:30-23:00", "noche")
            ]
            for franja, turno in bloques:
                db.session.add(Horario(franja=franja, turno=turno))
            print("- Horarios de 08:00 a 23:00 creados.")

        # 4. EXTRAS
        if not Extra.query.first():
            extras = [
                Extra(nombre="Fin de Semana", precio_extra=Decimal("6.00")),
                Extra(nombre="Iluminación Nocturna", precio_extra=Decimal("3.50")),
                Extra(nombre="Alquiler Palas Pro", precio_extra=Decimal("5.00"))
            ]
            db.session.add_all(extras)
            print("- Extras configurados.")

        # 5. USUARIO DE PRUEBA (Para ahorrarte el Register en Postman)
        if not Usuario.query.filter_by(email="admin@padel.com").first():
            rol_admin = Rol.query.filter_by(nombre="Administrador").first()
            user = Usuario(
                nombre="Admin Padel",
                dni="11111111X",
                email="admin@padel.com",
                password=generate_password_hash("admin123"), # password en hash
                rol_id=rol_admin.id
            )
            db.session.add(user)
            print("- Usuario de prueba creado (admin@padel.com / admin123).")

        db.session.commit()
        print("✅ ¡Base de datos poblada con éxito!")

if __name__ == "__main__":
    seed_data()
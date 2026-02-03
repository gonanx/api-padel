from flask import Blueprint, request,current_app
from werkzeug.security import generate_password_hash, check_password_hash
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from .utils import allowed_file, make_safe_filename, ensure_folder

from .extensions import db
from .models import Usuario as User
import os
auth_bp = Blueprint("auth", __name__)

@auth_bp.post("/register")
def register():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    nombre = (data.get("nombre") or "").strip().lower()
    dni = (data.get("dni") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password or not nombre or not dni:
        return {"error": "todos los campos son obligatorios"}, 400

    if User.query.filter_by(email=email).first():
        return {"error": "email ya existe"}, 409

    user = User(email=email, nombre=nombre, dni=dni, password=generate_password_hash(password),rol_id=1)
    db.session.add(user)
    db.session.commit()
    return {"id": user.id, "email": user.email, "nombre": user.nombre, "dni": user.dni, "rol_id": user.rol_id}, 201

@auth_bp.post("/login")
def login():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = User.query.filter_by(email=email).first()
    
    # Verificamos usuario y contraseña
    if not user or not check_password_hash(user.password, password):
        return {"error": "credenciales inválidas"}, 401

    # Creamos el token (puedes meter el rol en los claims si quieres más nivel)
    token = create_access_token(identity=str(user.id), additional_claims={"rol": user.rol.nombre}) 
    
    # ESTO es lo que leerá Postman para diferenciar
    return {
        "access_token": token,
        "user": {
            "id": user.id,
            "nombre": user.nombre,
            "rol": user.rol.nombre,
            "rol_id": user.rol_id
        }
    }, 200
    
@auth_bp.get("/admin/usuarios")
@jwt_required()
def get_all_users():
    # 1. Obtenemos la identidad del que pregunta
    current_user_id = get_jwt_identity()
    admin = User.query.get(current_user_id)
    
    # 2. Verificamos si es admin (rol_id 2)
    if admin.rol_id != 2:
        return {"error": "No tienes permisos de administrador"}, 403
    
    # 3. Si es admin, devolvemos la lista
    usuarios = User.query.all()
    return [{"id": u.id, "nombre": u.nombre, "email": u.email, "dni": u.dni, "rol_id": u.rol_id} for u in usuarios], 200
    
@auth_bp.post("/delete")
def delete_account():
    data = request.get_json() or {}
    user_id = data.get("user_id")
    #borrar usuario de la base de datos
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    return {"message": "cuenta eliminada"}, 200

@auth_bp.get("/me")
@jwt_required()
def me():
    user_id = int(get_jwt_identity())
    user = User.query.get_or_404(user_id)
    return {"id": user.id, "email": user.email, "nombre": user.nombre, "dni": user.dni, "foto": user.foto,"rol_id": user.rol_id}, 200

@auth_bp.post("/change_password")
@jwt_required() 
def change_password():
    user_id = int(get_jwt_identity())
    data = request.get_json() or {}
    old_password = data.get("old_password") or ""
    new_password = data.get("new_password") or ""

    user = User.query.get_or_404(user_id)

    if not check_password_hash(user.password_hash, old_password):
        return {"error": "contraseña antigua incorrecta"}, 401

    user.password_hash = generate_password_hash(new_password)
    db.session.commit()
    return {"message": "contraseña actualizada"}, 200

@auth_bp.post("/update_image_profile")
@jwt_required()
def update_image_profile(): 
    user_id = int(get_jwt_identity())
    user = User.query.get_or_404(user_id)

    if "foto" not in request.files:
        return {"error": "no se ha enviado ninguna imagen"}, 400

    file = request.files["foto"]

    if file.filename == "":
        return {"error": "nombre de archivo vacío"}, 400

    if not allowed_file(file.filename):
        return {"error": "tipo de archivo no permitido"}, 400

    filename = make_safe_filename(file.filename)
    ensure_folder(current_app.config["UPLOAD_FOLDER"])
    filepath = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
    file.save(filepath)

    # Actualizar la ruta de la foto en el usuario
    user.foto = filename
    db.session.commit()

    return {"message": "imagen de perfil actualizada", "foto": filename}, 200
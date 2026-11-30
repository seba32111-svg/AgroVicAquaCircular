"""Administración de usuarios, zonas de cultivo y dispositivos ESP32."""
import hashlib
import secrets

import bcrypt
from bson.errors import InvalidId
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from pymongo.errors import DuplicateKeyError

from backend.app import (
    EMAIL_RE, as_oid, audit, current_user, db, roles_required, utcnow, validate_password
)

crud = Blueprint("crud", __name__, url_prefix="/admin")


def obj_id(value):
    try:
        return as_oid(value)
    except (ValueError, TypeError, InvalidId):
        abort(404)


def error(message, status=400):
    flash(message, "error")
    return current_app.view_functions["admin_panel"](), status


def text_value(field, low, high):
    value = request.form.get(field, "").strip()
    if not low <= len(value) <= high:
        raise ValueError(field)
    return value


def has_references(checks):
    return any(db()[collection].find_one(query, {"_id": 1}) is not None
               for collection, query in checks)


def remove_inactive(collection, oid, state_field, event, label, detail=None):
    result = db()[collection].delete_one({"_id": oid, state_field: False})
    if not result.deleted_count:
        return error("El registro cambió de estado. Actualiza la página e inténtalo nuevamente.", 409)
    audit(event, "exitoso", str(oid), detail or {})
    flash(f"{label} eliminado correctamente.", "success")
    return redirect(url_for("admin_panel"))


def ensure_no_live_irrigation(zone_id):
    return db().eventos_riego.find_one({"zona_id": zone_id, "estado": "activo"}) is None


@crud.post("/usuarios/<user_id>/editar")
@roles_required("administrador")
def edit_user(user_id):
    oid = obj_id(user_id)
    previous = db().usuarios.find_one({"_id": oid})
    if not previous:
        abort(404)
    try:
        name = text_value("nombre", 3, 100)
        email = request.form.get("email", "").strip().lower()
        role = request.form.get("rol", "")
        if len(email) > 254 or not EMAIL_RE.fullmatch(email) or role not in {"operador", "administrador"}:
            raise ValueError("email")
    except ValueError:
        return error("Los datos del usuario no son validos.")
    active = request.form.get("activo") == "on"
    manual = request.form.get("control_manual") == "on"
    password = request.form.get("password", "")
    if password and not validate_password(password):
        return error("La nueva contrasena no cumple la politica de seguridad.")
    if oid == current_user()["_id"] and (not active or role != "administrador"):
        return error("No puedes desactivar tu cuenta ni quitarte el rol de administrador.", 409)
    if (previous["rol"] == "administrador" and previous["activo"]
            and (not active or role != "administrador")
            and db().usuarios.count_documents({"rol": "administrador", "activo": True}) <= 1):
        return error("Debe permanecer al menos un administrador activo.", 409)
    updates = {"nombre": name, "email": email, "rol": role, "activo": active,
               "control_manual_autorizado": manual, "actualizado_en": utcnow()}
    if password:
        updates["password_hash"] = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    try:
        db().usuarios.update_one({"_id": oid}, {"$set": updates})
    except DuplicateKeyError:
        return error("El correo ya esta registrado.", 409)
    audit("usuario_modificado", "exitoso", user_id, {"rol": role, "activo": active})
    flash("Usuario actualizado correctamente.", "success")
    return redirect(url_for("admin_panel"))


@crud.post("/usuarios/<user_id>/eliminar")
@roles_required("administrador")
def delete_user(user_id):
    oid = obj_id(user_id)
    previous = db().usuarios.find_one({"_id": oid})
    if not previous:
        abort(404)
    if oid == current_user()["_id"]:
        return error("No puedes eliminar tu propia cuenta.", 409)
    if previous.get("activo") is not False:
        return error("Primero debes deshabilitar el usuario en Modificar para eliminarlo.", 409)
    if has_references([
        ("eventos_riego", {"usuario_id": oid}),
        ("reglas_riego", {"creada_por": oid}),
        ("alertas", {"$or": [{"confirmada_por": oid}, {"cerrada_por": oid}]}),
        ("auditoria", {"usuario_id": oid}),
        ("tokens_recuperacion", {"usuario_id": oid}),
    ]):
        return error("El usuario tiene registros asociados. Debe permanecer deshabilitado para conservar la trazabilidad.", 409)
    return remove_inactive("usuarios", oid, "activo", "usuario_eliminado", "Usuario",
                           {"nombre": previous.get("nombre"), "rol": previous.get("rol")})

@crud.post("/zonas/<zone_id>/editar")
@roles_required("administrador")
def edit_zone(zone_id):
    oid = obj_id(zone_id)
    if not db().zonas_cultivo.find_one({"_id": oid}):
        abort(404)
    try:
        name = text_value("nombre", 3, 80)
        crop = text_value("cultivo", 3, 80)
        location = text_value("ubicacion", 3, 120)
    except ValueError:
        return error("Nombre, cultivo o ubicacion invalidos.")
    active = request.form.get("activa") == "on"
    if not active and not ensure_no_live_irrigation(oid):
        return error("Primero debes detener el riego activo.", 409)
    db().zonas_cultivo.update_one({"_id": oid}, {"$set": {
        "nombre": name, "cultivo": crop, "ubicacion": location,
        "activa": active, "actualizada_en": utcnow(),
    }})
    if not active:
        db().dispositivos.update_many({"zona_id": oid, "activo": True}, {"$set": {
            "activo": False, "estado": "inactivo", "actualizado_en": utcnow(),
        }})
    audit("zona_modificada", "exitoso", zone_id, {"activa": active})
    flash("Zona actualizada. Reactiva los dispositivos por separado si corresponde.", "success")
    return redirect(url_for("admin_panel"))


@crud.post("/zonas/<zone_id>/eliminar")
@roles_required("administrador")
def delete_zone(zone_id):
    oid = obj_id(zone_id)
    previous = db().zonas_cultivo.find_one({"_id": oid})
    if not previous:
        abort(404)
    if previous.get("activa") is not False:
        return error("Primero debes deshabilitar la zona en Modificar para eliminarla.", 409)
    if has_references([
        ("dispositivos", {"zona_id": oid}),
        ("fuentes_agua", {"zona_id": oid}),
        ("reglas_riego", {"zona_id": oid}),
        ("eventos_riego", {"zona_id": oid}),
        ("alertas", {"zona_id": oid}),
        ("lecturas_sensor", {"meta.zona_id": oid}),
    ]):
        return error("La zona tiene dispositivos, configuración o historial asociado. Conserva la zona deshabilitada; no se borrarán sus datos.", 409)
    return remove_inactive("zonas_cultivo", oid, "activa", "zona_eliminada", "Registro de zona",
                           {"nombre": previous.get("nombre")})

@crud.post("/dispositivos")
@roles_required("administrador")
def add_device():
    try:
        name = text_value("nombre", 3, 100)
        model = text_value("modelo", 2, 80)
        zone_id = obj_id(request.form.get("zona_id"))
        interval = int(request.form.get("intervalo_segundos", "300"))
        if not 60 <= interval <= 3600:
            raise ValueError("intervalo")
    except (ValueError, TypeError):
        return error("Los datos del dispositivo son invalidos.")
    if not db().zonas_cultivo.find_one({"_id": zone_id, "activa": True}):
        return error("Selecciona una zona activa.")
    token = secrets.token_urlsafe(32)
    device = db().dispositivos.insert_one({
        "nombre": name, "modelo": model, "zona_id": zone_id,
        "token_hash": hashlib.sha256(token.encode()).hexdigest(),
        "estado": "pendiente", "activo": True, "intervalo_segundos": interval,
        "ultima_conexion": None, "creado_en": utcnow(),
    })
    audit("dispositivo_creado_panel", "exitoso", str(device.inserted_id))
    return render_template("provision.html", token=token, nombre=name), 201, {"Cache-Control": "no-store"}


@crud.post("/dispositivos/<device_id>/editar")
@roles_required("administrador")
def edit_device(device_id):
    oid = obj_id(device_id)
    previous = db().dispositivos.find_one({"_id": oid})
    if not previous:
        abort(404)
    try:
        name = text_value("nombre", 3, 100)
        model = text_value("modelo", 2, 80)
        zone_id = obj_id(request.form.get("zona_id"))
        interval = int(request.form.get("intervalo_segundos", "300"))
        if not 60 <= interval <= 3600:
            raise ValueError("intervalo")
    except (ValueError, TypeError):
        return error("Los datos del dispositivo son invalidos.")
    active = request.form.get("activo") == "on"
    zone = db().zonas_cultivo.find_one({"_id": zone_id})
    if not zone or (active and not zone.get("activa", False)):
        return error("Un dispositivo activo requiere una zona activa.")
    state = previous.get("estado", "pendiente")
    if not active:
        state = "inactivo"
    elif not previous.get("activo"):
        state = "pendiente"
    db().dispositivos.update_one({"_id": oid}, {"$set": {
        "nombre": name, "modelo": model, "zona_id": zone_id,
        "intervalo_segundos": interval, "activo": active,
        "estado": state, "actualizado_en": utcnow(),
    }})
    audit("dispositivo_modificado_panel", "exitoso", device_id, {"activo": active})
    flash("Dispositivo actualizado.", "success")
    return redirect(url_for("admin_panel"))


@crud.post("/dispositivos/<device_id>/eliminar")
@roles_required("administrador")
def delete_device(device_id):
    oid = obj_id(device_id)
    previous = db().dispositivos.find_one({"_id": oid})
    if not previous:
        abort(404)
    if previous.get("activo") is not False:
        return error("Primero debes deshabilitar el dispositivo en Modificar para eliminarlo.", 409)
    if has_references([
        ("lecturas_sensor", {"meta.dispositivo_id": oid}),
        ("eventos_riego", {"dispositivo_id": oid}),
        ("alertas", {"dispositivo_id": oid}),
    ]):
        return error("El dispositivo tiene historial asociado. Debe permanecer deshabilitado para conservar sus lecturas.", 409)
    return remove_inactive("dispositivos", oid, "activo", "dispositivo_eliminado", "Dispositivo",
                           {"nombre": previous.get("nombre")})


@crud.post("/reglas/<rule_id>/editar")
@roles_required("administrador")
def edit_rule(rule_id):
    oid = obj_id(rule_id)
    previous = db().reglas_riego.find_one({"_id": oid})
    if not previous:
        abort(404)
    zone_id = previous["zona_id"]
    active = request.form.get("activa") == "on"
    try:
        from datetime import time
        values = {field: float(request.form[field]) for field in (
            "humedad_inicio_pct", "humedad_detencion_pct", "nivel_recuperada_min_pct",
            "turbidez_max_ntu", "conductividad_max_us_cm")}
        values["duracion_max_min"] = int(request.form["duracion_max_min"])
        values["prioridad_fuente"] = request.form["prioridad_fuente"]
        values["horario_inicio"] = request.form["horario_inicio"]
        time.fromisoformat(values["horario_inicio"])
        if not (0 <= values["humedad_inicio_pct"] < values["humedad_detencion_pct"] <= 100
                and 0 <= values["nivel_recuperada_min_pct"] <= 100
                and 0 <= values["turbidez_max_ntu"] <= 100
                and 0 <= values["conductividad_max_us_cm"] <= 5000
                and 1 <= values["duracion_max_min"] <= 60
                and values["prioridad_fuente"] in {"principal", "recuperada"}):
            raise ValueError
    except (KeyError, ValueError, TypeError):
        return error("Los parámetros de la regla no son válidos.")
    if active and not db().zonas_cultivo.find_one({"_id": zone_id, "activa": True}):
        return error("La regla requiere una zona activa.", 409)
    if not ensure_no_live_irrigation(zone_id):
        return error("Primero debes detener el riego activo de esta zona.", 409)
    changed = any(previous.get(key) != value for key, value in values.items())
    if changed:
        latest = db().reglas_riego.find_one({"zona_id": zone_id}, sort=[("version", -1)])
        version = int(latest["version"]) + 1
        new_id = db().reglas_riego.insert_one({
            **values, "zona_id": zone_id, "version": version, "activa": False,
            "creada_en": utcnow(), "creada_por": current_user()["_id"],
        }).inserted_id
        db().reglas_riego.update_one({"_id": oid}, {"$set": {"activa": False}})
        target = new_id
    else:
        target = oid
        version = previous["version"]
    if active:
        db().reglas_riego.update_many({"zona_id": zone_id, "activa": True}, {"$set": {"activa": False}})
    db().reglas_riego.update_one({"_id": target}, {"$set": {"activa": active}})
    audit("regla_modificada_panel", "exitoso", str(target),
          {"version": version, "activa": active, "version_anterior_id": str(oid)})
    flash("Regla actualizada." if not changed else "Nueva versión guardada; se conserva la anterior.", "success")
    return redirect(url_for("admin_panel"))


@crud.post("/reglas/<rule_id>/eliminar")
@roles_required("administrador")
def delete_rule(rule_id):
    oid = obj_id(rule_id)
    previous = db().reglas_riego.find_one({"_id": oid})
    if not previous:
        abort(404)
    if previous.get("activa") is not False:
        return error("Primero debes deshabilitar la regla en Modificar para eliminarla.", 409)
    if not ensure_no_live_irrigation(previous["zona_id"]) or has_references([
        ("eventos_riego", {"regla_id": oid}),
        ("lecturas_sensor", {"regla_id": oid}),
    ]):
        return error("La regla tiene operaciones asociadas. Conserva la versión deshabilitada.", 409)
    detail = {key: previous.get(key) for key in (
        "version", "humedad_inicio_pct", "humedad_detencion_pct", "nivel_recuperada_min_pct",
        "turbidez_max_ntu", "conductividad_max_us_cm", "duracion_max_min", "prioridad_fuente", "horario_inicio")}
    detail["zona_id"] = str(previous["zona_id"])
    return remove_inactive("reglas_riego", oid, "activa", "regla_eliminada", "Registro de regla", detail)



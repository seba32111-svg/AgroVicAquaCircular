"""Cobertura de altas, consultas, modificaciones y bajas logicas del administrador."""
from datetime import datetime, timezone

from bson import ObjectId

from database.seed import IDS


def login(client, runtime, role="admin"):
    prefix = "admin" if role == "admin" else "operator"
    return client.post("/api/v1/auth/login", json={
        "email": runtime[f"{prefix}_email"],
        "password": runtime[f"{prefix}_password"],
    })


def test_crud_usuario(client, database, runtime):
    assert login(client, runtime).status_code == 200
    assert client.post("/admin/usuarios", data={
        "nombre": "Operador Temporal", "email": "temporal@agrovic.demo",
        "rol": "operador", "password": "TemporalSegura9!", "activo": "on",
    }).status_code == 302
    user = database.usuarios.find_one({"email": "temporal@agrovic.demo"})
    assert user and user["activo"]
    response = client.get("/admin")
    assert b"temporal@agrovic.demo" in response.data
    path = f"/admin/usuarios/{user['_id']}"
    assert client.post(path + "/editar", data={
        "nombre": "Operador Actualizado", "email": "nuevo@agrovic.demo",
        "rol": "operador", "activo": "on", "control_manual": "on",
    }).status_code == 302
    updated = database.usuarios.find_one({"_id": user["_id"]})
    assert updated["nombre"] == "Operador Actualizado"
    assert updated["email"] == "nuevo@agrovic.demo"
    assert updated["control_manual_autorizado"] is True
    assert client.post(path + "/eliminar").status_code == 409
    assert database.usuarios.find_one({"_id": user["_id"]})["activo"] is True
    assert client.post(path + "/editar", data={"nombre": "Operador Actualizado", "email": "nuevo@agrovic.demo", "rol": "operador"}).status_code == 302
    assert database.usuarios.find_one({"_id": user["_id"]})["activo"] is False
    assert client.post(path + "/editar", data={
        "nombre": "Operador Actualizado", "email": "nuevo@agrovic.demo",
        "rol": "operador", "activo": "on",
    }).status_code == 302
    assert database.usuarios.find_one({"_id": user["_id"]})["activo"] is True
    assert client.post(path + "/editar", data={"nombre": "Operador Actualizado", "email": "nuevo@agrovic.demo", "rol": "operador"}).status_code == 302
    assert client.post(path + "/eliminar").status_code == 302
    assert database.usuarios.find_one({"_id": user["_id"]}) is None


def test_crud_zona(client, database, runtime):
    assert login(client, runtime).status_code == 200
    assert client.post("/admin/zonas", data={
        "nombre": "Nueva Parcela", "cultivo": "Tomates", "ubicacion": "Sector C",
    }).status_code == 302
    zone = database.zonas_cultivo.find_one({"nombre": "Nueva Parcela"})
    assert zone and zone["activa"]
    assert b"Nueva Parcela" in client.get("/admin").data
    path = f"/admin/zonas/{zone['_id']}"
    assert client.post(path + "/editar", data={
        "nombre": "Parcela Modificada", "cultivo": "Lechugas",
        "ubicacion": "Sector D", "activa": "on",
    }).status_code == 302
    assert database.zonas_cultivo.find_one({"_id": zone["_id"]})["cultivo"] == "Lechugas"
    assert client.post(path + "/eliminar").status_code == 409
    assert database.zonas_cultivo.find_one({"_id": zone["_id"]})["activa"] is True
    assert client.post(path + "/editar", data={"nombre": "Parcela Modificada", "cultivo": "Lechugas", "ubicacion": "Sector D"}).status_code == 302
    assert database.zonas_cultivo.find_one({"_id": zone["_id"]})["activa"] is False
    assert client.post(path + "/editar", data={
        "nombre": "Parcela Modificada", "cultivo": "Lechugas",
        "ubicacion": "Sector D", "activa": "on",
    }).status_code == 302
    assert database.zonas_cultivo.find_one({"_id": zone["_id"]})["activa"] is True
    assert client.post(path + "/editar", data={"nombre": "Parcela Modificada", "cultivo": "Lechugas", "ubicacion": "Sector D"}).status_code == 302
    assert client.post(path + "/eliminar").status_code == 302
    assert database.zonas_cultivo.find_one({"_id": zone["_id"]}) is None


def test_crud_dispositivo(client, database, runtime):
    assert login(client, runtime).status_code == 200
    response = client.post("/admin/dispositivos", data={
        "nombre": "Nuevo ESP32", "modelo": "ESP32-WROOM",
        "zona_id": str(IDS["zone_1"]), "intervalo_segundos": "180",
    })
    assert response.status_code == 201
    assert b"Token de provisi" in response.data
    device = database.dispositivos.find_one({"nombre": "Nuevo ESP32"})
    assert device and device["activo"]
    assert len(device["token_hash"]) == 64
    assert b"Nuevo ESP32" in client.get("/admin").data
    path = f"/admin/dispositivos/{device['_id']}"
    assert client.post(path + "/editar", data={
        "nombre": "ESP32 Modificado", "modelo": "ESP32-S3",
        "zona_id": str(IDS["zone_2"]), "intervalo_segundos": "240", "activo": "on",
    }).status_code == 302
    updated = database.dispositivos.find_one({"_id": device["_id"]})
    assert updated["nombre"] == "ESP32 Modificado"
    assert updated["zona_id"] == IDS["zone_2"]
    assert client.post(path + "/eliminar").status_code == 409
    assert database.dispositivos.find_one({"_id": device["_id"]})["activo"] is True
    assert client.post(path + "/editar", data={"nombre": "ESP32 Modificado", "modelo": "ESP32-S3", "zona_id": str(IDS["zone_2"]), "intervalo_segundos": "240"}).status_code == 302
    assert database.dispositivos.find_one({"_id": device["_id"]})["activo"] is False
    assert client.post(path + "/editar", data={
        "nombre": "ESP32 Modificado", "modelo": "ESP32-S3",
        "zona_id": str(IDS["zone_2"]), "intervalo_segundos": "240", "activo": "on",
    }).status_code == 302
    assert database.dispositivos.find_one({"_id": device["_id"]})["estado"] == "pendiente"
    assert client.post(path + "/editar", data={"nombre": "ESP32 Modificado", "modelo": "ESP32-S3", "zona_id": str(IDS["zone_2"]), "intervalo_segundos": "240"}).status_code == 302
    assert client.post(path + "/eliminar").status_code == 302
    assert database.dispositivos.find_one({"_id": device["_id"]}) is None


def test_crud_permisos_y_bajas_seguras(client, database, runtime):
    assert login(client, runtime, "operator").status_code == 200
    for path in (
        f"/admin/usuarios/{IDS['admin']}/eliminar",
        f"/admin/zonas/{IDS['zone_1']}/eliminar",
        f"/admin/dispositivos/{IDS['device_1']}/eliminar",
        "/admin/dispositivos",
    ):
        assert client.post(path, data={}).status_code == 403
    assert login(client, runtime).status_code == 200
    assert client.post(f"/admin/usuarios/{IDS['admin']}/eliminar").status_code == 409
    assert database.usuarios.find_one({"_id": IDS["admin"]})["activo"]
    database.eventos_riego.insert_one({
        "_id": ObjectId(), "zona_id": IDS["zone_1"],
        "usuario_id": IDS["operator"], "tipo": "manual",
        "fuente": "principal", "estado": "activo",
        "volumen_l": 2.0, "iniciado_en": datetime.now(timezone.utc),
    })
    assert client.post(f"/admin/zonas/{IDS['zone_1']}/eliminar").status_code == 409
    assert database.zonas_cultivo.find_one({"_id": IDS["zone_1"]})["activa"]


def test_crud_baja_zona_conserva_lecturas(client, database, runtime):
    assert login(client, runtime).status_code == 200
    before = database.lecturas_sensor.count_documents({"meta.zona_id": IDS["zone_1"]})
    zone = database.zonas_cultivo.find_one({"_id": IDS["zone_1"]})
    assert client.post(f"/admin/zonas/{IDS['zone_1']}/editar", data={k: zone[k] for k in ("nombre", "cultivo", "ubicacion")}).status_code == 302
    assert client.post(f"/admin/zonas/{IDS['zone_1']}/eliminar").status_code == 302
    assert database.zonas_cultivo.find_one({"_id": IDS["zone_1"]}) is None
    assert database.reglas_riego.count_documents({"zona_id": IDS["zone_1"], "activa": True}) == 0
    assert database.fuentes_agua.count_documents({"zona_id": IDS["zone_1"], "activa": True}) == 0
    assert database.dispositivos.count_documents({"zona_id": IDS["zone_1"], "activo": True}) == 0
    assert database.lecturas_sensor.count_documents({"meta.zona_id": IDS["zone_1"]}) == before


def test_crud_validacion(client, database, runtime):
    assert login(client, runtime).status_code == 200
    assert client.post("/admin/dispositivos", data={
        "nombre": "X", "modelo": "X", "zona_id": str(IDS["zone_1"]), "intervalo_segundos": "10",
    }).status_code == 400
    assert client.post(f"/admin/zonas/{IDS['zone_1']}/editar", data={
        "nombre": "A", "cultivo": "B", "ubicacion": "C", "activa": "on",
    }).status_code == 400
    assert client.post("/admin/usuarios/id-invalido/eliminar").status_code == 404
    page = client.get("/admin")
    assert page.status_code == 200
    assert b"Gestionar usuarios" in page.data
    assert b"Gestionar zonas" in page.data
    assert b"Gestionar dispositivos" in page.data


def test_crud_regla(client, database, runtime):
    assert login(client, runtime).status_code == 200
    rule = database.reglas_riego.find_one({"zona_id": IDS["zone_1"], "activa": True})
    fields = ("humedad_inicio_pct", "humedad_detencion_pct", "nivel_recuperada_min_pct",
              "turbidez_max_ntu", "conductividad_max_us_cm", "duracion_max_min",
              "prioridad_fuente", "horario_inicio")
    data = {key: str(rule[key]) for key in fields}
    path = f"/admin/reglas/{rule['_id']}"
    assert client.post(path + "/eliminar").status_code == 409
    assert client.post(path + "/editar", data=data).status_code == 302
    assert database.reglas_riego.find_one({"_id": rule["_id"]})["activa"] is False
    assert client.post(path + "/editar", data={**data, "activa": "on", "humedad_inicio_pct": "34"}).status_code == 302
    updated = database.reglas_riego.find_one({"zona_id": IDS["zone_1"], "activa": True})
    assert updated["version"] > rule["version"]
    assert updated["humedad_inicio_pct"] == 34
    assert client.post(path + "/eliminar").status_code == 302
    assert database.reglas_riego.find_one({"_id": rule["_id"]}) is None
    assert database.reglas_riego.find_one({"_id": updated["_id"]})["activa"] is True


def test_eliminar_dispositivo_con_historial(client, database, runtime):
    assert login(client, runtime).status_code == 200
    oid = IDS["device_1"]
    device = database.dispositivos.find_one({"_id": oid})
    before = database.lecturas_sensor.count_documents({"meta.dispositivo_id": oid})
    assert before > 0
    data = {key: str(device[key]) for key in ("nombre", "modelo", "zona_id", "intervalo_segundos")}
    path = f"/admin/dispositivos/{oid}"
    assert client.post(path + "/editar", data=data).status_code == 302
    assert client.post(path + "/eliminar").status_code == 302
    assert database.dispositivos.find_one({"_id": oid}) is None
    assert database.lecturas_sensor.count_documents({"meta.dispositivo_id": oid}) == before


def test_deshabilitar_y_eliminar_zona_con_riego_activo(client, database, runtime):
    assert login(client, runtime).status_code == 200
    oid = IDS["zone_1"]
    zone = database.zonas_cultivo.find_one({"_id": oid})
    event_id = database.eventos_riego.insert_one({
        "zona_id": oid, "usuario_id": IDS["operator"], "tipo": "manual",
        "fuente": "principal", "estado": "activo", "volumen_l": 2.0,
        "iniciado_en": datetime.now(timezone.utc),
    }).inserted_id
    path = f"/admin/zonas/{oid}"
    assert client.post(path + "/eliminar").status_code == 409
    assert client.post(path + "/editar", data={
        k: zone[k] for k in ("nombre", "cultivo", "ubicacion")
    }).status_code == 302
    event = database.eventos_riego.find_one({"_id": event_id})
    assert event["estado"] == "detenido_seguridad"
    assert event["finalizado_en"]
    assert client.post(path + "/eliminar").status_code == 302
    assert database.zonas_cultivo.find_one({"_id": oid}) is None
    assert database.eventos_riego.find_one({"_id": event_id})


def test_deshabilitar_y_eliminar_regla_con_riego_activo(client, database, runtime):
    assert login(client, runtime).status_code == 200
    zone_id = IDS["zone_1"]
    rule = database.reglas_riego.find_one({"zona_id": zone_id, "activa": True})
    event_id = database.eventos_riego.insert_one({
        "zona_id": zone_id, "regla_id": rule["_id"], "usuario_id": IDS["operator"],
        "tipo": "manual", "fuente": "principal", "estado": "activo",
        "volumen_l": 2.0, "iniciado_en": datetime.now(timezone.utc),
    }).inserted_id
    fields = ("humedad_inicio_pct", "humedad_detencion_pct", "nivel_recuperada_min_pct",
              "turbidez_max_ntu", "conductividad_max_us_cm", "duracion_max_min",
              "prioridad_fuente", "horario_inicio")
    path = f"/admin/reglas/{rule['_id']}"
    assert client.post(path + "/eliminar").status_code == 409
    assert client.post(path + "/editar", data={key: str(rule[key]) for key in fields}).status_code == 302
    assert database.eventos_riego.find_one({"_id": event_id})["estado"] == "detenido_seguridad"
    assert client.post(path + "/eliminar").status_code == 302
    assert database.reglas_riego.find_one({"_id": rule["_id"]}) is None
    assert database.eventos_riego.find_one({"_id": event_id})


def test_versionar_regla_con_riego_activo(client, database, runtime):
    assert login(client, runtime).status_code == 200
    zone_id = IDS["zone_1"]
    previous = database.reglas_riego.find_one({"zona_id": zone_id, "activa": True})
    event_id = database.eventos_riego.insert_one({
        "zona_id": zone_id, "usuario_id": IDS["operator"], "tipo": "manual",
        "fuente": "principal", "estado": "activo", "volumen_l": 2.0,
        "iniciado_en": datetime.now(timezone.utc),
    }).inserted_id
    data = {
        "zona_id": str(zone_id), "humedad_inicio_pct": "34",
        "humedad_detencion_pct": "46", "nivel_recuperada_min_pct": "15",
        "turbidez_max_ntu": "5", "conductividad_max_us_cm": "1200",
        "duracion_max_min": "12", "prioridad_fuente": "recuperada",
        "horario_inicio": "06:00",
    }
    invalid = client.post("/admin/reglas", data={**data, "humedad_inicio_pct": "99"})
    assert invalid.status_code == 400
    assert b"Gestionar reglas" in invalid.data
    assert database.eventos_riego.find_one({"_id": event_id})["estado"] == "activo"
    response = client.post("/admin/reglas", data=data, follow_redirects=True)
    assert response.status_code == 200
    assert b"Gestionar reglas" in response.data
    assert database.eventos_riego.find_one({"_id": event_id})["estado"] == "detenido_seguridad"
    assert database.reglas_riego.find_one({"_id": previous["_id"]})["activa"] is False
    updated = database.reglas_riego.find_one({"zona_id": zone_id, "activa": True})
    assert updated["version"] > previous["version"]
    assert updated["humedad_inicio_pct"] == 34
    assert database.reglas_riego.count_documents({"zona_id": zone_id, "activa": True}) == 1


def test_control_manual_web_redireccion_y_conflicto(client, database, runtime):
    assert login(client, runtime).status_code == 200
    zone_id = IDS["zone_1"]
    database.eventos_riego.update_many({"zona_id": zone_id, "estado": "activo"},
                                     {"$set": {"estado": "completado", "finalizado_en": datetime.now(timezone.utc)}})
    data = {"zona_id": str(zone_id), "accion": "iniciar", "fuente": "principal",
            "duracion_min": "5", "volumen_l": "12", "motivo": "Prueba de control manual"}
    response = client.post("/riego/manual", data=data)
    assert response.status_code == 303
    assert response.headers["Location"] == "/"
    conflict = client.post("/riego/manual", data=data, follow_redirects=True)
    assert conflict.status_code == 200
    assert b"ya tiene un riego activo" in conflict.data
    assert b"Control manual" in conflict.data
    stopped = client.post("/riego/manual", data={**data, "accion": "detener"}, follow_redirects=True)
    assert stopped.status_code == 200
    assert b"Riego simulado detenido correctamente" in stopped.data
    assert database.eventos_riego.count_documents({"zona_id": zone_id, "estado": "activo"}) == 0
    database.reglas_riego.update_many({"zona_id": zone_id}, {"$set": {"activa": False}})
    rejected = client.post("/riego/manual", data=data, follow_redirects=True)
    assert rejected.status_code == 200
    assert b"Activa una regla de riego" in rejected.data
    assert database.eventos_riego.count_documents({"zona_id": zone_id, "estado": "activo"}) == 0


def test_alertas_demostracion(client, database, runtime):
    assert login(client, runtime, "operator").status_code == 200
    assert client.post("/alertas/demostracion").status_code == 403
    assert login(client, runtime).status_code == 200
    assert client.post("/alertas/demostracion").status_code == 303
    assert database.alertas.count_documents({"simulada": True, "estado": "activa"}) == 2
    assert client.post("/alertas/demostracion").status_code == 303
    assert database.alertas.count_documents({"simulada": True, "estado": "activa"}) == 2
    alert = database.alertas.find_one({"simulada": True})
    path = f"/alertas/{alert['_id']}"
    assert client.post(path, data={"accion": "confirmar"}).status_code == 302
    assert database.alertas.find_one({"_id": alert["_id"]})["estado"] == "confirmada"
    assert client.post(path, data={"accion": "cerrar"}).status_code == 302
    assert database.alertas.find_one({"_id": alert["_id"]})["estado"] == "cerrada"
    assert client.post(path, data={"accion": "reactivar"}).status_code == 303
    assert database.alertas.find_one({"_id": alert["_id"]})["estado"] == "activa"
    assert client.get("/alertas").status_code == 200

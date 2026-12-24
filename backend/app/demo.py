"""Carga datos FICTICIOS para la demostración: usuarios, contratos, precios, paquetes, existencias y cirugías.
Se niega a correr si la base ya tiene usuarios. Uso: SGA_DEMO_CLAVE=... python -m app.demo"""
import os, random, sys
from datetime import date, datetime, timedelta
from .bd import BD, pool
from .config import ZONA
from .seguridad import cargar_actor, cifrar_clave
from .servicios.equipos import ServicioEquipos

R = random.Random(27)
HOY = datetime.now(ZONA)
MARCAS = [("Marca Demo A", "RS-DEMO-0001"), ("Marca Demo B", "RS-DEMO-0002"), ("Marca Demo C", "RS-DEMO-0003")]
NOMBRES = "Ana Luis María Jorge Elena Raúl Sofía Pedro Carmen Iván Laura Diego Rosa Hugo Paula Óscar Julia Tomás Irene Saúl".split()
APELLIDOS = "Prueba Ejemplo Muestra Ficticio Demostración Ensayo Modelo Simulado".split()
DX = [("S06.5", "Hemorragia subdural traumática"), ("S06.4", "Hemorragia epidural"), ("G91.1", "Hidrocefalia obstructiva"), ("I67.1", "Aneurisma cerebral, sin ruptura"), ("C71.9", "Tumor maligno del encéfalo, no especificado"), ("D32.0", "Tumor benigno de las meninges cerebrales")]
PAQ = ["BROCAS INICIADORA DE 14MM. PROFUNDIDAD DE AL MENOS 3MM", "BROCAS DE CORTE LATERAL ADULTO", "PROTECTORES DE DURAMADRE QUE SE ADAPTE A LA BROCA DE CORTE LATERAL ADULTO", "POLVO HEMOSTÁTICO EN PRESENTACION DE", "ESPONJA HEMOSTÁTICA", "INJERTO REGENERADOR", "KIT DE ELECTROCIRUGÍA", "FRESAS CORTANTES DE 3MM",
       "BROCA INICIADORA PARA TREPANO", "FRESA CORTADORA DE CRANEOTOMO ESTÁNDAR", "HEMOSTÁTICO ABSORBIBLE", "SUSTITUTO DURAL O MEMBRANA DURAMADRE DE COLÁGENO O SINTÉTICA 7.5", "PLACA PARA ELECTROCAUTERIO", "NEUROESPONJAS"]


def main() -> None:
    clave = os.environ.get("SGA_DEMO_CLAVE") or sys.exit("Define SGA_DEMO_CLAVE con la contraseña para las cuentas de demostración")
    pool.open(wait=True)
    with pool.connection() as con:
        bd = BD(con)
        if bd.valor("SELECT count(*) FROM usuario"):
            print("La base ya tiene usuarios; no se cargó la demostración."); return
        h = cifrar_clave(clave)
        bd.ejecutar("UPDATE perfil SET exige_2fa = false")     # en la demostración nadie necesita teléfono
        slp = bd.valor("SELECT id FROM unidad WHERE clues = 'SPIMB002574'")
        def alta(u, n, p, unidad=None, partidas=()):
            i = bd.valor("INSERT INTO usuario (usuario, nombre, perfil, clave_hash, debe_cambiar_clave) VALUES (%s,%s,%s,%s,false) RETURNING id", u, n, p, h)
            if unidad: bd.ejecutar("INSERT INTO usuario_alcance VALUES (%s,%s,NULL)", i, unidad)
            for x in partidas: bd.ejecutar("INSERT INTO usuario_alcance VALUES (%s,NULL,%s)", i, x)
            return i
        todas = range(1, 6)
        alta("administrador", "Patricia Demo", "ADMIN_SISTEMA"); alta("compras", "Raquel Demo", "COMPRAS"); alta("facturacion", "Mario Demo", "FACTURACION"); alta("contrato", "Teresa Demo", "ADMIN_CONTRATO"); alta("auditor", "Rubén Demo", "AUDITOR")
        alta("coordinador", "Jorge Demo", "COORDINADOR", partidas=todas); alta("almacen", "Luisa Demo", "ALMACEN", partidas=todas); alta("biomedico", "Andrés Demo", "BIOMEDICO", partidas=todas)
        alta("medico", "Dra. Elena Demo", "MEDICO", slp); alta("tecnico", "Iván Demo", "TECNICO", slp); alta("supervisor", "Carla Demo", "SUPERVISOR", slp); alta("direccion", "Dr. Óscar Demo", "DIRECCION", slp)
        actor = lambda u: cargar_actor(bd, bd.valor("SELECT id FROM usuario WHERE usuario = %s", u))
        inicio = date(HOY.year if HOY.month > 6 else HOY.year - 1, 7, 1)
        for p, monto in ((1, 9_500_000), (2, 8_200_000), (3, 14_000_000), (4, 2_600_000), (5, 3_300_000)):
            bd.ejecutar("INSERT INTO contrato (numero, partida_id, fecha_inicio, fecha_fin, monto_minimo, monto_maximo) VALUES (%s,%s,%s,%s,%s,%s)", f"DEMO-P{p}-001", p, inicio, date(inicio.year + 1, 12, 31), monto * 4 // 10, monto)
        for b in bd.todos("SELECT id, tipo FROM bien ORDER BY id"):
            bd.ejecutar("UPDATE bien SET precio_unitario = %s WHERE id = %s", R.randrange(*{"INSUMO": (450, 6200, 50), "SET": (3800, 9500, 100), "EQUIPO": (9000, 24000, 500)}[b["tipo"]]), b["id"])
        paq = {}
        for p in todas:
            ids = [f["id"] for x in PAQ for f in bd.todos("SELECT id FROM bien WHERE partida_id = %s AND tipo = 'INSUMO' AND descripcion LIKE %s ORDER BY renglon LIMIT 1", p, x + "%")]
            paq[p] = list(dict.fromkeys(ids))[:7]
        for pr in bd.todos("SELECT id, partida_id, nombre FROM procedimiento"):
            sel = paq[pr["partida_id"]][:R.choice([5, 6, 7])]
            for i in sel: bd.ejecutar("INSERT INTO paquete_bien VALUES (%s,%s,%s)", pr["id"], i, R.choice([1, 1, 2]))
            s = bd.valor("SELECT id FROM bien WHERE partida_id = %s AND tipo = 'SET' AND nombre ILIKE %s LIMIT 1", pr["partida_id"], "%toracolumbares" if "Columna" in pr["nombre"] else "%neurocirugía")
            if s: bd.ejecutar("INSERT INTO paquete_bien VALUES (%s,%s,1)", pr["id"], s)
            if "con neuronavegación" in pr["nombre"]: bd.ejecutar("INSERT INTO paquete_bien SELECT %s, id, 1 FROM bien WHERE partida_id = 5 AND nombre = 'Neuronavegador'", pr["id"])
        # Personal temporal por unidad para generar la historia; se desactiva al final.
        unidades = bd.todos("SELECT id, partida_id FROM unidad ORDER BY id"); temp = {}
        for u in unidades:
            temp[u["id"]] = [cargar_actor(bd, alta(f"{k}.u{u['id']:02}", f"{t} {R.choice(NOMBRES)} {R.choice(APELLIDOS)}", pf, u["id"])) for k, t, pf in (("med", "Dr.", "MEDICO"), ("tec", "Téc.", "TECNICO"), ("sup", "Lic.", "SUPERVISOR"))]
        coord, compras, alm, fact, bio = (actor(x) for x in ("coordinador", "compras", "almacen", "facturacion", "biomedico"))
        for u in unidades:
            med, tec, sup = temp[u["id"]]; S = lambda a: ServicioEquipos(bd, a); grande = u["id"] == slp
            for i, b in enumerate(paq[u["partida_id"]]): bd.ejecutar("INSERT INTO stock_parametro VALUES (%s,%s,%s,%s,%s)", u["id"], b, 8, 60, 2)
            q = S(tec).crear_requisicion(u["id"], [{"bien_id": b, "cantidad": 46 if grande else 24} for b in paq[u["partida_id"]]], False, "Dotación inicial")
            S(coord).resolver_requisicion(q["id"], True, {}, None)
            lotes = [{"bien_id": b, "cantidad": n, "lote": f"D{R.randrange(1000, 9999)}{'AB'[k]}", "marca": MARCAS[(i + k) % 3][0], "modelo": f"MD-{i + 1:02}", "registro_sanitario": MARCAS[(i + k) % 3][1], "caducidad": HOY.date() + timedelta(days=R.randrange(420, 900)), "costo_unitario": 100}
                     for i, b in enumerate(paq[u["partida_id"]]) for k, n in enumerate((26, 20) if grande else (14, 10))]
            c = S(compras).registrar_compra(q["id"], "Proveedor Demostración, S.A. de C.V.", lotes)
            S(alm).recibir_compra(c["id"], [{"lote_id": l["id"], "recibida": l["cantidad"], "motivo": None} for l in bd.todos("SELECT id, cantidad FROM lote WHERE compra_id = %s", c["id"])])
            procs = bd.todos("SELECT p.id FROM procedimiento p JOIN procedimiento_unidad pu ON pu.procedimiento_id = p.id AND pu.unidad_id = %s AND estimado_anual > 0 ORDER BY estimado_anual DESC LIMIT 8", u["id"])
            for n in range(22 if grande else R.choice([5, 6, 7, 8])):
                cuando = datetime(inicio.year, 7, 1, 8, tzinfo=ZONA) + timedelta(days=R.randrange(0, max(20, (HOY.date() - inicio).days - 3)), hours=R.randrange(0, 9))
                pac = S(med).registrar_paciente({"unidad_id": u["id"], "expediente": f"DEMO-{u['id']:02}-{n + 1:03}", "curp": None, "nombre": R.choice(NOMBRES), "apellido_paterno": R.choice(APELLIDOS), "apellido_materno": R.choice(APELLIDOS), "fecha_nacimiento": date(R.randrange(1945, 2022), R.randrange(1, 13), R.randrange(1, 28)), "sexo": R.choice("FM")})
                pr = R.choice(procs)["id"]; dx = R.choice(DX)
                s = S(med).crear({"tipo": "URGENCIA", "unidad_id": u["id"], "paciente_id": pac["id"], "procedimiento_id": pr, "diagnostico_clave": dx[0], "diagnostico": dx[1], "primera_vez": R.random() < .8, "fecha_cirugia": cuando, "sala": f"Quirófano {R.randrange(1, 4)}"},
                                 [dict(x) for x in bd.todos("SELECT bien_id, cantidad FROM paquete_bien WHERE procedimiento_id = %s", pr)])
                for e in bd.todos("SELECT bien_id FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id WHERE solicitud_id = %s AND requiere_autorizacion", s["id"]): S(sup).autorizar_equipo(s["id"], e["bien_id"])
                S(tec).acusar(s["id"]); S(tec).surtir(s["id"], [x["codigo"] for x in bd.todos("SELECT codigo FROM pieza WHERE solicitud_id = %s", s["id"])] or []); S(tec).iniciar(s["id"]); S(tec).terminar(s["id"])
                cods = [x["codigo"] for x in bd.todos("SELECT codigo FROM pieza WHERE solicitud_id = %s AND estado = 'EN_SALA'", s["id"])]
                dev = set(R.sample(cods, min(len(cods) - 1, R.choice([0, 0, 1, 2])))) if len(cods) > 1 else set()
                r = S(tec).conciliar(s["id"], [{"codigo": x, "destino": "DEVUELTA" if x in dev else "USADA"} for x in cods], [{"bien_id": e["bien_id"], "usado": True} for e in bd.todos("SELECT sb.bien_id FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id WHERE solicitud_id = %s AND b.tipo <> 'INSUMO'", s["id"])])
                if dev: S(alm).confirmar_devolucion(sorted(dev), u["id"])
                ced = S(tec).generar_cedula(s["id"])
                if cuando.date() < HOY.date().replace(day=1):       # lo de meses anteriores ya está firmado, validado y facturado
                    bd.ejecutar("UPDATE cedula SET estado = 'VALIDADA', valido = %s, validada_en = now() WHERE id = %s", sup.id, ced["id"])
            for f in bd.todos("SELECT DISTINCT extract(year FROM s.fecha_cirugia)::int a, extract(month FROM s.fecha_cirugia)::int m FROM cedula c JOIN solicitud s ON s.id = c.solicitud_id WHERE s.unidad_id = %s AND c.estado = 'VALIDADA' AND s.fecha_cirugia < date_trunc('month', now()) - interval '1 month'", u["id"]):
                S(fact).corte_mensual(u["id"], f["a"], f["m"], None)
        bd.ejecutar("UPDATE solicitud SET tipo = 'PROGRAMADA' WHERE mod(id, 4) <> 0")
        # Topes de piezas FICTICIOS para mostrar la función: el Anexo 1.4 pide «las necesarias» en todos los insumos
        for b, n in ((paq[5][0], 120), (paq[5][5], 90)): bd.ejecutar("UPDATE bien SET maximo_contrato = %s WHERE id = %s", n, b)
        # Equipos de la unidad de demostración, instalados
        for i, e in enumerate(bd.todos("SELECT id, nombre, tipo FROM equipo WHERE unidad_id = %s ORDER BY id", slp)):
            ServicioEquipos(bd, bio).actualizar(e["id"], {"marca": MARCAS[i % 3][0], "modelo": f"EQ-{100 + i}", "serie": f"DEMO-{7000 + i}", "anio_fabricacion": HOY.year - 1, "registro_sanitario": MARCAS[i % 3][1], "accesorios": None, "ubicacion": "Quirófano 1" if e["tipo"] == "FIJO" else "Almacén", "fecha_instalacion": inicio, "estado": "OPERATIVO"})
            if e["tipo"] != "SET": ServicioEquipos(bd, bio).programar(e["id"], [HOY.date() + timedelta(days=5 + 9 * i + 90 * k) for k in range(3)], "Rutina del fabricante")
        # Situaciones abiertas para mostrar el flujo en la unidad de demostración
        med, tec, sup = actor("medico"), actor("tecnico"), actor("supervisor"); S = lambda a: ServicioEquipos(bd, a)
        def pac(n, a, b, sx, nac): return S(med).registrar_paciente({"unidad_id": slp, "expediente": f"DEMO-{n}", "curp": None, "nombre": a, "apellido_paterno": b, "apellido_materno": "Ejemplo", "fecha_nacimiento": nac, "sexo": sx})["id"]
        proc = lambda c: bd.valor("SELECT id FROM procedimiento WHERE clave = %s", c)
        def sol(p, clave, dx, dias, tipo="PROGRAMADA", extra=(), sala="Quirófano 1"):
            bs = {x["bien_id"]: x["cantidad"] for x in bd.todos("SELECT bien_id, cantidad FROM paquete_bien WHERE procedimiento_id = %s", proc(clave))}; bs.update(dict(extra))
            f = (HOY + timedelta(days=dias)).replace(hour=8, minute=30, second=0, microsecond=0)
            return S(med).crear({"tipo": tipo, "unidad_id": slp, "paciente_id": p, "procedimiento_id": proc(clave), "diagnostico_clave": dx[0], "diagnostico": dx[1], "primera_vez": True, "fecha_cirugia": f, "sala": sala}, [{"bien_id": k, "cantidad": v} for k, v in bs.items()])
        sol(pac("A1", "Marisol", "Prueba", "F", date(1978, 4, 12)), "SLP-P01", DX[4], 3)                     # espera autorización del neuronavegador
        s2 = sol(pac("A2", "Ernesto", "Muestra", "M", date(1961, 9, 3)), "SLP-P11", DX[0], 2); S(tec).acusar(s2["id"])
        s3 = sol(pac("A3", "Beatriz", "Ensayo", "F", date(1990, 1, 25)), "SLP-P04", DX[2], 0, "URGENCIA", sala="Quirófano 2"); S(tec).acusar(s3["id"]); S(tec).surtir(s3["id"], [x["codigo"] for x in bd.todos("SELECT codigo FROM pieza WHERE solicitud_id = %s", s3["id"])]); S(tec).iniciar(s3["id"])
        s4 = sol(pac("A4", "Gerardo", "Modelo", "M", date(1984, 11, 8)), "SLP-P10", DX[5], -1, "URGENCIA"); S(tec).acusar(s4["id"]); cs = [x["codigo"] for x in bd.todos("SELECT codigo FROM pieza WHERE solicitud_id = %s", s4["id"])]; S(tec).surtir(s4["id"], cs); S(tec).iniciar(s4["id"]); S(tec).terminar(s4["id"])
        S(tec).conciliar(s4["id"], [{"codigo": x, "destino": "DEVUELTA" if i < 2 else "USADA"} for i, x in enumerate(cs)], [{"bien_id": e["bien_id"], "usado": True} for e in bd.todos("SELECT sb.bien_id FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id WHERE solicitud_id = %s AND b.tipo <> 'INSUMO'", s4["id"])])
        sol(pac("A5", "Lucía", "Simulado", "F", date(2015, 6, 30)), "SLP-P19", DX[1], 5, extra=[(paq[5][0], 60)])   # sin existencias
        S(tec).crear_requisicion(slp, [{"bien_id": paq[5][0], "cantidad": 20}, {"bien_id": paq[5][3], "cantidad": 15}], True, "Reponer mínimos para la semana")
        q = S(tec).crear_requisicion(slp, [{"bien_id": paq[5][1], "cantidad": 10}], False, None); S(coord).resolver_requisicion(q["id"], True, {}, None)
        S(tec).abrir_ticket(slp, "EQUIPO", bd.valor("SELECT id FROM equipo WHERE unidad_id = %s AND tipo = 'FIJO' ORDER BY id LIMIT 1", slp), "El craneotomo se detiene a media velocidad y marca error de motor")
        S(med).pedir_tecnico(slp, HOY + timedelta(days=1), "Cirugía de urgencia en turno nocturno")
        S(tec).registrar_incidencia(slp, "EQUIPO", "Craneotomo con paros intermitentes; se levantó reporte a mesa de ayuda")
        ex = bd.todos("SELECT bien_id, disponible + reservada n FROM v_existencia WHERE unidad_id = %s", slp); S(tec).revisar_inventario(slp, [{"bien_id": e["bien_id"], "contado": e["n"]} for e in ex], None)
        bd.ejecutar("UPDATE usuario SET activo = false WHERE usuario ~ '^(med|tec|sup)\\.u[0-9]+$'")
    pool.close(); print("Demostración lista. Usuarios: administrador, coordinador, compras, almacen, tecnico, medico, supervisor, direccion, contrato, facturacion, biomedico, auditor")


if __name__ == "__main__":
    main()

"""RFID UHF: lecturas en vivo y conteo de inventario. La antena solo informa; nada se mueve sin que una persona confirme."""
from ..bd import BD, ErrorNegocio
from .equipos import ServicioEquipos

PIEZA = """SELECT p.id, p.codigo, p.epc, p.estado, p.caducidad, p.unidad_id, p.bien_id, u.nombre unidad, b.clave, b.nombre, l.lote, p.solicitud_id, s.folio solicitud
           FROM pieza p JOIN unidad u ON u.id = p.unidad_id JOIN bien b ON b.id = p.bien_id JOIN lote l ON l.id = p.lote_id LEFT JOIN solicitud s ON s.id = p.solicitud_id"""
EN_ALMACEN = ("DISPONIBLE", "RESERVADA")


def registrar_lecturas(bd: BD, llave_hash: str, epcs: list[str]) -> dict:
    """La llama el lector con su llave, sin sesión. Una lista vacía sirve para avisar que sigue conectado."""
    l = bd.uno("UPDATE lector SET ultima_lectura = now() WHERE llave_hash = %s AND activo RETURNING id", llave_hash)
    if not l:
        raise ErrorNegocio("Lector no autorizado", 401)
    unicos = sorted(set(epcs))
    if unicos:
        bd.muchos("INSERT INTO lectura_rfid (lector_id, epc) VALUES (%s,%s) ON CONFLICT (lector_id, epc) DO UPDATE SET ultima = now(), veces = lectura_rfid.veces + 1", [(l["id"], e) for e in unicos])
    bd.ejecutar("DELETE FROM lectura_rfid WHERE lector_id = %s AND ultima < now() - interval '7 days'", l["id"])
    return {"recibidas": len(unicos)}


class ServicioRfid(ServicioEquipos):
    # ── En vivo ──
    def en_vivo(self, unidad_id: int, segundos: int, lector_id: int | None) -> dict:
        self.actor.exigir("almacen.ver"); self.actor.exigir_unidad(unidad_id)
        antenas = self.bd.todos("""SELECT id, nombre, ultima_lectura, coalesce(ultima_lectura > now() - interval '2 minutes', false) en_linea
                                   FROM lector WHERE unidad_id = %s AND activo ORDER BY id""", unidad_id)
        leidas = {r["epc"]: r for r in self.bd.todos("""SELECT r.epc, max(r.ultima) ultima, min(l.nombre) antena FROM lectura_rfid r JOIN lector l ON l.id = r.lector_id
            WHERE l.unidad_id = %s AND l.activo AND (%s::int IS NULL OR l.id = %s) AND r.ultima > now() - make_interval(secs => %s) GROUP BY r.epc""", unidad_id, lector_id, lector_id, segundos)}
        piezas = [{**self._visible(p, unidad_id), "leido_en": leidas[p["epc"]]["ultima"], "antena": leidas[p["epc"]]["antena"]} for p in self.bd.todos(PIEZA + " WHERE p.epc = ANY(%s) ORDER BY b.nombre, p.codigo", list(leidas))]
        return {"antenas": antenas, "piezas": piezas, "desconocidas": len(leidas) - len(piezas)}

    def _visible(self, p: dict, unidad_id: int) -> dict:
        """De una pieza de otra unidad fuera del alcance no se muestra la cirugía."""
        if p["unidad_id"] != unidad_id and p["unidad_id"] not in self.actor.unidades:
            p = {**p, "solicitud_id": None, "solicitud": None}
        return p

    # ── Conteo ──
    def _contar(self, unidad_id: int) -> None:
        self.actor.exigir("inventario.revisar", "almacen.devolucion"); self.actor.exigir_unidad(unidad_id)

    def _abierto(self, id_: int) -> dict:
        c = self.bd.exigir("SELECT * FROM conteo_rfid WHERE id = %s FOR UPDATE", id_, que="Conteo")
        self._contar(c["unidad_id"])
        if c["estado"] != "ABIERTO":
            raise ErrorNegocio("Este conteo ya terminó")
        return c

    def abrir_conteo(self, unidad_id: int, lector_id: int | None) -> dict:
        self._contar(unidad_id)
        if lector_id and not self.bd.uno("SELECT 1 FROM lector WHERE id = %s AND unidad_id = %s AND activo", lector_id, unidad_id):
            raise ErrorNegocio("Esa antena no es de esta unidad o está desactivada", 422)
        self.bd.ejecutar("SELECT id FROM unidad WHERE id = %s FOR UPDATE", unidad_id)
        if f := self.bd.valor("SELECT folio FROM conteo_rfid WHERE unidad_id = %s AND estado = 'ABIERTO'", unidad_id):
            raise ErrorNegocio(f"Ya hay un conteo abierto en esta unidad: {f}")
        c = self.bd.uno("INSERT INTO conteo_rfid (folio, unidad_id, lector_id, abrio) VALUES (%s,%s,%s,%s) RETURNING id, folio", self.bd.folio("CON"), unidad_id, lector_id, self.actor.id)
        self.actor.auditar(self.bd, "Inició conteo RFID", "conteo_rfid", c["id"], c["folio"], unidad_id)
        return c

    def marcar(self, id_: int, codigos: list[str]) -> None:
        """Piezas que la antena no alcanza a leer, confirmadas con el QR."""
        c = self._abierto(id_)
        for x in codigos:
            p = self.buscar_codigo(x, c["unidad_id"])
            self.bd.ejecutar("INSERT INTO conteo_rfid_pieza (conteo_id, epc, pieza_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", id_, p["epc"], p["id"])

    def _comparar(self, c: dict) -> list[dict]:
        """Cruza lo leído desde que empezó el conteo contra lo que el sistema dice que hay en el almacén."""
        leidos = {r["epc"] for r in self.bd.todos("""SELECT r.epc FROM lectura_rfid r JOIN lector l ON l.id = r.lector_id WHERE l.unidad_id = %s AND l.activo AND (%s::int IS NULL OR l.id = %s) AND r.ultima >= %s
            UNION SELECT epc FROM conteo_rfid_pieza WHERE conteo_id = %s""", c["unidad_id"], c["lector_id"], c["lector_id"], c["iniciado_en"], c["id"])}
        filas = self.bd.todos(PIEZA + " WHERE (p.unidad_id = %s AND p.estado = ANY(%s)) OR p.epc = ANY(%s) ORDER BY b.nombre, p.codigo", c["unidad_id"], list(EN_ALMACEN), list(leidos))
        for p in filas:
            toca = p["unidad_id"] == c["unidad_id"] and p["estado"] in EN_ALMACEN
            p["resultado"] = ("ENCONTRADA" if p["epc"] in leidos else "FALTANTE") if toca else "FUERA_DE_LUGAR"
        conocidos = {p["epc"] for p in filas}
        return filas + [{"id": None, "epc": e, "estado": None, "resultado": "DESCONOCIDA"} for e in sorted(leidos - conocidos)]

    def conteo(self, id_: int) -> dict:
        self.actor.exigir("almacen.ver")
        c = self.bd.exigir("""SELECT c.*, u.nombre unidad, a.nombre abrio_nombre, z.nombre cerro_nombre, l.nombre antena FROM conteo_rfid c JOIN unidad u ON u.id = c.unidad_id JOIN usuario a ON a.id = c.abrio
                              LEFT JOIN usuario z ON z.id = c.cerro LEFT JOIN lector l ON l.id = c.lector_id WHERE c.id = %s""", id_, que="Conteo")
        self.actor.exigir_unidad(c["unidad_id"])
        if c["estado"] == "ABIERTO":
            filas = self._comparar(c)
        else:                                                    # el estado que tenía cada pieza al cerrar, no el de hoy
            g = {x["epc"]: x for x in self.bd.todos("SELECT epc, resultado, estado_pieza FROM conteo_rfid_pieza WHERE conteo_id = %s AND resultado IS NOT NULL", id_)}
            filas = [{**p, "estado": g[p["epc"]]["estado_pieza"], "resultado": g[p["epc"]]["resultado"]} for p in self.bd.todos(PIEZA + " WHERE p.epc = ANY(%s) ORDER BY b.nombre, p.codigo", list(g))]
            filas += [{"epc": e, "resultado": "DESCONOCIDA"} for e, x in g.items() if x["resultado"] == "DESCONOCIDA"]
        por_bien: dict[int, dict] = {}
        dia = (c["cerrado_en"] or self.bd.valor("SELECT now()")).date()
        for p in filas:
            if p["resultado"] in ("ENCONTRADA", "FALTANTE"):
                b = por_bien.setdefault(p["bien_id"], {"bien_id": p["bien_id"], "clave": p["clave"], "nombre": p["nombre"], "esperadas": 0, "encontradas": 0, "vigentes": 0})
                b["esperadas"] += 1
                if p["resultado"] == "ENCONTRADA":
                    b["encontradas"] += 1
                    b["vigentes"] += p["estado"] == "RESERVADA" or p["caducidad"] is None or p["caducidad"] > dia
        de = lambda r: [self._visible(p, c["unidad_id"]) for p in filas if p["resultado"] == r]
        return {**c, "esperadas": sum(b["esperadas"] for b in por_bien.values()), "encontradas": sum(b["encontradas"] for b in por_bien.values()), "por_bien": list(por_bien.values()),
                "faltantes": de("FALTANTE"), "fuera_de_lugar": de("FUERA_DE_LUGAR"), "desconocidas": [p["epc"] for p in filas if p["resultado"] == "DESCONOCIDA"]}

    def cerrar_conteo(self, id_: int, nota: str | None) -> dict:
        c = self._abierto(id_); filas = self._comparar(c)
        n = {r: sum(p["resultado"] == r for p in filas) for r in ("ENCONTRADA", "FALTANTE", "FUERA_DE_LUGAR", "DESCONOCIDA")}
        if not n["ENCONTRADA"] and n["FALTANTE"]:
            raise ErrorNegocio("No se ha leído ninguna pieza del almacén. Revisa la antena o cancela el conteo", 422)
        if (n["FALTANTE"] or n["FUERA_DE_LUGAR"]) and not nota:
            raise ErrorNegocio("Hay diferencias. Explica qué se encontró antes de cerrar", 422)
        self.bd.ejecutar("DELETE FROM conteo_rfid_pieza WHERE conteo_id = %s", id_)
        self.bd.muchos("INSERT INTO conteo_rfid_pieza VALUES (%s,%s,%s,%s,%s)", [(id_, p["epc"], p["id"], p["resultado"], p["estado"]) for p in filas])
        self.bd.ejecutar("UPDATE conteo_rfid SET estado = 'CERRADO', esperadas = %s, encontradas = %s, nota = %s, cerro = %s, cerrado_en = now() WHERE id = %s", n["ENCONTRADA"] + n["FALTANTE"], n["ENCONTRADA"], nota, self.actor.id, id_)
        self.actor.auditar(self.bd, "Cerró conteo RFID", "conteo_rfid", id_, c["folio"], c["unidad_id"], **{k.lower(): v for k, v in n.items()})
        inc = self.registrar_incidencia(c["unidad_id"], "FALTANTE", f"{c['folio']}: {n['FALTANTE']} piezas no aparecieron en el conteo RFID. {nota}", automatica=True) if n["FALTANTE"] else None
        return {"folio": c["folio"], "incidencia": inc}

    def cancelar_conteo(self, id_: int) -> None:
        c = self._abierto(id_)
        self.bd.ejecutar("UPDATE conteo_rfid SET estado = 'CANCELADO', cerro = %s, cerrado_en = now() WHERE id = %s", self.actor.id, id_)
        self.actor.auditar(self.bd, "Canceló conteo RFID", "conteo_rfid", id_, c["folio"], c["unidad_id"])

    def conteos(self, unidad_id: int) -> list[dict]:
        self.actor.exigir("almacen.ver"); self.actor.exigir_unidad(unidad_id)
        return self.bd.todos("""SELECT c.id, c.folio, c.estado, c.esperadas, c.encontradas, c.nota, c.iniciado_en, c.cerrado_en, a.nombre abrio_nombre, c.cerrado_en > now() - interval '24 hours' vigente
                                FROM conteo_rfid c JOIN usuario a ON a.id = c.abrio WHERE c.unidad_id = %s AND c.estado <> 'CANCELADO' ORDER BY c.id DESC LIMIT 50""", unidad_id)

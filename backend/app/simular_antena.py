"""Simula una antena en la base de demostración para probar el RFID sin equipo. Requiere SGA_DEMO_CLAVE.
Uso: python -m app.simular_antena [segundos]. «Lee» casi todo el almacén de la unidad de demostración y deja sin leer una de cada 40 piezas."""
import os, secrets, sys, time
from .bd import BD, pool
from .seguridad import resumen
from .servicios.rfid import registrar_lecturas


def main() -> None:
    if not os.getenv("SGA_DEMO_CLAVE"): sys.exit("Solo funciona en la demostración (SGA_DEMO_CLAVE)")
    fin = time.time() + int(sys.argv[1] if len(sys.argv) > 1 else 300); llave = secrets.token_urlsafe(24); pool.open()
    with pool.connection() as c:
        bd = BD(c); u = bd.exigir("SELECT id, nombre FROM unidad WHERE clues = 'SPIMB002574'")
        if not bd.uno("UPDATE lector SET llave_hash = %s, activo = true WHERE unidad_id = %s AND nombre = 'Antena simulada' RETURNING id", resumen(llave), u["id"]):
            bd.ejecutar("INSERT INTO lector (unidad_id, nombre, llave_hash) VALUES (%s,'Antena simulada',%s)", u["id"], resumen(llave))
    print(f"Antena simulada en {u['nombre']}. Ctrl+C para detener", flush=True); k = 0
    while time.time() < fin:
        with pool.connection() as c:
            bd = BD(c); e = [x["epc"] for x in bd.todos("SELECT epc FROM pieza WHERE unidad_id = %s AND estado IN ('DISPONIBLE','RESERVADA','EN_DEVOLUCION') AND mod(id, 40) <> 7 ORDER BY id", u["id"])]
            n = max(1, len(e) // 8); registrar_lecturas(bd, resumen(llave), [e[(k * n + i) % len(e)] for i in range(n)] if e else [])
        k += 1; time.sleep(1)
    pool.close()


if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: pass

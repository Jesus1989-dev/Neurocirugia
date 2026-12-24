#!/usr/bin/env python3
"""Puente entre el lector UHF y el sistema. Corre en la PC del almacén, en la misma red que la antena.

Leer con un lector fijo LLRP (requiere: pip install sllurp):
    python puente_rfid.py leer --fuente llrp --lector 192.168.1.20 --antenas 1,2
Leer de un lector que manda un EPC por línea a través de la red:
    python puente_rfid.py leer --fuente tcp --lector 192.168.1.20:14150
Leer lo que escribe un lector de mano tipo teclado, o un archivo con EPC:
    python puente_rfid.py leer --fuente teclado < epcs.txt
Mandar las etiquetas a una impresora RFID en red:
    python puente_rfid.py imprimir "Etiquetas RFID 20.zpl" --impresora 192.168.1.50

La dirección del sistema va en SGA_URL y la llave del lector en SGA_LLAVE.
"""
import argparse, json, os, re, socket, sys, threading, time, urllib.error, urllib.request
from urllib.parse import urlparse

EPC = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{24}(?![0-9A-Fa-f])")
CONSERVA = 300          # segundos que guarda lecturas si se cae el internet
LATIDO = 30             # segundos entre avisos cuando no hay etiquetas


class Puente:
    def __init__(self, url: str, llave: str, cada: float):
        u = urlparse(url)
        if u.scheme != "https" and u.hostname not in ("localhost", "127.0.0.1"):
            sys.exit("SGA_URL debe empezar con https://; la llave no debe viajar sin cifrar")
        self.url, self.llave, self.cada = url.rstrip("/") + "/api/rfid/lecturas", llave, cada
        self.pend: dict[str, float] = {}; self.candado = threading.Lock(); self.fin = threading.Event(); self.ultimo = 0.0; self.error = ""

    def ver(self, texto: str) -> None:
        with self.candado:
            for e in EPC.findall(texto): self.pend[e.upper()] = time.monotonic()

    def enviar(self) -> bool:
        ya = time.monotonic()
        with self.candado:
            self.pend = {e: t for e, t in self.pend.items() if ya - t < CONSERVA}; lote = dict(list(self.pend.items())[:2000])
        if not lote and self.ultimo and ya - self.ultimo < LATIDO: return True
        r = urllib.request.Request(self.url, json.dumps({"epcs": list(lote)}).encode(), {"Content-Type": "application/json", "X-Llave": self.llave})
        try:
            urllib.request.urlopen(r, timeout=10).read()
        except urllib.error.HTTPError as e:
            if e.code == 401: self.fin.set(); self.avisa("El sistema no reconoce la llave, o el lector está desactivado"); return False
            self.avisa(f"El sistema respondió {e.code}; se reintenta"); return False
        except OSError as e:
            self.avisa(f"Sin conexión con el sistema ({e}); se guardan las lecturas y se reintenta"); return False
        with self.candado:                                    # si la etiqueta se volvió a leer mientras se enviaba, se conserva
            for e, t in lote.items():
                if self.pend.get(e) == t: del self.pend[e]
        self.ultimo = ya; self.error = ""
        if lote: print(f"{time.strftime('%H:%M:%S')}  {len(lote)} etiquetas enviadas", flush=True)
        return True

    def avisa(self, m: str) -> None:
        if m != self.error: print(m, file=sys.stderr, flush=True); self.error = m

    def ciclo(self) -> None:
        while not self.fin.is_set():
            self.enviar(); self.fin.wait(self.cada)


def de_teclado(p: Puente, _) -> None:
    for linea in sys.stdin: p.ver(linea)
    while p.pend and not p.fin.is_set(): time.sleep(.2)       # al terminar el archivo, espera a que todo salga


def de_tcp(p: Puente, a) -> None:
    host, puerto = a.lector.rsplit(":", 1)
    while not p.fin.is_set():
        try:
            with socket.create_connection((host, int(puerto)), 10) as s:
                s.settimeout(None); print(f"Conectado al lector {a.lector}", flush=True)
                for linea in s.makefile("r", errors="ignore"):
                    p.ver(linea)
                    if p.fin.is_set(): return
        except OSError as e: p.avisa(f"No responde el lector {a.lector} ({e}); se reintenta")
        p.fin.wait(5)


def texto_epc(t: dict) -> str:
    e = t.get("EPC", t.get("EPC-96", ""))
    if isinstance(e, bytes): return e.hex() if len(e) == 12 else e.decode("ascii", "ignore")
    return str(e)


def de_llrp(p: Puente, a) -> None:
    try: from sllurp.llrp import LLRP_DEFAULT_PORT, LLRPReaderClient, LLRPReaderConfig
    except ImportError: sys.exit("Falta la librería del lector: pip install sllurp")
    ants = [int(x) for x in a.antenas.split(",")]
    c = LLRPReaderConfig({"antennas": ants, "tx_power": a.potencia, "session": 1, "report_every_n_tags": 1, "report_timeout_ms": 500, "reconnect": True, "reconnect_retries": -1})
    host, _, puerto = a.lector.partition(":"); r = LLRPReaderClient(host, int(puerto or LLRP_DEFAULT_PORT), c)
    r.add_tag_report_callback(lambda _, tags: [p.ver(texto_epc(t)) for t in tags])
    while not p.fin.is_set():
        try: r.connect(); break
        except Exception as e: p.avisa(f"No responde el lector {a.lector} ({e}); se reintenta"); p.fin.wait(5)
    else: return
    print(f"Conectado al lector {a.lector}, antenas {a.antenas}", flush=True)
    try:
        while not p.fin.is_set() and r.is_alive(): r.join(1)
    finally: r.disconnect()


def imprimir(a) -> None:
    z = open(a.archivo, "rb").read(); host, _, puerto = a.impresora.partition(":"); n = z.count(b"^XA")
    if not n: sys.exit("El archivo no contiene etiquetas ZPL")
    with socket.create_connection((host, int(puerto or 9100)), 15) as s: s.sendall(z)
    print(f"{n} etiquetas enviadas a la impresora")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="orden", required=True)
    l = sub.add_parser("leer"); l.add_argument("--fuente", choices=["llrp", "tcp", "teclado"], required=True); l.add_argument("--lector", help="IP o IP:puerto")
    l.add_argument("--antenas", default="1"); l.add_argument("--potencia", type=int, default=0, help="índice de potencia del lector; 0 = la máxima"); l.add_argument("--cada", type=float, default=2, help="segundos entre envíos")
    i = sub.add_parser("imprimir"); i.add_argument("archivo"); i.add_argument("--impresora", required=True, help="IP o IP:puerto")
    a = ap.parse_args()
    if a.orden == "imprimir": return imprimir(a)
    if a.fuente != "teclado" and not a.lector: ap.error("Falta --lector")
    if a.fuente == "tcp" and ":" not in a.lector: ap.error("Con --fuente tcp escribe IP:puerto")
    url, llave = os.getenv("SGA_URL"), os.getenv("SGA_LLAVE")
    if not url or not llave: sys.exit("Define SGA_URL y SGA_LLAVE")
    p = Puente(url, llave, a.cada); h = threading.Thread(target=p.ciclo, daemon=True); h.start()
    try: {"llrp": de_llrp, "tcp": de_tcp, "teclado": de_teclado}[a.fuente](p, a)
    except KeyboardInterrupt: pass
    p.fin.set(); h.join(12)
    if p.pend: sys.exit(1)


if __name__ == "__main__":
    main()

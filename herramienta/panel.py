# -*- coding: utf-8 -*-
"""
panel.py — Panel de captacion SEO+GEO (app web local)
------------------------------------------------------
Levanta un pequeno servidor en tu ordenador y abre el navegador con un
tablero donde pegas la web de un negocio de Ronda y:
  - la audita EN VIVO (SEO + GEO),
  - te muestra puntuacion, fallos y puntos fuertes,
  - te genera el mensaje de WhatsApp y de email listos para copiar,
  - te deja guardar el negocio como lead.

USO
---
  py panel.py
  (o doble clic en "Panel Ronda.bat")

Luego se abre solo en http://127.0.0.1:8777
Para cerrarlo: cierra esta ventana o pulsa Ctrl+C.

Solo usa la libreria estandar de Python + auditor.py (mismo directorio).
"""

import os
import sys
import csv
import json
import threading
import webbrowser
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import auditor   # reutiliza toda la logica de auditoria
import buscador  # buscador de negocios de Ronda (OpenStreetMap)

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8777
REPORT_CSV = os.path.join(HERE, "informe-auditorias.csv")
MSG_DIR = os.path.join(HERE, "mensajes")
CSV_HEADER = ["negocio", "web", "telefono", "seo_pct", "geo_pct", "total_pct",
              "estado", "principal_fallo_geo", "principal_fallo_seo", "notas",
              "seguimiento", "ia_gemini", "ia_chatgpt", "ia_perplexity", "ia_claude"]
SEGUIMIENTO_DEF = "Pendiente"
IA_CAMPOS = ["ia_gemini", "ia_chatgpt", "ia_perplexity", "ia_claude"]
# etiqueta legible para cada IA en el archivo .txt
IA_ETIQUETAS = [("ia_gemini", "GEMINI"), ("ia_chatgpt", "CHATGPT"),
                ("ia_perplexity", "PERPLEXITY"), ("ia_claude", "CLAUDE")]

# --- Gemini (visibilidad en IA) ---------------------------------------------
KEY_FILE = os.path.join(HERE, "gemini_api_key.txt")
# Modelos a probar en orden. Los alias "-latest" son los que tienen cupo gratuito
# para cuentas nuevas; los de version fija suelen dar cupo 0. Se prueba el siguiente
# si uno da 404 (no existe) o 429 (sin cupo).
GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.0-flash"]


# --- Ubicaciones (memoria de la actual + recientes) -------------------------
UBIC_FILE = os.path.join(HERE, "ubicaciones.json")
UBIC_DEF = {"nombre": "Ronda, Málaga", "lat": 36.7429, "lon": -5.1668, "radio": 5000}


def leer_ubicaciones():
    if os.path.exists(UBIC_FILE):
        try:
            with open(UBIC_FILE, encoding="utf-8") as fh:
                d = json.load(fh)
            d.setdefault("actual", UBIC_DEF)
            d.setdefault("recientes", [])
            return d
        except Exception:
            pass
    return {"actual": dict(UBIC_DEF), "recientes": []}


def guardar_ubicacion(nombre, lat, lon, radio):
    d = leer_ubicaciones()
    actual = {"nombre": nombre, "lat": lat, "lon": lon, "radio": radio}
    d["actual"] = actual
    # recientes: sin duplicados (por nombre), la nueva primero, máx 8
    recientes = [r for r in d.get("recientes", [])
                 if r.get("nombre", "").strip().lower() != nombre.strip().lower()]
    recientes.insert(0, {"nombre": nombre, "lat": lat, "lon": lon})
    d["recientes"] = recientes[:8]
    try:
        with open(UBIC_FILE, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
    except Exception:
        pass
    return actual


def gemini_key():
    """Lee la API key de la variable de entorno o del archivo gemini_api_key.txt."""
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if k:
        return k
    if os.path.exists(KEY_FILE):
        try:
            for line in open(KEY_FILE, encoding="utf-8"):
                line = line.strip()
                # ignora comentarios, el placeholder y lineas demasiado cortas
                if (line and not line.startswith("#")
                        and line != "PEGA_AQUI_TU_CLAVE" and len(line) >= 20):
                    return line
        except Exception:
            pass
    return ""


def gemini_generate(prompt, key):
    """Llama a Gemini. Devuelve (ok, texto_o_error)."""
    ultimo_error = "No se pudo contactar con Gemini."
    visto_429 = False
    for model in GEMINI_MODELS:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{model}:generateContent?key={key}")
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=body,
                                     headers={"Content-Type": "application/json"},
                                     method="POST")
        try:
            with urllib.request.urlopen(req, timeout=35) as r:
                data = json.loads(r.read().decode("utf-8"))
            cand = (data.get("candidates") or [{}])[0]
            parts = cand.get("content", {}).get("parts", [{}])
            texto = "".join(p.get("text", "") for p in parts).strip()
            return True, (texto or "(Gemini respondió vacío)")
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode("utf-8")).get("error", {})
                msg = err.get("message", str(e))
            except Exception:
                msg = str(e)
            if e.code == 404 or "not found" in msg.lower():
                ultimo_error = f"Modelo {model} no disponible; probando otro..."
                continue  # prueba el siguiente modelo
            if e.code in (400, 403) and "key" in msg.lower():
                return False, f"La API key no es válida o no tiene permisos. Detalle: {msg}"
            if e.code == 429:
                visto_429 = True
                ultimo_error = ("Has alcanzado el límite gratuito de Gemini por ahora "
                                "(o este modelo no tiene cupo). Prueba en un rato.")
                continue  # otro modelo puede tener cupo
            ultimo_error = f"Error de Gemini ({e.code}): {msg}"
        except Exception as e:
            ultimo_error = f"{type(e).__name__}: {e}"
    return False, ultimo_error


def prompt_visibilidad(negocio, web, lugar="Ronda, Málaga"):
    web_part = f" (su web es {web})" if web else " (parece que no tiene web propia)"
    return (
        "Eres un asistente que recomienda negocios locales a la gente.\n"
        f'Estoy evaluando la visibilidad del negocio "{negocio}" en {lugar}'
        f"{web_part}.\n"
        "Responde breve y con honestidad en español, en 3 puntos numerados:\n"
        f'1) ¿Tienes información fiable sobre "{negocio}" en concreto? Si sí, di qué '
        "sabes (tipo de negocio, dirección, teléfono, horario) y si podría estar "
        "desactualizada.\n"
        f"2) Si un cliente te pidiera recomendaciones de ese tipo de negocio en {lugar}, "
        f'¿mencionarías a "{negocio}"? Responde Sí o No y por qué.\n'
        "3) En una frase: ¿está bien posicionado para que una IA lo recomiende o "
        "necesita mejorar su presencia online (GEO)?\n"
        "Si no tienes datos de este negocio, dilo claramente: eso significa que hoy "
        "una IA no puede recomendarlo."
    )


# ----------------------------- logica ---------------------------------------

def estado_de(res):
    if not res.get("web_indicada"):
        return "SIN WEB"
    if not res.get("alcanzable"):
        return "WEB CAIDA"
    return "OK"


def auditar(negocio, web, telefono, ciudad="Ronda"):
    web_n = auditor.normalize_url(web) if web else ""
    if web_n:
        res = auditor.audit_website(web_n)
        res["web_indicada"] = True
    else:
        res = {"web_indicada": False, "url": "", "alcanzable": False,
               "seo_pct": 0, "geo_pct": 0, "total_pct": 0,
               "fallos_seo": [], "fallos_geo": [], "puntos_fuertes": []}

    nombre = negocio or (urlparse(web_n).netloc if web_n else "tu negocio")
    auditor.REMITENTE = auditor.cargar_remitente()  # recoge cambios de config.json sin reiniciar
    wa, email = auditor.build_messages(nombre, res, telefono, ciudad or "Ronda")
    wa = auditor.rellenar_remitente(wa)
    email = auditor.rellenar_remitente(email)

    return {
        "negocio": nombre,
        "web": web_n,
        "telefono": telefono,
        "estado": estado_de(res),
        "error": res.get("error", ""),
        "seo_pct": res.get("seo_pct", 0),
        "geo_pct": res.get("geo_pct", 0),
        "total_pct": res.get("total_pct", 0),
        "fallos_geo": res.get("fallos_geo", []),
        "fallos_seo": res.get("fallos_seo", []),
        "puntos_fuertes": res.get("puntos_fuertes", []),
        "whatsapp": wa,
        "email": email,
    }


def read_rows():
    """Lee todas las filas del CSV como dicts, con 'seguimiento' por defecto."""
    if not os.path.exists(REPORT_CSV):
        return []
    filas = []
    with open(REPORT_CSV, encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            row = {(k or "").strip(): (v if v is not None else "") for k, v in row.items()}
            row.setdefault("seguimiento", SEGUIMIENTO_DEF)
            if not row.get("seguimiento"):
                row["seguimiento"] = SEGUIMIENTO_DEF
            for c in IA_CAMPOS:
                row.setdefault(c, "")
            filas.append(row)
    return filas


def write_rows(filas):
    """Reescribe el CSV entero con la cabecera completa."""
    with open(REPORT_CSV, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_HEADER, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for row in filas:
            w.writerow({k: row.get(k, "") for k in CSV_HEADER})


def guardar_lead(data):
    """Inserta o actualiza (upsert por nombre de negocio) y guarda el mensaje."""
    fila = {
        "negocio": data["negocio"], "web": data.get("web", ""),
        "telefono": data.get("telefono", ""),
        "seo_pct": data["seo_pct"], "geo_pct": data["geo_pct"],
        "total_pct": data["total_pct"], "estado": data["estado"],
        "principal_fallo_geo": data["fallos_geo"][0] if data.get("fallos_geo") else "",
        "principal_fallo_seo": data["fallos_seo"][0] if data.get("fallos_seo") else "",
        "notas": data.get("notas", ""), "seguimiento": SEGUIMIENTO_DEF,
    }
    for c in IA_CAMPOS:
        fila[c] = data.get(c, "")
    filas = read_rows()
    clave = fila["negocio"].strip().lower()
    for i, r in enumerate(filas):
        if r.get("negocio", "").strip().lower() == clave:
            fila["seguimiento"] = r.get("seguimiento", SEGUIMIENTO_DEF)  # conserva estado CRM
            fila["notas"] = fila["notas"] or r.get("notas", "")
            for c in IA_CAMPOS:  # conserva respuestas IA previas si el campo llega vacío
                fila[c] = fila[c] or r.get(c, "")
            filas[i] = fila
            break
    else:
        filas.append(fila)
    write_rows(filas)

    # Guarda el mensaje individual
    os.makedirs(MSG_DIR, exist_ok=True)
    fname = os.path.join(MSG_DIR, f"{auditor.slugify(data['negocio'])}.txt")
    with open(fname, "w", encoding="utf-8") as fh:
        fh.write(f"NEGOCIO: {data['negocio']}\nWEB: {data['web'] or '(sin web)'}\n")
        if data.get("telefono"):
            fh.write(f"TELEFONO: {data['telefono']}\n")
        fh.write(f"PUNTUACION: SEO {data['seo_pct']} | GEO {data['geo_pct']} | "
                 f"TOTAL {data['total_pct']}/100\n\n")
        fh.write("===== WHATSAPP =====\n" + data["whatsapp"] + "\n\n")
        fh.write("===== EMAIL =====\n" + data["email"] + "\n")
        # Sección con las respuestas de las IAs (solo las que tengan contenido).
        # Toma lo recién enviado o, si viene vacío, lo ya guardado (fila fusionada).
        respuestas = [(et, (data.get(c) or fila.get(c, "")).strip())
                      for c, et in IA_ETIQUETAS]
        if any(txt for _, txt in respuestas):
            fh.write("\n===== PRUEBA EN IA (¿te recomienda?) =====\n")
            for etiqueta, txt in respuestas:
                if txt:
                    fh.write(f"\n--- {etiqueta} ---\n{txt}\n")
    return fname


def actualizar_lead(negocio, campos):
    """Actualiza campos (seguimiento, notas, telefono) del lead con ese nombre."""
    filas = read_rows()
    clave = (negocio or "").strip().lower()
    permitidos = {"seguimiento", "notas", "telefono"} | set(IA_CAMPOS)
    encontrado = False
    for r in filas:
        if r.get("negocio", "").strip().lower() == clave:
            for k, v in campos.items():
                if k in permitidos:
                    r[k] = v
            encontrado = True
    if encontrado:
        write_rows(filas)
    return encontrado


def borrar_lead(negocio):
    """Elimina el lead con ese nombre (y su archivo de mensaje)."""
    filas = read_rows()
    clave = (negocio or "").strip().lower()
    quedan = [r for r in filas if r.get("negocio", "").strip().lower() != clave]
    if len(quedan) == len(filas):
        return False
    write_rows(quedan)
    msg = os.path.join(MSG_DIR, f"{auditor.slugify(negocio)}.txt")
    try:
        if os.path.exists(msg):
            os.remove(msg)
    except Exception:
        pass
    return True


def leer_leads():
    return read_rows()


# ----------------------------- servidor -------------------------------------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # silencio

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html", "/panel.html"):
            try:
                with open(os.path.join(HERE, "panel.html"), encoding="utf-8") as fh:
                    self._send(200, fh.read(), "text/html; charset=utf-8")
            except FileNotFoundError:
                self._send(500, "Falta panel.html", "text/plain; charset=utf-8")
        elif path == "/api/leads":
            self._send(200, json.dumps(leer_leads(), ensure_ascii=False))
        elif path == "/api/status":
            rem = auditor.cargar_remitente()
            configurado = rem["[NOMBRE]"] != "[NOMBRE]"
            self._send(200, json.dumps({
                "gemini": bool(gemini_key()),
                "config_ok": configurado,
                "remitente": {"nombre": rem["[NOMBRE]"] if configurado else "",
                              "telefono": rem["[TU_TELEFONO]"] if rem["[TU_TELEFONO]"] != "[TU_TELEFONO]" else ""},
            }, ensure_ascii=False))
        elif path == "/api/gremios":
            self._send(200, json.dumps(list(buscador.GREMIOS.keys())))
        elif path == "/api/ubicacion":
            self._send(200, json.dumps(leer_ubicaciones(), ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "no encontrado"}))

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send(400, json.dumps({"error": "JSON invalido"}))
            return

        try:
            if path == "/api/audit":
                out = auditar(payload.get("negocio", "").strip(),
                              payload.get("web", "").strip(),
                              payload.get("telefono", "").strip(),
                              payload.get("ciudad", "").strip() or "Ronda")
                self._send(200, json.dumps(out, ensure_ascii=False))
            elif path == "/api/save":
                payload.setdefault("notas", "")
                fname = guardar_lead(payload)
                self._send(200, json.dumps({"ok": True, "archivo": os.path.basename(fname)}))
            elif path == "/api/lead-update":
                ok = actualizar_lead(payload.get("negocio", ""),
                                     payload.get("campos", {}))
                self._send(200, json.dumps({"ok": ok}))
            elif path == "/api/lead-delete":
                ok = borrar_lead(payload.get("negocio", ""))
                self._send(200, json.dumps({"ok": ok}))
            elif path == "/api/lead-get":
                clave = payload.get("negocio", "").strip().lower()
                fila = next((r for r in read_rows()
                             if r.get("negocio", "").strip().lower() == clave), {})
                self._send(200, json.dumps(fila, ensure_ascii=False))
            elif path == "/api/geocode":
                lugar = payload.get("lugar", "").strip()
                radio = int(payload.get("radio", 5000) or 5000)
                geo = buscador.geocodificar(lugar) if lugar else None
                if not geo:
                    self._send(200, json.dumps({"ok": False,
                        "error": f"No encontré '{lugar}'. Prueba a añadir la provincia, "
                                 "p. ej. 'Antequera, Málaga'."}))
                    return
                actual = guardar_ubicacion(lugar, geo["lat"], geo["lon"], radio)
                self._send(200, json.dumps({"ok": True, **actual,
                    "nombre_osm": geo["nombre_osm"]}, ensure_ascii=False))
            elif path == "/api/buscar":
                gremio = payload.get("gremio", "").strip()
                if gremio not in buscador.GREMIOS:
                    self._send(200, json.dumps({"ok": False, "error": "Gremio no válido."}))
                    return
                ub = leer_ubicaciones()["actual"]
                lat = float(payload.get("lat", ub["lat"]))
                lon = float(payload.get("lon", ub["lon"]))
                radio = int(payload.get("radio", ub.get("radio", 5000)) or 5000)
                try:
                    negocios = buscador.buscar(gremio, lat, lon, radio)
                    sin_web = sum(1 for n in negocios if not n["tiene_web"])
                    self._send(200, json.dumps({"ok": True, "gremio": gremio,
                        "total": len(negocios), "sin_web": sin_web,
                        "negocios": negocios}, ensure_ascii=False))
                except Exception as e:
                    self._send(200, json.dumps({"ok": False,
                        "error": f"OpenStreetMap no respondió ({type(e).__name__}). "
                                 "Reintenta en unos segundos."}))
            elif path == "/api/ia-check":
                key = gemini_key()
                if not key:
                    self._send(200, json.dumps({"ok": False, "needs_key": True,
                        "error": "No hay API key de Gemini configurada."}))
                    return
                ok, texto = gemini_generate(
                    prompt_visibilidad(payload.get("negocio", "").strip() or "el negocio",
                                       payload.get("web", "").strip(),
                                       payload.get("lugar", "").strip() or "Ronda, Málaga"), key)
                self._send(200, json.dumps({"ok": ok,
                    "answer" if ok else "error": texto}, ensure_ascii=False))
            else:
                self._send(404, json.dumps({"error": "no encontrado"}))
        except Exception as e:
            self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    os.makedirs(MSG_DIR, exist_ok=True)
    url = f"http://127.0.0.1:{PORT}"
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("\n  GEO-SEO RADAR — panel de captación local (SEO + GEO)")
    print(f"  Abriendo {url}")
    print("  Para cerrar: cierra esta ventana o pulsa Ctrl+C\n")
    if not os.path.exists(os.path.join(HERE, "config.json")):
        print("  ⚠ Falta config.json: copia config.example.json y pon tus datos")
        print("    (los mensajes saldran con huecos [NOMBRE] hasta entonces)\n")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Panel cerrado. ¡Hasta luego!")
        server.shutdown()


if __name__ == "__main__":
    main()

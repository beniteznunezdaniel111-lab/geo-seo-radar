# -*- coding: utf-8 -*-
"""
auditor.py — Auditor SEO + GEO para captacion de negocios en Ronda
------------------------------------------------------------------
Analiza la web de un negocio (o detecta que NO tiene web) y:
  1. Puntua su SEO (Google) y su GEO (aparecer en respuestas de IA:
     ChatGPT, Claude, Gemini, Perplexity...).
  2. Lista los fallos concretos en lenguaje claro.
  3. Genera un mensaje de captacion personalizado (WhatsApp y email)
     con los 2-3 fallos principales ya rellenados.

USO
---
  # Auditar una sola web:
  py auditor.py https://www.ejemplo.com

  # Auditar un lote desde CSV (columnas: negocio, web, telefono, notas):
  py auditor.py --csv negocios-ejemplo.csv

Salidas:
  - Resumen por consola.
  - informe-auditorias.csv  (una fila por negocio con puntuacion y fallos)
  - mensajes/<negocio>.txt   (mensaje de WhatsApp + email listos para copiar)

Solo depende de 'requests' (o urllib como respaldo). Sin bs4.
"""

import sys
import os
import re
import csv
import json
import argparse
from urllib.parse import urlparse, urljoin

# --- TUS DATOS (aparecen en todos los mensajes generados) -------------------
# Se leen de config.json (copia config.example.json y rellena tus datos).
# Si no existe config.json, los mensajes salen con los huecos [NOMBRE], etc.
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def cargar_remitente():
    datos = {"nombre": "", "telefono": "", "email": ""}
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            cfg = json.load(fh)
        for k in datos:
            datos[k] = str(cfg.get(k, "")).strip()
    except Exception:
        pass
    return {
        "[NOMBRE]": datos["nombre"] or "[NOMBRE]",
        "[TU_TELEFONO]": datos["telefono"] or "[TU_TELEFONO]",
        "[TU_EMAIL]": datos["email"] or "[TU_EMAIL]",
    }


REMITENTE = cargar_remitente()


def rellenar_remitente(texto):
    for k, v in REMITENTE.items():
        texto = texto.replace(k, v)
    return texto

# --- HTTP: requests si esta, si no urllib -----------------------------------
try:
    import requests

    def http_get(url, timeout=12):
        headers = {"User-Agent": "Mozilla/5.0 (auditor-seo-geo Ronda)"}
        r = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        return r.status_code, r.text, r.url
except ImportError:  # respaldo stdlib
    import urllib.request

    def http_get(url, timeout=12):
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 (auditor-seo-geo Ronda)"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read().decode("utf-8", errors="ignore")
            return resp.getcode(), data, resp.geturl()


# --- Utilidades de parseo (regex, sin dependencias) -------------------------

def _find(pattern, text, flags=re.I | re.S):
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def _find_all(pattern, text, flags=re.I | re.S):
    return re.findall(pattern, text, flags)


def visible_text(html):
    """Texto aproximado sin scripts/estilos ni etiquetas."""
    html = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = re.sub(r"\s+", " ", html)
    return html.strip()


PHONE_RE = re.compile(r"(?:(?:\+?34)[\s.-]?)?(?:\d[\s.-]?){9}")
ADDRESS_HINTS = re.compile(
    r"\b(calle|c/|avda|avenida|plaza|pza|paseo|carretera|ctra|ronda|29400|malaga|málaga)\b",
    re.I,
)


def normalize_url(url):
    url = url.strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def slugify(name):
    s = name.lower()
    s = (s.replace("á", "a").replace("é", "e").replace("í", "i")
           .replace("ó", "o").replace("ú", "u").replace("ñ", "n"))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "negocio"


# --- Auditoria de una web ---------------------------------------------------

def audit_website(url):
    """Devuelve dict con seo, geo, fallos y datos crudos."""
    result = {
        "url": url,
        "alcanzable": False,
        "https": url.startswith("https://"),
        "seo": {},
        "geo": {},
        "fallos_seo": [],
        "fallos_geo": [],
        "puntos_fuertes": [],
    }

    try:
        status, html, final_url = http_get(url)
    except Exception as e:
        result["error"] = f"No se pudo acceder ({type(e).__name__})"
        return result

    if status >= 400 or not html:
        result["error"] = f"La web responde con error HTTP {status}"
        return result

    result["alcanzable"] = True
    result["https"] = final_url.startswith("https://")
    result["final_url"] = final_url

    text = visible_text(html)
    words = len(text.split())

    # ---------------- SEO ----------------
    title = _find(r"<title[^>]*>(.*?)</title>", html)
    desc = _find(r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']', html) \
        or _find(r'<meta[^>]+content=["\'](.*?)["\'][^>]+name=["\']description["\']', html)
    h1s = _find_all(r"<h1[^>]*>(.*?)</h1>", html)
    viewport = bool(re.search(r'<meta[^>]+name=["\']viewport["\']', html, re.I))
    canonical = bool(re.search(r'<link[^>]+rel=["\']canonical["\']', html, re.I))
    og = bool(re.search(r'property=["\']og:', html, re.I))
    imgs = _find_all(r"<img\b[^>]*>", html)
    imgs_sin_alt = sum(1 for i in imgs if not re.search(r'\balt=["\'][^"\']+["\']', i, re.I))

    result["seo"] = {
        "title": title, "title_len": len(title) if title else 0,
        "description": desc, "desc_len": len(desc) if desc else 0,
        "num_h1": len(h1s), "viewport": viewport, "canonical": canonical,
        "og": og, "num_imgs": len(imgs), "imgs_sin_alt": imgs_sin_alt,
        "palabras": words,
    }

    f = result["fallos_seo"]
    if not result["https"]:
        f.append("La web no usa HTTPS (candado de seguridad); Google penaliza y el navegador la marca como 'no segura'.")
    if not title:
        f.append("No tiene etiqueta <title> (el titulo azul que sale en Google).")
    elif len(title) < 15 or len(title) > 65:
        f.append(f"El titulo SEO tiene {len(title)} caracteres (lo ideal son 30-60 con ciudad y servicio).")
    if not desc:
        f.append("No tiene meta descripcion, asi que Google inventa el texto que aparece bajo tu enlace.")
    elif len(desc) < 70 or len(desc) > 165:
        f.append(f"La meta descripcion tiene {len(desc)} caracteres (lo ideal son 120-155).")
    if len(h1s) == 0:
        f.append("No hay un titular H1 claro que le diga a Google de que va la pagina.")
    elif len(h1s) > 1:
        f.append(f"Hay {len(h1s)} titulares H1 (deberia haber solo uno principal).")
    if not viewport:
        f.append("No esta optimizada para movil (falta la etiqueta viewport). La mayoria de busquedas locales son desde el movil.")
    if not og:
        f.append("Sin etiquetas Open Graph: al compartir la web en WhatsApp/redes no sale foto ni titulo bonito.")
    if imgs and imgs_sin_alt / max(len(imgs), 1) > 0.5:
        f.append(f"{imgs_sin_alt} de {len(imgs)} imagenes sin texto ALT (Google no las entiende y pierdes accesibilidad).")
    if words < 250:
        f.append(f"Muy poco texto ({words} palabras): Google apenas tiene contenido que posicionar.")

    if result["https"]:
        result["puntos_fuertes"].append("Tiene HTTPS")
    if viewport:
        result["puntos_fuertes"].append("Es responsive/movil")

    # ---------------- GEO (aparecer en IA) ----------------
    ld_blocks = _find_all(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html)
    schema_types = []
    for b in ld_blocks:
        try:
            data = json.loads(b)
            items = data if isinstance(data, list) else [data]
            for it in items:
                t = it.get("@type") if isinstance(it, dict) else None
                if t:
                    schema_types.extend(t if isinstance(t, list) else [t])
        except Exception:
            # aunque no parsee, si menciona @type lo contamos como intento
            schema_types.extend(re.findall(r'"@type"\s*:\s*"([^"]+)"', b))

    tiene_localbusiness = any(
        s.lower() in ("localbusiness", "restaurant", "store", "hotel", "cafeorcoffeeshop",
                      "bakery", "barorpub", "hairsalon", "beautysalon", "dentist",
                      "professionalservice", "organization")
        for s in schema_types
    )
    tiene_faq = any("faq" in s.lower() or "question" in s.lower() for s in schema_types)
    phone_found = bool(PHONE_RE.search(text))
    address_found = bool(ADDRESS_HINTS.search(text))
    headings = _find_all(r"<h[23][^>]*>(.*?)</h[23]>", html)
    faq_headings = sum(1 for h in headings if "?" in h or re.search(r"\b(como|que|cuando|donde|por que|cuanto)\b", h, re.I))

    result["geo"] = {
        "schema_types": sorted(set(schema_types)),
        "localbusiness": tiene_localbusiness, "faq": tiene_faq,
        "telefono_en_texto": phone_found, "direccion_en_texto": address_found,
        "preguntas_frecuentes": faq_headings,
    }

    g = result["fallos_geo"]
    if not schema_types:
        g.append("Sin datos estructurados (schema.org): las IAs y Google no saben que eres un negocio, tus horarios ni tu direccion. Es EL punto clave para que ChatGPT/Gemini te recomienden.")
    elif not tiene_localbusiness:
        g.append("Tiene algo de schema pero le falta el tipo LocalBusiness (nombre, direccion, telefono, horario) que usan las IAs para recomendar negocios locales.")
    if not (phone_found and address_found):
        g.append("No aparecen claros el telefono y/o la direccion en texto plano; las IAs no pueden citar tus datos de contacto (NAP).")
    if not tiene_faq and faq_headings < 2:
        g.append("Sin seccion de preguntas frecuentes: las IAs responden a preguntas, y si no tienes respuestas claras no te citan.")
    if result["seo"].get("palabras", 0) < 300:
        g.append("Poco contenido en texto: las IAs necesitan texto para entender y citar tu negocio (no leen bien imagenes ni PDFs).")

    if tiene_localbusiness:
        result["puntos_fuertes"].append("Tiene schema LocalBusiness (bien para IA)")
    if tiene_faq:
        result["puntos_fuertes"].append("Tiene FAQ estructurada")

    # ---------------- Puntuaciones ----------------
    seo_max, geo_max = 8, 6
    seo_score = seo_max - min(len(result["fallos_seo"]), seo_max)
    geo_score = geo_max - min(len(result["fallos_geo"]), geo_max)
    result["seo_pct"] = round(100 * seo_score / seo_max)
    result["geo_pct"] = round(100 * geo_score / geo_max)
    result["total_pct"] = round((result["seo_pct"] + result["geo_pct"]) / 2)
    return result


# --- Generacion del mensaje de captacion ------------------------------------

def semaforo(pct):
    if pct >= 70:
        return "🟢"
    if pct >= 40:
        return "🟡"
    return "🔴"


def build_messages(negocio, res, telefono="", ciudad="Ronda"):
    """Devuelve (whatsapp, email) con los fallos principales rellenados.
    'ciudad' se usa en los textos (por defecto Ronda)."""
    nombre = negocio or "tu negocio"

    if not res.get("web_indicada"):
        # Caso sin web: el angulo mas fuerte para GEO/local
        wa = (
            f"Hola 👋 soy [NOMBRE], ayudo a negocios de {ciudad} a que los encuentren en Google y en la IA "
            f"(ChatGPT, Gemini...). He buscado a {nombre} y no encuentro web propia: hoy en dia, cuando alguien "
            f"pregunta a ChatGPT '¿donde ir en {ciudad} para [tu servicio]?', no puede recomendarte porque no hay "
            f"informacion tuya que pueda citar. Te preparo GRATIS un mini-diagnostico de como apareces hoy y que "
            f"harian falta 2-3 cosas para salir. ¿Te lo mando? — [NOMBRE], [TU_TELEFONO]"
        )
        email = (
            f"Asunto: {nombre} no aparece cuando preguntan a la IA por {ciudad}\n\n"
            f"Hola,\n\nSoy [NOMBRE]. Trabajo el posicionamiento en Google (SEO) y en asistentes de IA "
            f"como ChatGPT, Claude o Gemini (GEO) para negocios de {ciudad}.\n\n"
            f"He buscado a {nombre} y no localizo una web propia. El problema: cada vez mas gente pregunta "
            f"directamente a la IA ('mejor sitio para X en {ciudad}') y esas respuestas solo citan negocios con "
            f"informacion estructurada en internet. Sin eso, quedas fuera de la recomendacion.\n\n"
            f"Te propongo un mini-diagnostico gratuito (sin compromiso) de como te ve hoy Google y la IA, con "
            f"2-3 acciones concretas. ¿Te viene bien que te lo envie esta semana?\n\n"
            f"Un saludo,\n[NOMBRE]\n[TU_TELEFONO] · [TU_EMAIL]"
        )
        return wa, email

    if not res.get("alcanzable"):
        motivo = res.get("error", "no responde bien")
        wa = (
            f"Hola 👋 soy [NOMBRE], ayudo a negocios de {ciudad} con su posicionamiento en Google y en la IA. "
            f"He intentado entrar en la web de {nombre} y {motivo.lower()}. Eso significa que ahora mismo estas "
            f"perdiendo clientes que te buscan online. ¿Te mando GRATIS un diagnostico rapido de que esta pasando "
            f"y como arreglarlo? — [NOMBRE], [TU_TELEFONO]"
        )
        email = (
            f"Asunto: La web de {nombre} no carga bien (pierdes clientes)\n\n"
            f"Hola,\n\nSoy [NOMBRE], me dedico al SEO y al posicionamiento en asistentes de IA para negocios de "
            f"{ciudad}. Al revisar la web de {nombre} he visto que {motivo.lower()}. Cuando la web falla, ni Google ni "
            f"las IAs pueden recomendarte y los clientes se van a la competencia.\n\n"
            f"¿Te preparo un diagnostico gratuito con lo que falla y como solucionarlo?\n\n"
            f"Un saludo,\n[NOMBRE]\n[TU_TELEFONO] · [TU_EMAIL]"
        )
        return wa, email

    # Caso con web: cogemos los 3 fallos mas relevantes (GEO primero, es el gancho)
    fallos = res["fallos_geo"][:2] + res["fallos_seo"][:2]
    top = fallos[:3]
    bullets = "\n".join(f"• {x}" for x in top) if top else "• Pequenos ajustes para posicionar mejor."
    total = res["total_pct"]

    wa = (
        f"Hola 👋 soy [NOMBRE], ayudo a negocios de {ciudad} a salir mejor en Google y en la IA (ChatGPT, Gemini...). "
        f"He echado un vistazo a la web de {nombre} y he detectado un par de cosas facilmente mejorables:\n"
        f"{bullets}\n"
        f"Nada grave, pero te esta costando visitas. Te preparo GRATIS un mini-informe con todo. ¿Te lo mando? "
        f"— [NOMBRE], [TU_TELEFONO]"
    )
    email = (
        f"Asunto: 2-3 mejoras rapidas para que {nombre} salga mas en Google y en la IA\n\n"
        f"Hola,\n\nSoy [NOMBRE], trabajo el posicionamiento en Google (SEO) y en asistentes de IA como ChatGPT, "
        f"Claude o Gemini (GEO) para negocios de {ciudad}.\n\n"
        f"He revisado la web de {nombre} (puntuacion actual aprox. {total}/100) y he anotado lo primero que mejoraria:\n\n"
        f"{bullets}\n\n"
        f"Son cambios asumibles con bastante impacto. Si te parece, te envio un mini-informe gratuito con el detalle "
        f"y un presupuesto orientativo, sin compromiso. ¿Te viene bien?\n\n"
        f"Un saludo,\n[NOMBRE]\n[TU_TELEFONO] · [TU_EMAIL]"
    )
    return wa, email


# --- Orquestacion -----------------------------------------------------------

def process(negocio, web, telefono, notas, out_dir, ciudad="Ronda"):
    web = normalize_url(web) if web else ""
    if web:
        res = audit_website(web)
        res["web_indicada"] = True
    else:
        res = {"web_indicada": False, "url": "", "seo_pct": 0, "geo_pct": 0,
               "total_pct": 0, "fallos_seo": [], "fallos_geo": [], "puntos_fuertes": []}

    wa, email = build_messages(negocio, res, telefono, ciudad)
    wa, email = rellenar_remitente(wa), rellenar_remitente(email)

    # Guardar mensaje individual
    fname = os.path.join(out_dir, "mensajes", f"{slugify(negocio)}.txt")
    with open(fname, "w", encoding="utf-8") as fh:
        fh.write(f"NEGOCIO: {negocio}\n")
        fh.write(f"WEB: {web or '(sin web)'}\n")
        if telefono:
            fh.write(f"TELEFONO: {telefono}\n")
        fh.write(f"PUNTUACION: SEO {res['seo_pct']}/100 | GEO {res['geo_pct']}/100 | TOTAL {res['total_pct']}/100\n")
        fh.write("\n===== WHATSAPP =====\n")
        fh.write(wa + "\n")
        fh.write("\n===== EMAIL =====\n")
        fh.write(email + "\n")

    return res


def print_summary(negocio, res):
    if not res.get("web_indicada"):
        print(f"  {semaforo(0)} {negocio:<28} SIN WEB  → angulo GEO (no te puede citar la IA)")
        return
    if not res.get("alcanzable"):
        print(f"  🔴 {negocio:<28} WEB CAIDA → {res.get('error','')}")
        return
    print(f"  {semaforo(res['total_pct'])} {negocio:<28} "
          f"SEO {res['seo_pct']:>3} | GEO {res['geo_pct']:>3} | TOTAL {res['total_pct']:>3}/100")
    for fallo in (res['fallos_geo'][:1] + res['fallos_seo'][:1]):
        print(f"       - {fallo}")


def write_report_csv(rows, out_dir):
    # OJO: archivo distinto a informe-auditorias.csv (ese es el CRM del panel
    # y tiene mas columnas; asi el modo lote no lo machaca).
    path = os.path.join(out_dir, "informe-lote.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["negocio", "web", "telefono", "seo_pct", "geo_pct", "total_pct",
                    "estado", "principal_fallo_geo", "principal_fallo_seo", "notas"])
        for negocio, web, telefono, notas, res in rows:
            if not res.get("web_indicada"):
                estado = "SIN WEB"
            elif not res.get("alcanzable"):
                estado = "WEB CAIDA"
            else:
                estado = "OK"
            w.writerow([
                negocio, web, telefono, res["seo_pct"], res["geo_pct"], res["total_pct"],
                estado,
                res["fallos_geo"][0] if res["fallos_geo"] else "",
                res["fallos_seo"][0] if res["fallos_seo"] else "",
                notas,
            ])
    return path


def main():
    ap = argparse.ArgumentParser(description="Auditor SEO+GEO de negocios locales (GEO-SEO Radar)")
    ap.add_argument("url", nargs="?", help="URL de una web a auditar")
    ap.add_argument("--csv", help="CSV con columnas: negocio, web, telefono, notas")
    ap.add_argument("--negocio", default="", help="Nombre del negocio (con URL suelta)")
    ap.add_argument("--ciudad", default="", help="Ciudad para los mensajes (por defecto la de config.json)")
    args = ap.parse_args()

    ciudad = args.ciudad.strip()
    if not ciudad:
        try:
            with open(CONFIG_FILE, encoding="utf-8") as fh:
                ciudad = str(json.load(fh).get("ciudad_por_defecto", "")).split(",")[0].strip()
        except Exception:
            pass
    ciudad = ciudad or "tu ciudad"

    # La consola de Windows suele ir en cp1252 y peta con emojis: forzamos UTF-8.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    out_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(out_dir, "mensajes"), exist_ok=True)

    entradas = []
    if args.csv:
        with open(args.csv, encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh, delimiter=";") if ";" in fh.readline() else None
        # releer con el delimitador correcto
        with open(args.csv, encoding="utf-8-sig") as fh:
            sample = fh.read(500)
        delim = ";" if sample.count(";") >= sample.count(",") else ","
        with open(args.csv, encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh, delimiter=delim):
                row = { (k or "").strip().lower(): (v or "").strip() for k, v in row.items() }
                entradas.append((row.get("negocio", "negocio"), row.get("web", ""),
                                 row.get("telefono", ""), row.get("notas", "")))
    elif args.url:
        entradas.append((args.negocio or urlparse(normalize_url(args.url)).netloc, args.url, "", ""))
    else:
        ap.print_help()
        print("\nEjemplos:\n  py auditor.py https://www.ejemplo.com\n  py auditor.py --csv negocios-ejemplo.csv")
        return

    print(f"\n=== AUDITORIA SEO + GEO — GEO-SEO Radar ({ciudad}) ===\n")
    rows = []
    for negocio, web, telefono, notas in entradas:
        res = process(negocio, web, telefono, notas, out_dir, ciudad)
        print_summary(negocio, res)
        rows.append((negocio, web, telefono, notas, res))

    report = write_report_csv(rows, out_dir)
    print(f"\n✔ Informe: {report}")
    print(f"✔ Mensajes personalizados en: {os.path.join(out_dir, 'mensajes')}")
    if REMITENTE["[NOMBRE]"] == "[NOMBRE]":
        print("\n⚠ Sin config.json: los mensajes llevan huecos [NOMBRE], [TU_TELEFONO], [TU_EMAIL].")
        print("  Copia config.example.json como config.json y rellena tus datos.\n")
    else:
        print(f"\nMensajes firmados como: {REMITENTE['[NOMBRE]']} · {REMITENTE['[TU_TELEFONO]']}\n")


if __name__ == "__main__":
    main()

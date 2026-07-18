# Herramienta: auditor SEO + GEO (`auditor.py`)

Analiza la web de un negocio de Ronda, la puntúa en **SEO** (Google) y **GEO**
(aparecer en respuestas de IA), lista los fallos y **genera el mensaje de
captación personalizado** (WhatsApp + email) con los fallos ya rellenados.

## Requisitos
- Python 3.9+ (lo tienes: `py --version`).
- Opcional pero recomendado: `py -m pip install requests`
  (funciona también sin él, con la librería estándar).

## Uso

**Auditar una sola web:**
```powershell
py auditor.py https://www.negocioderonda.com
py auditor.py --negocio "Bar Pepe" https://www.barpepe.es
```

**Auditar un lote desde CSV** (lo normal para captar):
```powershell
py auditor.py --csv negocios-ejemplo.csv
```

El CSV debe tener estas columnas (separador `;` o `,`):
```
negocio;web;telefono;notas
```
- `web` puede ir **vacía**: la herramienta lo trata como "sin web" y genera el
  mensaje con el ángulo GEO (el más potente).

## Qué genera
1. **Resumen en pantalla** con semáforo 🟢🟡🔴 y los fallos principales.
2. **`informe-lote.csv`** — una fila por negocio (puntuación + fallos) para
   volcar a tu hoja de seguimiento. (El panel guarda sus leads aparte, en
   `informe-auditorias.csv`, que el modo lote no toca.)
3. **`mensajes/<negocio>.txt`** — mensaje de WhatsApp y email listos para copiar,
   firmados con los datos de tu `config.json` (copia `config.example.json` y
   rellena nombre, teléfono y email). Sin config, salen huecos `[NOMBRE]`.

## Cómo consigo la lista de negocios (el CSV)
La herramienta **audita**, no rastrea Google Maps (eso requiere APIs de pago y
scrapear Maps va contra sus condiciones). Para montar tu lista:
- Busca en **Google Maps**: "restaurantes Ronda", "peluquerías Ronda", etc.
- Apunta nombre + web (si tienen) + teléfono en el CSV.
- Prioriza los que **no tengan web** o tengan web vieja: son los más fáciles.
- Fuentes útiles: Google Maps, directorios locales de Ronda, TripAdvisor,
  el callejero del centro (puerta fría).

## Qué SÍ y qué NO detecta
**Sí:** HTTPS, title, meta descripción, H1, móvil/viewport, Open Graph, imágenes
sin ALT, cantidad de contenido, datos estructurados schema.org, NAP en texto,
FAQ/preguntas, y calcula SEO/GEO/total.

**No (revísalo a mano con `kit/02-checklist...`):**
- Contenido cargado por **JavaScript** (algunas webs modernas inyectan el schema
  o el texto con JS; el auditor lee el HTML inicial). Si una web sale peor de lo
  que crees, compruébalo a mano.
- **Google Business Profile / Maps** (no es parte de la web).
- La **prueba real en IA** (preguntar a ChatGPT/Gemini si lo recomienda): hazla
  tú, es tu mejor argumento de venta.

## Aviso
Úsalo para prospección legítima B2B. Respeta el RGPD/LSSI en tus envíos:
identifícate, ofrece salida fácil ("no volver a escribir") y no compres bases de
datos. Ver notas en `kit/01-plantillas-mensajes.md`.

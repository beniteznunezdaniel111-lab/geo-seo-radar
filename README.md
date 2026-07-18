# 📡 GEO-SEO Radar

**Encuentra negocios locales que no aparecen en Google ni en la IA — y consíguelos como clientes.**

Herramienta gratuita para freelances y agencias de SEO/marketing local. Busca negocios reales de cualquier ciudad, audita su presencia en Google (**SEO**) y en asistentes de IA como ChatGPT, Claude, Gemini o Perplexity (**GEO**), y te genera el mensaje de captación personalizado listo para enviar por WhatsApp o email.

Todo corre **en tu ordenador**, en español, **sin APIs de pago**: OpenStreetMap para buscar y geolocalizar, y (opcional) la clave gratuita de Gemini para la prueba en IA.

## ✨ Qué hace

- **🔎 Buscador de negocios por gremio y ciudad** — restaurantes, peluquerías, hoteles, talleres… de cualquier localidad (datos reales de OpenStreetMap). Marca los que **no tienen web**: tus mejores leads.
- **📍 Ubicación configurable** — escribe cualquier pueblo o ciudad y un radio (3–15 km); búsqueda, mensajes y preguntas a las IAs se adaptan a esa ciudad. Recuerda tus últimas ubicaciones.
- **🩺 Auditoría SEO + GEO en vivo** — pegas una web y en segundos: puntuación 0-100 con semáforo, fallos concretos en lenguaje claro (title, schema.org, NAP, FAQ, móvil…) y puntos fuertes.
- **🧠 ¿Lo recomienda la IA?** — pregunta automática a Gemini (clave gratuita) y botones que abren ChatGPT, Perplexity y Claude con la pregunta ya escrita, con cajas para guardar sus respuestas. El argumento de venta más potente: *"mira, la IA no te menciona"*.
- **✉️ Mensajes de captación generados** — WhatsApp y email personalizados con los fallos detectados y firmados con tus datos. Botón "Abrir en WhatsApp" con el mensaje cargado.
- **📋 Mini-CRM** — guarda leads con estado de seguimiento (Pendiente → Contactado → Cliente…), notas y dossier `.txt` por negocio (mensajes + respuestas de las IAs).
- **📦 Kit de venta** — plantillas de mensajes, checklist de auditoría manual, guion de teléfono/puerta fría y propuesta de servicios con precios orientativos (carpeta `kit/`).

## 🚀 Instalación y uso

Requisitos: **Python 3.9+** (en Windows, [python.org](https://www.python.org/downloads/) marcando "Add to PATH"). Opcional: `pip install requests`.

```bash
git clone https://github.com/beniteznunezdaniel111-lab/geo-seo-radar.git
cd geo-seo-radar
```

1. **Configura tus datos** (aparecen en la firma de los mensajes):
   copia `herramienta/config.example.json` como `herramienta/config.json` y rellena tu nombre, teléfono, email y ciudad por defecto.
2. **(Opcional) Activa la prueba en IA**: consigue una clave gratuita en [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey) y pégala en `herramienta/gemini_api_key.txt`.
3. **Abre el panel**:
   - Windows: doble clic en `Panel Ronda.bat` (deja abierta la ventana negra), o
   - cualquier sistema: `cd herramienta && python panel.py`

   Se abre solo en `http://127.0.0.1:8777`.

### Flujo de trabajo

**1** Fija tu ciudad → busca un gremio → **2** pulsa *Auditar* en un negocio → revisa fallos y prueba en IA → **3** copia el mensaje / ábrelo en WhatsApp → guarda como lead y haz el seguimiento en la tabla.

### Modo lote (terminal)

```bash
cd herramienta
python buscador.py restaurantes --lugar "Marbella" --radio 8000   # crea leads-ronda.csv
python auditor.py --csv leads-ronda.csv --ciudad "Marbella"       # audita todos + mensajes
```

## 📁 Estructura

```
geo-seo-radar/
├─ Panel Ronda.bat            ← lanzador Windows (doble clic)
├─ herramienta/
│  ├─ panel.py                ← servidor local del panel
│  ├─ panel.html              ← interfaz (tema oscuro)
│  ├─ auditor.py              ← motor de auditoría SEO+GEO + mensajes
│  ├─ buscador.py             ← buscador OSM por gremio y ubicación
│  ├─ config.example.json     ← plantilla de tus datos (→ config.json)
│  └─ gemini_api_key.txt      ← tu clave de Gemini (no se sube al repo)
└─ kit/                       ← plantillas de venta, checklist, guiones
```

## ⚠️ Límites honestos

- **OpenStreetMap no tiene todos los negocios** (depende de lo mapeado en tu zona); complementa con Google Maps a mano. Overpass (servidor gratuito) a veces va lento: reintenta.
- El auditor lee **HTML estático**: webs muy cargadas de JavaScript pueden puntuar peor de lo real. Verifica a mano con `kit/02`.
- No rastrea Google Maps ni scrapea las webs de las IAs (va contra sus condiciones); los botones de ChatGPT/Perplexity/Claude abren **tu** navegador con la pregunta.

## 🧑‍⚖️ Uso responsable

Herramienta para **prospección B2B legítima**. Cumple el RGPD/LSSI: identifícate con datos reales, ofrece siempre una salida fácil ("no volver a contactar"), no compres bases de datos y no hagas envíos masivos indiscriminados. Personaliza cada mensaje.

## 📄 Licencia

[MIT](LICENSE) — úsalo, modifícalo y compártelo libremente.

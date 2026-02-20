# 🇵🇪 BCRP → Supabase Pipeline

Pipeline automático que descarga datos financieros del Banco Central de Reserva del Perú y los almacena en PostgreSQL (Supabase). Corre solo, todos los días de lunes a viernes.

---

## ⚡ Configuración en 4 pasos (solo una vez)

### PASO 1 — Crear base de datos en Supabase (gratis)

1. Ir a **[supabase.com](https://supabase.com)** → `Start for free`
2. Crear una organización y un proyecto (ej. `bcrp-peru`)
3. Elegir región: **South America (São Paulo)** — la más cercana a Lima
4. Esperar ~2 minutos a que el proyecto levante
5. Ir a **Project Settings → Database → Connection string → URI**
6. Copiar la cadena de conexión. Se ve así:
   ```
   postgresql://postgres:[TU-PASSWORD]@db.xxxxxxxxxxxx.supabase.co:5432/postgres
   ```
   ⚠️ Reemplaza `[TU-PASSWORD]` con la contraseña que pusiste al crear el proyecto.

---

### PASO 2 — Subir este repositorio a GitHub

1. Ir a **[github.com](https://github.com)** → `New repository`
2. Nombre: `bcrp-pipeline` → `Create repository`
3. Subir todos estos archivos (arrastrar y soltar en la interfaz web, o usar git):
   ```bash
   git init
   git add .
   git commit -m "BCRP pipeline inicial"
   git remote add origin https://github.com/TU-USUARIO/bcrp-pipeline.git
   git push -u origin main
   ```

---

### PASO 3 — Agregar el secret de Supabase en GitHub

1. En tu repositorio GitHub → **Settings → Secrets and variables → Actions**
2. Click **`New repository secret`**
3. Name: `SUPABASE_DB_URL`
4. Secret: pegar la cadena de conexión del Paso 1
5. Click **`Add secret`**

---

### PASO 4 — Primera ejecución manual

1. En tu repositorio → **Actions → BCRP Daily Pipeline**
2. Click **`Run workflow`** → `Run workflow`
3. Esperar ~2 minutos
4. Ver los logs — deberías ver algo como:
   ```
   ✓ 12/12 series · 1440 filas nuevas insertadas
   ```

¡Listo! A partir de ahora corre automáticamente cada día a las 6am Lima.

---

## 📊 Ver los datos en Supabase

En **Supabase → Table Editor** verás:

| Tabla/Vista | Descripción |
|-------------|-------------|
| `bcrp_series` | Catálogo de series (12 indicadores) |
| `bcrp_datos` | Todas las observaciones diarias |
| `v_tipo_cambio` | Pivot: TC interbancario, 11am, cierre, euro |
| `v_tasas` | Pivot: tasa BCRP, bonos 10Y, Tesoro USA, EMBIG, BVL |
| `v_dashboard` | Vista completa con variación diaria |
| `bcrp_pipeline_log` | Historial de cada ejecución |

### Queries útiles directamente en Supabase SQL Editor:

```sql
-- Últimos 10 días tipo de cambio
SELECT * FROM v_tipo_cambio LIMIT 10;

-- Spread bono Perú vs Tesoro USA
SELECT fecha,
       bono_10y_usd,
       tesoro_usa_30y,
       ROUND(bono_10y_usd - tesoro_usa_30y, 3) AS spread
FROM v_tasas
ORDER BY fecha DESC LIMIT 30;

-- Ver cuándo corrió el pipeline por última vez
SELECT * FROM bcrp_pipeline_log ORDER BY ejecutado DESC LIMIT 5;
```

---

## 🗂 Series incluidas

| Código | Indicador | Unidad |
|--------|-----------|--------|
| PD04638PD | TC Interbancario USD/PEN - Venta | S/ por US$ |
| PD04643PD | TC 11:00 AM - Compra | S/ por US$ |
| PD04644PD | TC 11:00 AM - Venta | S/ por US$ |
| PD04646PD | TC Cierre Venta 01:30 PM | S/ por US$ |
| PD04648PD | TC Euro/PEN - Venta | S/ por EUR |
| PD12301MD | Tasa Referencia BCRP | % |
| PD31894DD | Bono Soberano Perú 10Y (USD) | % |
| PD31893DD | Bono Soberano Perú 10Y (S/) | % |
| PD04708XD | EMBIG América Latina | pbs |
| PD04694MD | BVL Índice General - Var% | % |
| PD04720XD | Tesoro EE.UU. 30 años | % |
| PD04719XD | Tesoro EE.UU. 10 años | % |

---

## 🔄 Programación

- **Automático**: Lunes a viernes a las **6:00 AM Lima** (11:00 UTC)
- **Manual**: GitHub → Actions → Run workflow (cuando quieras)
- **Incremental**: Solo inserta datos nuevos, nunca duplica

---

## ➕ Agregar más series del BCRP

1. Buscar el código en [estadisticas.bcrp.gob.pe](https://estadisticas.bcrp.gob.pe)
2. Agregar al diccionario `SERIES` en `scripts/bcrp_fetch.py`:
   ```python
   "PN01273PM": {"nombre": "Inflacion IPC 12m", "unidad": "%", "categoria": "precios"},
   ```
3. Hacer commit — el siguiente run ya lo incluirá.

---

## 🔧 Estructura del proyecto

```
bcrp-pipeline/
├── .github/
│   └── workflows/
│       └── bcrp_daily.yml     ← Schedule automático
├── scripts/
│   └── bcrp_fetch.py          ← Lógica principal
├── requirements.txt
└── README.md
```

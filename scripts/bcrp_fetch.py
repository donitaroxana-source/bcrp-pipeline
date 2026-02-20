"""
BCRP → Supabase (PostgreSQL) Pipeline
Corre automáticamente vía GitHub Actions cada día a las 6am Lima
"""

import os
import time
import logging
from datetime import datetime

import requests
import pandas as pd
from sqlalchemy import create_engine, text

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bcrp")

# ─── Configuración ────────────────────────────────────────────
BCRP_API = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api"

SERIES = {
    "PD04638PD": {"nombre": "TC Interbancario USD/PEN - Venta",       "unidad": "S/ por US$", "categoria": "tipo_cambio"},
    "PD04643PD": {"nombre": "TC 11:00 AM USD/PEN - Compra",           "unidad": "S/ por US$", "categoria": "tipo_cambio"},
    "PD04644PD": {"nombre": "TC 11:00 AM USD/PEN - Venta",            "unidad": "S/ por US$", "categoria": "tipo_cambio"},
    "PD04646PD": {"nombre": "TC Cierre Venta 01:30 PM USD/PEN",       "unidad": "S/ por US$", "categoria": "tipo_cambio"},
    "PD04648PD": {"nombre": "TC Euro/PEN - Venta",                    "unidad": "S/ por EUR", "categoria": "tipo_cambio"},
    "PD12301MD": {"nombre": "Tasa Referencia BCRP",                   "unidad": "%",          "categoria": "politica_monetaria"},
    "PD31894DD": {"nombre": "Bono Soberano Peru 10Y (en USD)",        "unidad": "%",          "categoria": "bonos"},
    "PD31893DD": {"nombre": "Bono Soberano Peru 10Y (en S/)",         "unidad": "%",          "categoria": "bonos"},
    "PD04708XD": {"nombre": "EMBIG America Latina - Spread",          "unidad": "pbs",        "categoria": "riesgo"},
    "PD04694MD": {"nombre": "BVL Indice General Bursatil - Var%",     "unidad": "%",          "categoria": "mercado"},
    "PD04720XD": {"nombre": "Tesoro EE.UU. 30 anos",                  "unidad": "%",          "categoria": "internacional"},
    "PD04719XD": {"nombre": "Tesoro EE.UU. 10 anos",                  "unidad": "%",          "categoria": "internacional"},
}


# ─── Helpers ──────────────────────────────────────────────────
def get_rango():
    """Devuelve (desde, hasta) para el fetch — últimos 7 días de buffer."""
    now = datetime.now()
    # Siempre jalamos el mes actual y el anterior como buffer
    if now.month == 1:
        desde = f"{now.year - 1}-12"
    else:
        desde = f"{now.year}-{now.month - 1}"
    hasta = f"{now.year}-{now.month}"
    return desde, hasta


def fetch_serie(codigo: str, desde: str, hasta: str) -> pd.DataFrame:
    url = f"{BCRP_API}/{codigo}/json/{desde}/{hasta}"
    log.info(f"  → GET {codigo} ({desde} a {hasta})")

    for intento in range(1, 4):
        try:
            r = requests.get(url, timeout=30)
            r.raise_for_status()
            data = r.json()
            break
        except Exception as e:
            log.warning(f"    Intento {intento}/3: {e}")
            if intento == 3:
                return pd.DataFrame()
            time.sleep(2 ** intento)

    periods = data.get("periods", [])
    if not periods:
        log.warning(f"    {codigo}: sin datos")
        return pd.DataFrame()

    rows = []
    for p in periods:
        try:
            val = float(p["values"][0])
        except (TypeError, ValueError):
            val = None
        rows.append({"periodo_bcrp": p["name"], "valor": val})

    df = pd.DataFrame(rows)
    df["codigo"]        = codigo
    df["descargado_en"] = datetime.utcnow()
    df["fecha"]         = pd.to_datetime(df["periodo_bcrp"], dayfirst=True, errors="coerce")

    meta = SERIES.get(codigo, {})
    df["nombre"]    = meta.get("nombre", codigo)
    df["unidad"]    = meta.get("unidad", "")
    df["categoria"] = meta.get("categoria", "")

    df = df.dropna(subset=["fecha", "valor"])
    log.info(f"    {len(df)} registros válidos")
    return df


# ─── Base de datos ────────────────────────────────────────────
SETUP_SQL = """
CREATE TABLE IF NOT EXISTS bcrp_series (
    codigo      TEXT PRIMARY KEY,
    nombre      TEXT NOT NULL,
    unidad      TEXT,
    categoria   TEXT,
    creado_en   TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bcrp_datos (
    id             BIGSERIAL PRIMARY KEY,
    codigo         TEXT NOT NULL REFERENCES bcrp_series(codigo),
    fecha          DATE NOT NULL,
    periodo_bcrp   TEXT,
    valor          DOUBLE PRECISION,
    descargado_en  TIMESTAMPTZ,
    UNIQUE (codigo, fecha)
);

CREATE INDEX IF NOT EXISTS idx_bcrp_datos_fecha  ON bcrp_datos(fecha DESC);
CREATE INDEX IF NOT EXISTS idx_bcrp_datos_codigo ON bcrp_datos(codigo);

CREATE OR REPLACE VIEW v_tipo_cambio AS
SELECT
    fecha,
    MAX(CASE WHEN codigo = 'PD04638PD' THEN valor END) AS tc_interbancario_venta,
    MAX(CASE WHEN codigo = 'PD04643PD' THEN valor END) AS tc_11am_compra,
    MAX(CASE WHEN codigo = 'PD04644PD' THEN valor END) AS tc_11am_venta,
    MAX(CASE WHEN codigo = 'PD04646PD' THEN valor END) AS tc_cierre_venta,
    MAX(CASE WHEN codigo = 'PD04648PD' THEN valor END) AS tc_euro_venta
FROM bcrp_datos
WHERE codigo IN ('PD04638PD','PD04643PD','PD04644PD','PD04646PD','PD04648PD')
GROUP BY fecha ORDER BY fecha DESC;

CREATE OR REPLACE VIEW v_tasas AS
SELECT
    fecha,
    MAX(CASE WHEN codigo = 'PD12301MD' THEN valor END) AS tasa_referencia_bcrp,
    MAX(CASE WHEN codigo = 'PD31894DD' THEN valor END) AS bono_10y_usd,
    MAX(CASE WHEN codigo = 'PD31893DD' THEN valor END) AS bono_10y_sol,
    MAX(CASE WHEN codigo = 'PD04720XD' THEN valor END) AS tesoro_usa_30y,
    MAX(CASE WHEN codigo = 'PD04719XD' THEN valor END) AS tesoro_usa_10y,
    MAX(CASE WHEN codigo = 'PD04708XD' THEN valor END) AS embig_latam_pbs,
    MAX(CASE WHEN codigo = 'PD04694MD' THEN valor END) AS bvl_var_pct
FROM bcrp_datos
GROUP BY fecha ORDER BY fecha DESC;

CREATE OR REPLACE VIEW v_dashboard AS
SELECT
    d.fecha,
    s.categoria,
    d.codigo,
    s.nombre,
    d.valor,
    s.unidad,
    LAG(d.valor) OVER (PARTITION BY d.codigo ORDER BY d.fecha) AS valor_anterior,
    d.valor - LAG(d.valor) OVER (PARTITION BY d.codigo ORDER BY d.fecha) AS variacion,
    ROUND(
        ((d.valor / NULLIF(LAG(d.valor) OVER (PARTITION BY d.codigo ORDER BY d.fecha), 0)) - 1) * 100,
        4
    ) AS variacion_pct
FROM bcrp_datos d
JOIN bcrp_series s ON s.codigo = d.codigo
ORDER BY d.fecha DESC, s.categoria;
"""


def setup_db(engine):
    with engine.connect() as conn:
        for stmt in [s.strip() for s in SETUP_SQL.split(";") if s.strip()]:
            try:
                conn.execute(text(stmt))
            except Exception as e:
                log.debug(f"DDL: {e}")
        conn.commit()
    log.info("✓ Tablas y vistas listas")


def upsert(engine, df: pd.DataFrame) -> int:
    catalog = df[["codigo","nombre","unidad","categoria"]].drop_duplicates("codigo")
    nuevas = 0

    with engine.connect() as conn:
        # Catálogo
        for _, r in catalog.iterrows():
            conn.execute(text("""
                INSERT INTO bcrp_series (codigo, nombre, unidad, categoria)
                VALUES (:codigo, :nombre, :unidad, :categoria)
                ON CONFLICT (codigo) DO UPDATE
                SET nombre=EXCLUDED.nombre, unidad=EXCLUDED.unidad, categoria=EXCLUDED.categoria
            """), r.to_dict())

        # Datos
        cols = ["codigo","fecha","periodo_bcrp","valor","descargado_en"]
        for _, r in df[cols].iterrows():
            row = r.to_dict()
            row["fecha"] = pd.Timestamp(row["fecha"]).date().isoformat()
            row["descargado_en"] = str(row["descargado_en"])
            try:
                result = conn.execute(text("""
                    INSERT INTO bcrp_datos (codigo, fecha, periodo_bcrp, valor, descargado_en)
                    VALUES (:codigo, :fecha, :periodo_bcrp, :valor, :descargado_en)
                    ON CONFLICT (codigo, fecha) DO NOTHING
                """), row)
                nuevas += result.rowcount
            except Exception as e:
                log.debug(f"Skip {row['codigo']} {row['fecha']}: {e}")
        conn.commit()

    return nuevas


def log_run(engine, series_ok: int, filas: int, error: str = None):
    """Registra cada ejecución del pipeline."""
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS bcrp_pipeline_log (
                id          BIGSERIAL PRIMARY KEY,
                ejecutado   TIMESTAMPTZ DEFAULT NOW(),
                series_ok   INT,
                filas_nuevas INT,
                error       TEXT
            )
        """))
        conn.execute(text("""
            INSERT INTO bcrp_pipeline_log (series_ok, filas_nuevas, error)
            VALUES (:series_ok, :filas, :error)
        """), {"series_ok": series_ok, "filas": filas, "error": error})
        conn.commit()
    log.info(f"✓ Log registrado: {series_ok} series, {filas} filas nuevas")


# ─── Main ─────────────────────────────────────────────────────
def main():
    db_url = os.environ.get("SUPABASE_DB_URL")
    if not db_url:
        raise ValueError("Falta variable de entorno SUPABASE_DB_URL")

    log.info("=" * 50)
    log.info("  BCRP Pipeline — inicio")
    log.info(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("=" * 50)

    engine = create_engine(db_url, pool_pre_ping=True)
    setup_db(engine)

    desde, hasta = get_rango()
    log.info(f"Rango: {desde} → {hasta}")

    frames = []
    ok = 0
    for codigo in SERIES:
        df = fetch_serie(codigo, desde, hasta)
        if not df.empty:
            frames.append(df)
            ok += 1
        time.sleep(0.5)

    if not frames:
        log_run(engine, 0, 0, "Sin datos del BCRP")
        raise RuntimeError("No se obtuvo ningún dato del BCRP")

    todos = pd.concat(frames, ignore_index=True)
    nuevas = upsert(engine, todos)
    log_run(engine, ok, nuevas)

    log.info(f"\n✓ {ok}/{len(SERIES)} series · {nuevas} filas nuevas insertadas")


if __name__ == "__main__":
    main()

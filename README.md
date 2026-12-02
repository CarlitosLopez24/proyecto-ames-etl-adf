# Proyecto Ames: ETL con Azure Data Factory

Proyecto final de Ingeniería de Datos I, Maestría en Ciencia de Datos, Universidad Icesi (2026-2).

**Equipo E8 «El grupito»:** Juan David Loango, Jose Manuel Vallejo y Carlos Eduardo Lopez Urbais.

El proceso integra en Azure Data Factory las tres fuentes del conjunto de viviendas de Ames (un CSV, una base PostgreSQL en Neon y una base MongoDB Atlas) y genera `salida.csv`: 2930 propiedades y 81 columnas, con el formato del ejemplo de salida del curso.

**Reporte del proyecto:** [`reporte/Reporte_Proyecto_Ames_E8.pdf`](reporte/Reporte_Proyecto_Ames_E8.pdf)

## Arquitectura

```
MongoDB Atlas ──Copy (pl_extraer_mongo)──► bronze/mongo/*.csv ─┐
PostgreSQL en Neon ────────────────────────────────────────────┼──► df_ames (Data Flow) ──► gold/salida.csv
AmesProperty.csv en raw/ ──────────────────────────────────────┘
                         todo orquestado por pl_ames
```

- **Almacenamiento:** cuenta `stamesclopez`, contenedor `ames`, con las zonas `raw/`, `bronze/mongo/` y `gold/`.
- **pl_extraer_mongo:** 4 actividades Copy, una por colección (garage, pool, bsmt, misc). El conector de MongoDB Atlas solo admite Copy, por eso Mongo pasa por bronze.
- **df_ames:** 10 fuentes y 38 transformaciones: llaves por fuente, agregado de floordetail, 5 Lookups contra los catálogos, 7 left joins sobre PID, una columna derivada con las reglas de negocio y un select con los 81 nombres finales.
- **pl_ames:** ejecuta `pl_extraer_mongo` y, si termina bien, `df_ames`.

## Contenido del repositorio

| Carpeta | Qué hay |
| --- | --- |
| `adf/pipeline/` | JSON de `pl_ames` y `pl_extraer_mongo` |
| `adf/dataflow/` | JSON de `df_ames` y su script (`df_ames.dfs`), que se lee más fácil |
| `adf/dataset/` | Los 15 conjuntos de datos |
| `adf/linkedService/` | NeonConn, MongoConn y BlobConn, **sin cadenas de conexión** |
| `notebook/` | `revision_salida.ipynb` (notebook de revisión, ya ejecutado) y `verificar_contra_fuentes.py` |
| `datos/` | `salida.csv` generado por ADF y el ejemplo de salida del curso |
| `evidencia/` | Capturas del Data Flow, del pipeline y de las ejecuciones |
| `reporte/` | Reporte del proyecto en PDF |

## Transformaciones

| Regla | Cómo se hizo en ADF |
| --- | --- |
| Gr Liv Area = 1st Flr SF + 2nd Flr SF + Low Qual Fin SF | Columna derivada |
| Full Bath, Half Bath y Bedroom AbvGr por propiedad | Aggregate de floordetail por pid |
| Mo Sold y Yr Sold | `month()` y `year()` sobre Sale Date |
| Year Remod/Add vacío → Year Built | `iifNull()` |
| Exter Qual, Exter Cond, Heating QC, Kitchen Qual y MS Zoning | Lookup contra typequality y mszoning |
| Central Air | Booleano a Y / N |
| Datos faltantes | «NA» en texto y 0 en números |
| Neighborhood, Condition 1, Condition 2 y Lot Shape (opcionales) | `case()` de descripción a código |

## Validación

- `notebook/revision_salida.ipynb`: **44 de 44 pruebas aprobadas** (dimensiones, nulos, nombres, transformaciones, calidad, Mongo y comparación con el ejemplo de salida).
- `notebook/verificar_contra_fuentes.py`: recalcula cada columna desde los scripts SQL, los JSON de Mongo y el CSV del curso, y compara celda por celda: **0 diferencias**.

Para correr el notebook:

```bash
pip install pandas jupyter
cd notebook
jupyter notebook revision_salida.ipynb
```

Las pruebas contra Neon y Mongo son opcionales y leen las credenciales de variables de entorno (`NEON_URI`, `MONGO_URI`) o la carpeta de fuentes del curso (`FUENTES_DIR`). Ninguna credencial está escrita en el repositorio.

## Cómo importar los objetos en otra factoría

1. Crear los servicios vinculados NeonConn, MongoConn y BlobConn con las credenciales propias (Neon exige SSL).
2. En ADF Studio, crear cada dataset, el data flow y los pipelines, y pegar el JSON correspondiente en la vista de código (`{}`).
3. Subir `AmesProperty.csv` a `ames/raw/` y ejecutar `pl_ames` con «Desencadenar ahora».

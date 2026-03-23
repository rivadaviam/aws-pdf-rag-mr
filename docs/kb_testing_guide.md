# Guía de Pruebas de Knowledge Base

Este documento explica cómo usar el script de pruebas para validar la calidad de la Knowledge Base.

## Script de Pruebas

El script `scripts/test_kb_queries.py` ejecuta un conjunto de consultas de prueba contra la Bedrock Knowledge Base y genera reportes de evaluación.

## Requisitos

- Python 3.8+
- AWS CLI configurado con credenciales válidas
- Permisos para acceder a Bedrock Knowledge Base
- Terraform outputs disponibles (o KB ID manual)

## Uso Básico

### Ejecución Simple

```bash
cd /path/to/project
python3 scripts/test_kb_queries.py
```

El script:
1. Obtiene automáticamente el KB ID desde Terraform outputs
2. Ejecuta todas las consultas de prueba
3. Guarda los resultados en `test_results/`
4. Genera un reporte en Markdown

### Modos de Evaluación

El script ofrece dos modos de evaluación:

#### 1. Modo Automático (Recomendado)
- Evalúa automáticamente usando métricas:
  - **Relevancia**: Basada en el score promedio de los resultados
  - **Precisión**: Basada en el score y número de resultados
  - **Completitud**: Basada en número de resultados y longitud del contenido
- Más rápido, ideal para pruebas regulares
- Selecciona opción `2` cuando se te pregunte

#### 2. Modo Interactivo
- Te permite evaluar manualmente cada resultado
- Pide tu opinión sobre relevancia, precisión y completitud (escala 1-5)
- Más lento pero más preciso
- Selecciona opción `1` cuando se te pregunte

## Estructura de Consultas

Las consultas están organizadas en categorías:

- **comandos_basicos**: Comandos fundamentales y sintaxis
- **configuracion_interfaces**: Configuración de interfaces de red
- **vlans**: Configuración de VLANs
- **qos**: Quality of Service
- **monitoreo**: Comandos de monitoreo y troubleshooting
- **ejemplos**: Consultas que buscan ejemplos específicos
- **parametros**: Parámetros y opciones de comandos
- **conceptos**: Conceptos técnicos y explicaciones

## Resultados

### Archivos Generados

Después de ejecutar el script, encontrarás:

1. **`test_results/kb_test_results_YYYYMMDD_HHMMSS.json`**
   - Resultados completos en formato JSON
   - Incluye todas las consultas, resultados y evaluaciones
   - Útil para análisis posterior o integración con otras herramientas

2. **`test_results/kb_test_results_YYYYMMDD_HHMMSS_report.md`**
   - Reporte legible en Markdown
   - Resumen general y estadísticas por categoría
   - Lista de consultas problemáticas

### Estructura del JSON

```json
{
  "timestamp": "2026-01-12T23:00:00",
  "total_queries": 30,
  "successful_queries": 29,
  "failed_queries": 1,
  "queries": [
    {
      "query": "¿Cuál es la sintaxis del comando show?",
      "category": "comandos_basicos",
      "num_results": 5,
      "success": true,
      "results": [
        {
          "rank": 1,
          "score": 0.85,
          "content_preview": "...",
          "content_length": 450,
          "s3_uri": "s3://...",
          "metadata": {...}
        }
      ],
      "evaluation": {
        "relevance_score": 4.2,
        "accuracy_score": 4.0,
        "completeness_score": 3.8,
        "notes": "..."
      }
    }
  ]
}
```

## Interpretación de Resultados

### Métricas de Evaluación

- **Relevancia (1-5)**: ¿Los resultados son relevantes para la consulta?
  - 5: Perfectamente relevantes
  - 3: Parcialmente relevantes
  - 1: No relevantes

- **Precisión (1-5)**: ¿La información es correcta y precisa?
  - 5: Completamente precisa
  - 3: Mayormente precisa con algunos errores menores
  - 1: Información incorrecta

- **Completitud (1-5)**: ¿La respuesta cubre todos los aspectos de la consulta?
  - 5: Respuesta completa
  - 3: Respuesta parcial
  - 1: Respuesta incompleta o insuficiente

### Análisis del Reporte

El reporte Markdown incluye:

1. **Resumen General**
   - Total de consultas ejecutadas
   - Tasa de éxito/fallo
   - Porcentajes

2. **Estadísticas por Categoría**
   - Número de consultas por categoría
   - Tasa de éxito por categoría
   - Promedios de evaluación por categoría

3. **Consultas Problemáticas**
   - Lista de consultas que fallaron o no encontraron resultados
   - Útil para identificar áreas de mejora

## Mejores Prácticas

### Ejecución Regular

Ejecuta las pruebas después de:
- Ingestionar nuevos documentos
- Cambiar la configuración de chunking
- Modificar metadata
- Actualizar el índice de S3 Vectors

### Análisis de Resultados

1. **Revisa el reporte Markdown** para un resumen rápido
2. **Examina el JSON** para análisis detallado
3. **Identifica patrones**: ¿Alguna categoría consistentemente obtiene bajas calificaciones?
4. **Investiga consultas problemáticas**: ¿Por qué fallaron?

### Mejora Continua

- Si encuentras consultas que deberían funcionar pero no lo hacen, considera:
  - Ajustar el chunking para preservar mejor el contexto
  - Mejorar la metadata para facilitar la recuperación
  - Revisar si el contenido está correctamente indexado

## Ejemplos de Uso

### Ejecución Rápida (Automático)

```bash
python3 scripts/test_kb_queries.py
# Selecciona opción 2 cuando se te pregunte
```

### Evaluación Detallada (Interactivo)

```bash
python3 scripts/test_kb_queries.py
# Selecciona opción 1 cuando se te pregunte
# Evalúa cada resultado manualmente
```

### Con KB ID Manual

Si Terraform no está disponible:

```bash
python3 scripts/test_kb_queries.py
# Cuando pida el KB ID, ingrésalo manualmente
```

## Troubleshooting

### Error: "No se pudo obtener KB ID de Terraform"

**Solución**: Ingresa el KB ID manualmente cuando se te solicite. Puedes obtenerlo con:
```bash
cd terraform
terraform output knowledge_base_id
```

### Error: "AccessDenied" o permisos

**Solución**: Verifica que tus credenciales AWS tengan permisos para:
- `bedrock:Retrieve` en la Knowledge Base
- Acceso al S3 bucket donde están los chunks

### Error: "KnowledgeBaseNotFound"

**Solución**: Verifica que el KB ID sea correcto y que la Knowledge Base exista en la región correcta (us-east-1 por defecto).

### No se encuentran resultados

**Posibles causas**:
- La ingestión no se completó correctamente
- Los chunks no están en el prefijo esperado (`processed/`)
- El data source no está configurado correctamente

**Solución**: Verifica el estado de la ingestión:
```bash
aws bedrock-agent list-ingestion-jobs \
  --knowledge-base-id <KB_ID> \
  --data-source-id <DS_ID>
```

## Personalización

### Agregar Consultas Personalizadas

Edita `scripts/test_kb_queries.py` y modifica el diccionario `TEST_QUERIES`:

```python
TEST_QUERIES = {
    "mi_categoria": [
        "Mi consulta personalizada 1",
        "Mi consulta personalizada 2",
    ],
    # ... otras categorías
}
```

### Cambiar Número de Resultados

Modifica el parámetro `num_results` en la función `test_query()`:

```python
result = test_query(bedrock_client, kb_id, query, category, num_results=10)
```

### Cambiar Región

Modifica la variable `REGION` al inicio del script:

```python
REGION = "us-west-2"  # Cambia según tu región
```

## Integración con CI/CD

Puedes integrar el script en tu pipeline:

```bash
# Ejecutar pruebas
python3 scripts/test_kb_queries.py

# Verificar que no haya fallos críticos
python3 -c "
import json
import sys
from pathlib import Path

results_dir = Path('test_results')
latest = max(results_dir.glob('kb_test_results_*.json'), key=lambda p: p.stat().st_mtime)
data = json.load(open(latest))

failed = data['failed_queries']
if failed > 0:
    print(f'ERROR: {failed} consultas fallaron')
    sys.exit(1)
"
```

## Próximos Pasos

Después de ejecutar las pruebas:

1. **Revisa el reporte** para identificar áreas de mejora
2. **Analiza consultas problemáticas** y determina la causa
3. **Ajusta el procesamiento** si es necesario (chunking, metadata, etc.)
4. **Re-ejecuta las pruebas** para validar mejoras
5. **Documenta cambios** en el README o changelog

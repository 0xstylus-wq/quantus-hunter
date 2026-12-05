---
name: reproducir-estrategia
description: Reproducir una regla registrada sobre un snapshot y conciliar sus resultados con la publicación.
---
Entrada: ficha habilitada, plan versionado y directorio de snapshot. Ejecutá `python3 -m lab.research PLAN SNAPSHOT` en el checkout aprobado. El runner calcula primero la base. Compará patrimonio final, CAGR, drawdown y operaciones contra su referencia en results.json y original.json.gz. Para explicar divergencias fijá comisión, efectivo, universo, ventana y precio de ejecución antes de atribuirlas a la señal. Ejemplo: un retorno bruto y uno neto requieren dos comparaciones separadas. Entregá regla, hashes, diferencias y casos abiertos.

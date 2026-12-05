---
name: proponer-mejora
description: Prerregistrar variantes y evaluar una hipótesis de mejora del CAGR neto con riesgo comparable.
---
Entrada: réplica y diagnóstico de la regla base. Escribí hipótesis, parámetro cambiado y predicción medible (lower_turnover o lower_drawdown) antes de ejecutar. Usá el directorio de estado acumulado del servidor para todas las rondas. La selección por CAGR en entrenamiento queda persistida antes de puntuar cada ventana. Publicá también intentos descartados, fallidos, intervalos y predicciones incumplidas. Un mejor CAGR con mayor rotación refuta una predicción de menor rotación. Si la última ventana califica, congelá con `python3 -m lab.paper freeze CARPETA_CORRIDA lock.json`; cada snapshot nuevo se valúa con `python3 -m lab.paper mark lock.json SNAPSHOT paper.json.gz`. Para cambiar el evaluador, prepará un PR del método.

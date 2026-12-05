# Pilotos históricos y despliegue

El cruce 10/200 se estudió en SPY. La estrategia dual momentum se reprodujo primero sobre sus cuatro ETFs originales. La extensión a diez ETFs sirve para medir el efecto de ampliar el universo. La primera ronda se conserva en history. En la segunda ronda se corrigieron la composición inicial de la referencia de riesgo y el anclaje de las fechas de rebalanceo a la aparición de IWM para la réplica original. Se repitieron las mismas hipótesis.

| Piloto | Cambio prerregistrado | Informe |
|---|---|---|
| Cruce SPY | Confirmar dos cierres consecutivos | [Resultados](results/gc10x200_spy_deathcross/informe.md) |
| Rotación 4 ETFs | Ranking de 189 ruedas frente a 126 | [Resultados](results/dual_momentum_126/informe.md) |
| Rotación 10 ETFs | Misma predicción sobre universo ampliado | [Resultados](results/dual_momentum_126_ampliado/informe.md) |

Las nueve comparaciones por ventana de la segunda ronda quedaron inconclusas. En la extensión a diez ETFs, la variante superó en CAGR a la canasta pasiva en las tres ventanas, pero todos los intervalos pareados incluyeron cero. Ninguna variante califica para iniciar seguimiento según el criterio congelado.

## En el servidor

Tras el merge, fijar el commit en el checkout. En el primer despliegue ejecutar `python3 research/restore_history.py --state /ruta/persistente/lab` para importar límites, elecciones y auditoría acumulada. Las rondas siguientes deben continuar desde 3. Usar esa misma ruta para todo el servidor.

Ejemplo de reproducción exacta con el snapshot versionado:

```sh
python3 -m lab.research research/pilots/dual_momentum_126.json data/snapshots/f17f301e51ad1f3360f95808a22e5d1b843f28ad4b276c7bafc4387e1393efae --state /ruta/persistente/lab
```

Los libros son archivos JSON comprimidos con gzip. Cada carpeta contiene el plan con sus fuentes, hash del método y snapshot, selección anterior a cada ventana, informe y métricas. Las fechas prospectivas deben ser posteriores al congelamiento real. Los comandos para datos, diagnósticos y nuevas hipótesis están en [QWEN.md](../QWEN.md).

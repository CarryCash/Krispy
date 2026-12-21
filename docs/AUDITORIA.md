# Auditoría del proyecto

Fecha: 19 de diciembre de 2026. Estado auditado: el prototipo "El jugador fantasma", **antes** de las correcciones de unidades y calibración (esas correcciones se registran al final).

Cada afirmación lleva una marca:
- **[Comprobado]**: lo verifiqué leyendo el código o ejecutándolo.
- **[Supuesto]**: es una inferencia o algo que no he verificado.

## 1. Arquitectura actual

**[Comprobado]** Aplicación de tres capas, unas 1.300 líneas de código propio:

```
StatsBomb Open Data (GitHub, vía statsbombpy)
   │  datos.py: descarga y guarda en caché en archivos pickle (backend/data/, ~1,1 GB)
   ▼
Paquete fantasma (Python)
   geometria.py   → distancias, destino intentado, punto de pérdida
   xt.py          → valor de zona (Expected Threat)
   modelo_pase.py → probabilidad de que un pase llegue
   analisis.py    → combina todo y elige el fantasma
   ▼
entrenar.py / evaluar.py   → entrenan y evalúan, guardan en backend/modelos/
api.py (FastAPI, REST)     → análisis por partido, guardado en memoria (lru_cache)
   ▼
frontend/ (React + TypeScript + Vite) → lista de jugadas, cancha SVG, panel de detalle, tabla
```

- No hay base de datos: los datos son archivos pickle y los resultados viven en la memoria del proceso de la API.
- No hay autenticación, ni contenedores, ni integración continua.
- El notebook `01_ecuador_mundial_2022.ipynb` es una versión anterior, independiente del paquete.

## 2. Tecnologías utilizadas

| Capa | Tecnología | Versión | Estado |
|---|---|---|---|
| Datos | statsbombpy, pandas, numpy | pandas 2.3, numpy 2.2 | [Comprobado] |
| Modelos | scikit-learn (regresión logística), joblib | 1.7 | [Comprobado] |
| API | FastAPI + uvicorn | 0.116 | [Comprobado] |
| Interfaz | React 19, TypeScript, Vite | según `package.json` | [Comprobado] |
| Visualización del notebook | mplsoccer, matplotlib | — | [Comprobado] |

No se usan PyTorch, YOLO, OpenCV, PostgreSQL, Redis, WebSockets ni Docker. **[Comprobado]**

## 3. Funcionalidades realmente implementadas

| Función | Estado |
|---|---|
| Descarga y caché de 198 partidos (Mundial 2022, Euro 2020 y 2024, Copa América 2024) | Real [Comprobado] |
| Valor de zona xT aprendido de 715.000 eventos | Real [Comprobado] |
| Modelo de probabilidad de pase con datos 360 (166 partidos) | Real [Comprobado] |
| Valor de cada opción con riesgo de pérdida | Real, con un punto de pérdida estimado geométricamente [Comprobado] |
| Fantasma: mejor compañero visible contra el pase real | Real [Comprobado] |
| Explicación por variable de cada probabilidad | Real (contribuciones de la regresión) [Comprobado] |
| Interfaz: 3 partidos de Ecuador, filtros, acercamiento, mapa xT, tabla de jugadores | Real [Comprobado en el navegador] |
| Evaluación con referencias simples, validación temporal y por partido | Real [Comprobado] |
| Motor B (predicción de partidos) | **No existe** |
| Motor C, salvo el fantasma y una tabla por jugador | **No existe** |
| Visión computacional, tracking, velocidad, pose, datos en vivo | **No existe** |
| Pruebas automatizadas | **No existen** |

Nada de lo que muestra la interfaz es simulado: todos los números salen de los modelos. **[Comprobado]**

## 4. Modelos existentes y su metodología

**Modelo de pase [Comprobado]**
- **Qué es:** regresión logística con 6 variables: largo, rival más cerca de la línea, rival más cerca del receptor, rivales en la línea, rivales cerca del receptor y avance. Logaritmo en el largo y en las distancias; estandarización.
- **Etiqueta:** si el pase se completó.
- **Destino:** posición del receptor en la foto del momento del pase. Para los pases fallidos, se estima como el compañero que estaba en la dirección del pase.
- **Evaluación:** validación cruzada por partido; prueba temporal (entrena con la Euro 2020 y el Mundial 2022, prueba con la Euro 2024); partidos de Ecuador no vistos. Comparado con dos referencias: sin modelo y solo el largo del pase.
- **Resultados:**

  | Prueba | AUC | Brier | Referencia "solo largo" |
  |---|---|---|---|
  | Por partido | 0,876 | 0,092 | AUC 0,58 |
  | Temporal | 0,889 | 0,085 | AUC 0,60 |
  | Ecuador | 0,853 | 0,109 | AUC 0,56 |

- **Calibración:** error medio de unos 3 puntos, pesimista en los extremos.

**xT [Comprobado]:** grilla de 16 × 12 con el método de Karun Singh: probabilidad de tiro y de gol, más transiciones por pases completos y conducciones. 50 iteraciones. **No tiene evaluación propia.**

**Fantasma [Comprobado]**
- **Valor de una opción** = P(llega) × xT(destino) − P(se pierde) × xT del rival desde el punto de pérdida.
- **Regla:** hay fantasma si el mejor compañero supera al real por al menos 0,01.
- **El margen de 0,01 es arbitrario:** no se eligió con datos.

## 5. Calidad y procedencia de los datos

- **Fuente única:** StatsBomb Open Data. Licencia no comercial, con obligación de citar a StatsBomb. **[Supuesto]**: hay que leer los términos exactos antes de cualquier uso comercial o de publicación.
- **Datos 360:** solo jugadores visibles en la cámara y sin identidad de los compañeros; una foto por evento, no tracking continuo. **[Comprobado]**
- **Ecuador:** 3 partidos con 360 (unos 1.000 pases de Ecuador). **No hay datos de la LigaPro.** **[Comprobado]**
- **Unidades:** las coordenadas de StatsBomb (120 × 80) **no son metros**, pero las variables y la interfaz las presentaban como metros. **[Comprobado]** (se corrige en este mismo trabajo).
- **Sesgo de selección:** son torneos internacionales de selecciones. **[Supuesto]**: el modelo puede no transferirse igual a la LigaPro (otro ritmo y otra calidad).

## 6. Problemas técnicos detectados

| # | Problema | Gravedad | Estado |
|---|---|---|---|
| 1 | Unidades de StatsBomb presentadas como metros | Media | Corregido |
| 2 | Probabilidades sin calibrar (error de ~3 puntos, peor en extremos) | Media | Corregido |
| 3 | No hay pruebas automatizadas | Media | Corregido (21 pruebas) |
| 12 | Sesgo de selección: el modelo de pase solo aprende de pases intentados y se aplica a opciones no elegidas | Media | Mitigado: la validación no lo invalida; sigue presente |
| 4 | Margen del fantasma (0,01) arbitrario | Media | Revisado con datos: se mantiene |
| 5 | El fantasma no se valida contra resultados (¿elegir mejor genera más xG?) | Alta | Hecho (`validar_fantasma.py`) |
| 6 | El destino de los pases fallidos es heurístico | Media | Mejorado: medido con cortes simulados (83% → 91% de acierto); sigue siendo una estimación |
| 7 | La explicación usa la regresión antes de calibrar | Baja | Documentado |
| 8 | `@app.on_event("startup")` está obsoleto en FastAPI | Baja | Corregido (`lifespan`) |
| 9 | Caché en pickle: frágil entre versiones de pandas | Baja | Mitigado: si no se puede leer, se borra y se vuelve a descargar |
| 10 | Notebook v0 con unidades y lógica viejas | Baja | Marcado como no mantenido |
| 11 | Las rutas de la API solo aceptan partidos de Ecuador del Mundial | Baja | Por diseño en esta fase |

Hallazgos ya corregidos antes de esta auditoría: una fuga de datos (el destino de los pases fallidos era el punto donde los cortaron) y una asimetría que infló el AUC de 0,876 a 0,896. **[Comprobado]**

## 7. Riesgos de escalabilidad

- **Memoria:** cada partido analizado se guarda en la memoria del proceso (hasta 16). Con muchos usuarios o partidos hará falta una base de datos (PostgreSQL) o una caché compartida (Redis). **[Supuesto razonable]**
- **Cómputo:** analizar un partido tarda unos segundos en la primera consulta. **[Comprobado]** Para cientos de partidos conviene precalcular por lotes.
- **Datos:** 1,1 GB en pickle para 198 partidos. Escalar a ligas completas exige un formato columnar (Parquet) y no descargar todo en cada equipo.
- **Dependencia de un solo proveedor:** todo depende de StatsBomb Open Data. La LigaPro exige otra fuente: proveedores o visión propia.
- **Visión:** el usuario no tiene GPU dedicada; procesar video exigirá GPU en la nube (Colab o Kaggle para prototipos).
- **Derechos:** para el video de la LigaPro hay que verificar los derechos de uso antes de procesarlo y publicar datos derivados. **[Supuesto]**: no está verificado.

## 8. Mejoras prioritarias

1. Unidades en metros y calibración de probabilidades, más pruebas automatizadas (este trabajo).
2. Validar el fantasma contra resultados y elegir el margen con datos.
3. Mostrar en la interfaz qué es real (compañero visible), qué es estimado (destino de un pase fallido, punto de pérdida) y qué falta (jugadores fuera de cámara).
4. Zonas de influencia (pitch control) para medir el espacio disponible.
5. Registro de predicciones (qué versión del modelo dio qué número), para el backtesting futuro.

## 9. Arquitectura objetivo

La arquitectura objetivo del proyecto: fuentes, normalización a metros en un solo lugar, motores A, B y C, y una API REST que luego pasa a WebSocket.

Decisiones propuestas:
- **Mantener React + Vite.** Next.js solo si hace falta renderizado en servidor o rutas complejas.
- **Agregar PostgreSQL** cuando entren el Motor B o la LigaPro.
- **Agregar Redis** solo si hay tiempo real.
- **Docker** cuando haya más de un servicio.
- **Para el Motor B, empezar por Poisson y Dixon-Coles** como referencias, antes de usar gradient boosting.

## 10. Roadmap técnico por fases

La hoja de ruta tiene siete fases: base sólida del fantasma, interfaz profesional, Motor B, tracking, visión, LigaPro y tiempo real. Cada fase se cierra con métricas medibles, no con demostraciones.

## Registro de cambios posteriores a la auditoría

- **Unidades a metros:** `geometria.a_metros`, conversión por tramos aplicada al leer los datos (`datos.eventos` y `datos.frames_360`). La caché en disco queda con los datos originales. La cancha de la interfaz usa medidas reglamentarias. AUC por partido: de 0,876 a 0,872.
- **Calibración isotónica:** ajustada fuera de muestra y agrupada por partido. Error de calibración en la prueba temporal: de 0,029 a 0,013; log loss de 0,277 a 0,269; el AUC no cambia.
- **Pruebas:** 21 pruebas con pytest (geometría, modelo de pase, xT y API), todas pasan.
- **Hallazgo nuevo:** con la calibración, el fantasma elige más opciones arriesgadas, y aparece un posible sesgo de selección (el modelo solo ve pases intentados). Se resolverá con la validación del fantasma.
- **Validación del fantasma contra xG:** el valor de la app se relaciona con el xG neto posterior (correlación parcial +0,043, la mejor de cuatro versiones) y los pases con fantasma terminan con 0,0065 menos de xG neto. Se mantienen la calibración y el margen de 0,01.
- **Interfaz:** marcador, línea de tiempo y procedencia de cada dato (real, estimado o sin datos).
- **Zonas de influencia:** de 3 variables candidatas, solo "control del espacio en el destino" aporta. El log loss mejora en el 85% de los partidos y el AUC temporal pasa de 0,887 a 0,891. Límite: la foto no da velocidades.
- **Pases al espacio:** experimental. Comprobación parcial: el modelo da en promedio 88% a 11.517 pases al espacio que sí se completaron. No se puede medir su calibración (faltan los fallidos).
- **Incertidumbre:** el remuestreo por partido da ±0,4 puntos (engañoso solo); el ± se combina con el error de calibración en la Euro 2024. La confianza del veredicto es una prueba de robustez.
- **Posesión:** reproducción evento por evento, con los eventos del rival reflejados.
- **Rendimiento:** el análisis de un partido va con candado (antes se calculaba hasta 3 veces en paralelo) y las 30 regresiones se calculan juntas (9 s por partido).
- **Cierre de la fase 1:** regla del destino medida (91% de acierto en cortes simulados; el AUC sube a 0,883 pero también la referencia "solo largo", ver README), `lifespan`, caché que se recupera sola, versión del modelo en `/api/info` y en el encabezado, `registro.py` para comparar versiones (29 de 1.025 veredictos cambian), aviso en el notebook v0.
- **Ranking del Mundial:** fuera de muestra con intervalos por bootstrap; Ecuador 11.º de 32 (rango 6.º–19.º; antes de valorar bien los pases altos, 8.º, rango 2.º–20.º). Spearman con la etapa alcanzada −0,35.
- **Juego contra la IA:** fotos reales, probabilidades del modelo, xG propio (AUC 0,78 contra 0,81 de StatsBomb). El encadenamiento entre fotos y las reglas son del juego y lo dice en pantalla.
- **Juego, segunda entrega:** narrador (frases + voz del navegador), pase al espacio con margen para la IA (sin margen lo elegía en el 75% de las jugadas), penales con datos reales y una regla calibrada (q = 0,77, un solo valor: por zona daba q = 0 al centro), IA de penales que aprende del historial del jugador. Sin niveles de dificultad, a pedido del usuario.
- **Evaluación de la IA del juego (evaluar_ia.py):** 0,024 goles por ataque contra 0,020 de la regla ambiciosa y 0,009 de las decisiones reales, con dados del propio modelo (circular: no prueba que decida mejor que un futbolista). La IA mira una sola jugada adelante; siguiente paso: que planifique varias (aprendizaje por refuerzo sin simulador sobre el banco), medido con este mismo simulador.
- **Hallazgo, pases altos:** el modelo general predice 60% en pases altos y llegan 45% (Brier 0,275, peor que la tasa base 0,247). Se entrenó `pase_alto.joblib` (AUC 0,73, Brier 0,204) y se usa en el juego. **Resuelto (versión 77705d1c98):** el pase real se valora con el modelo de su altura y las opciones raso o por arriba; mejora fuera de muestra la correlación con el xG posterior en +0,008 [0,004; 0,013] (validar_altura.py). En Ecuador los fantasmas pasan de 87 a 155, casi todos en sus pases altos.
- **Juego:** defensa del usuario (mover defensores ≤ 5 m, la IA recalcula con /api/juego/defender), narrador que solo habla después de una acción.
- **IA que planifica (fantasma/plan.py):** iteración de valores sobre el banco (6 pases por delante). Fuera de muestra (2 mitades por partido): 0,032 goles por ataque contra 0,024 de la IA de una jugada (+0,008 [0,007; 0,010]). Sobreajuste detectado (+0,010 dentro de muestra, +0,003 fuera sin contracción) y corregido con contracción bayesiana k = 300, elegida con otra partición. Limitación que sigue: el simulador usa las probabilidades del propio modelo.
- **xG del juego con presión y arquero:** log loss +0,0039 [0,0009; 0,0069] fuera de muestra (AUC 0,777 → 0,787); boosting no mejora con 3.670 tiros. El plan de la IA se reconstruyó con el xG nuevo. Siguiente paso posible: más tiros de StatsBomb Open Data.

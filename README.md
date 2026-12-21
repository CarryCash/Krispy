# El jugador fantasma

En cada pase, compara lo que hizo el jugador con las otras opciones que tenía, y muestra la mejor como un "fantasma".
Empezamos con el fútbol ecuatoriano: la selección de Ecuador en el Mundial 2022.

```
jugador_fantasma/
  backend/        Python: datos, modelos y API (FastAPI)
    fantasma/       paquete con la lógica (datos, xT, modelo de pase, análisis)
    entrenar.py     entrena los modelos y los guarda en modelos/
    api.py          API que usa la interfaz
    modelos/        modelos entrenados (se suben a git, pesan KB)
  frontend/       TypeScript + React (Vite): la interfaz
  01_ecuador_mundial_2022.ipynb   laboratorio inicial (versión 0)
```

## Cómo correrlo

**1. Backend (Python 3.10+)**

```
cd backend
pip install -r requirements.txt
python -m fantasma.datos      # descarga los datos (solo la primera vez, ~1 GB, tarda varios minutos)
python entrenar.py            # entrena los modelos (ya vienen entrenados en modelos/)
python evaluar.py             # evaluación rigurosa contra referencias simples
python validar_fantasma.py
python ranking_mundial.py
python entrenar_xg.py    # ¿el fantasma señala malas decisiones? (contra xG real)
python -m pytest              # pruebas automatizadas
uvicorn api:app --port 8000
```

Si solo quieres ver la app con los modelos ya entrenados, basta el último comando: los 3 partidos de Ecuador se descargan solos la primera vez que los abres.

**2. Interfaz (Node 20+)**, en otra terminal:

```
cd frontend
npm install
npm run dev
```

Abre http://localhost:5173.

**Para mostrarlo sin Node:** `npm run build` una vez, y luego solo `uvicorn api:app --port 8000` sirve todo en http://localhost:8000.

## Cómo funciona

Para cada pase con foto 360 (posición de los jugadores visibles en ese instante):

1. **Modelo de pase:** probabilidad de que el pase llegue a cada compañero, según la distancia de los rivales a la línea del pase y al receptor, el largo y cuántos rivales hay cerca. Regresión logística con logaritmo en las distancias, para que pueda explicar cada predicción.
2. **Valor de zona (xT, Expected Threat):** probabilidad de que la jugada termine en gol si el balón está en ese punto. Se aprende de 198 partidos (Mundial 2022, Euro 2020 y 2024, Copa América 2024).
3. **Valor de una opción** = lo que se gana si llega − lo que se arriesga si se pierde:
   - ganancia = P(llega) × xT del destino
   - riesgo = P(se pierde) × xT del rival desde donde recupera el balón (en la línea del pase, frente al rival más cercano a ella)
4. **Fantasma:** la opción con más valor, si supera al pase real por al menos 0,01.

## Calidad actual

Medida con `python evaluar.py` (resultados en `backend/modelos/evaluacion.json`). Siempre se separa por **partidos completos**: nunca hay pases de un mismo partido en entrenamiento y prueba. Las distancias están en metros.

| Prueba | Sin modelo | Solo largo | Modelo sin calibrar | **Modelo calibrado (app)** |
|---|---|---|---|---|
| Por partido · AUC | 0,491 | 0,630 | 0,883 | **0,883** |
| Por partido · Brier | 0,126 | 0,122 | 0,090 | **0,088** |
| Por partido · error de calibración | 0,004 | 0,034 | 0,029 | **0,001** |
| Temporal (entrena Euro 2020 + Mundial 2022, prueba Euro 2024) · AUC | 0,500 | 0,655 | 0,898 | **0,898** |
| Temporal · log loss | 0,401 | 0,386 | 0,267 | **0,258** |
| Temporal · error de calibración | 0,015 | 0,046 | 0,031 | **0,011** |
| Ecuador sin verlos · AUC | 0,500 | 0,588 | 0,849 | **0,849** |
| Ecuador · error de calibración | 0,023 | 0,032 | 0,040 | **0,023** |

Son 7 variables, incluida la de zonas de influencia (ver abajo).

**Regla nueva para el destino de los pases fallidos (diciembre de 2026).** En un pase cortado no se sabe a quién iba; antes se elegía al compañero en la dirección del pase con una distancia parecida al punto de corte. Se midió simulando cortes sobre 15.000 pases completados (donde sí se sabe el receptor): la regla anterior acertaba el 83% y la nueva, que prefiere al compañero **más allá** del corte, el 91% (en dos mitades distintas de los partidos). Al reentrenar, el AUC subió (0,877 → 0,883; Euro 2024 0,891 → 0,898), pero **también subió la referencia "solo largo" (0,59 → 0,63)**: los pases fallidos ahora tienen destinos más lejanos. Puede ser porque la regla es más correcta, o en parte un artefacto como el que ya corregimos una vez; no se puede separar del todo. La prueba que no depende de esa regla, la validación del fantasma contra xG, quedó igual (correlación +0,044) y con una relación a nivel de equipo algo más fuerte (−0,17 → −0,19). En Ecuador el AUC no cambió (0,849). Entre versiones (`registro.py comparar`) cambia el veredicto en 29 de 1.025 pases de Ecuador: los fantasmas pasan de 94 a 87.

Cómo leerlo:
- El AUC mide si el modelo **ordena** bien los pases de más a menos difíciles. Un 0,87 no significa 87% de aciertos. La calibración no cambia el AUC (no cambia el orden), pero sí mejora el Brier y el log loss: las probabilidades se acercan a lo que pasa de verdad.
- **Calibración:** se usa una regresión isotónica ajustada con predicciones fuera de muestra, agrupadas por partido. En la prueba temporal, antes el modelo decía 36% donde pasaba el 44%, y 96% donde pasaba el 99%. Ahora dice 43% contra 44%, y 97% contra 99%. Queda algo pesimista en el rango de 85-93%: la Euro 2024 tuvo más pases completos que los torneos de entrenamiento.
- Para detectar pases que van a fallar (umbral 50%), la precisión es de ~58% y el recall de ~36%.

**Correcciones (diciembre de 2026):**
1. **Asimetría en el destino del pase:** el AUC de 0,896 estaba inflado. Para los pases completos se usaba dónde terminó el balón y para los fallidos dónde estaba el compañero. Corregido, quedó en 0,876.
2. **Unidades:** las coordenadas de StatsBomb (120 × 80) no son metros, y las variables decían "m". Ahora todo se convierte a 105 × 68 m en `geometria.a_metros`, con una conversión por tramos que respeta las líneas reglamentarias (área de 16,5 m, penal a 11 m, arco de 7,32 m). El AUC bajó levemente (0,876 a 0,872), porque los umbrales de "rival a menos de 3 m" ahora son metros reales.
3. **Calibración:** agregada (ver arriba).

**Efecto de la calibración en el fantasma, y un sesgo a vigilar.** Con las probabilidades calibradas, los fantasmas con menos de 60% de llegar pasan del 15% al 44% (de 91 fantasmas en los pases de Ecuador). Es consecuencia de corregir el pesimismo con los pases difíciles: las opciones ambiciosas ahora parecen más alcanzables. Pero hay un **sesgo de selección**: el modelo aprende solo de pases que los jugadores *decidieron* intentar. Un pase difícil que alguien intenta suele tener algo que la foto no muestra (por ejemplo, el compañero ya empezaba a desmarcarse). Por eso las probabilidades pueden ser optimistas para opciones que nadie eligió. Qué versión elige mejores decisiones lo dirá la validación del fantasma contra xG (siguiente paso).

## Zonas de influencia (pitch control)

`fantasma/control.py`. Si el pasador pone el balón en un punto, ¿qué equipo llega primero? Es un modelo de tiempo de llegada al estilo de Spearman (2018), adaptado a una foto:
- Cada jugador reacciona en 0,7 s y corre a 5 m/s.
- El balón viaja a 15 m/s.
- La probabilidad es una logística sobre la diferencia de tiempos, con σ = 0,45 s.

Los parámetros son los de la implementación pública de Friends of Tracking, sin ajustar a estos datos.

**Límite principal:** la foto 360 no da velocidades, así que todos parten quietos, y solo cuentan los jugadores que veía la cámara.

**¿Mejora el modelo?** Se probaron tres variables nuevas y solo una aporta: **control del espacio en el destino**.
- **Validación por partido:** el AUC pasa de 0,872 a 0,877 y el log loss de 0,290 a 0,287. El log loss mejora en el **85% de los partidos**, con un intervalo del 95% para la mejora de [0,0030, 0,0042] (bootstrap por partido).
- **Prueba temporal:** el AUC pasa de 0,887 a 0,891.
- **Ecuador:** el error de calibración baja de 0,033 a 0,020.
- **Fantasma:** la correlación con el xG neto sube de +0,043 a +0,045, y la diferencia de los pases con fantasma pasa de −0,0065 a −0,0069.

Las otras dos variables se descartaron: el margen de intercepción y el control sin el receptor no mejoran nada.

En la interfaz es la capa **"Zonas de influencia"**: amarillo si Ecuador llegaría primero, rojo si llegaría el rival, y nada fuera de cámara.

## Pases al espacio (experimental)

Además del mejor compañero, se busca el mejor **punto libre**:
- dentro de lo que veía la cámara;
- a 3 m o más de los pies de un compañero;
- donde Ecuador llegaría primero (control ≥ 0,6);
- con un largo de pase de entre 5 y 40 m.

Se valora con la misma fórmula y solo se muestra si supera al real y al fantasma por al menos 0,01.

**Comprobación:** en 42 partidos hubo 11.517 pases al espacio completados (el receptor estaba a 4–15 m de donde llegó el balón). El modelo les dio en promedio 88% de llegar (mediana 96%), y el 76% de esos destinos pasa el filtro de control. No castiga los destinos en el espacio de forma absurda. **Lo que no se puede medir** es su calibración en el espacio: en un pase fallido no se sabe a qué espacio iba. Por eso es experimental. Tampoco sabemos si el compañero habría leído la jugada.

## Incertidumbre

Cada probabilidad se muestra como "57% (±1)". El ± es el mayor de dos valores medidos:
1. **Variación al reentrenar:** 30 versiones del modelo entrenadas con partidos remuestreados (bootstrap por partido). **Resultó diminuta:** ±0,4 puntos en promedio, porque con 130.000 pases y 7 variables el modelo casi no cambia. Mostrar solo esto haría parecer el modelo más preciso de lo que es.
2. **Error de calibración en un torneo no visto:** en la Euro 2024, cuánto se separa la predicción de lo que pasó, en ese rango de probabilidad (de 1 a 2,5 puntos).

No incluye lo que la cámara no ve; eso se marca aparte, con la zona rayada.

**Confianza del veredicto:** se mueve cada probabilidad en contra del veredicto, en todo su ±.
- **Alta:** el veredicto aguanta.
- **Media:** solo aguanta si se mueve la mitad.
- **Baja:** no aguanta.

En los 155 fantasmas de Ecuador (versión 77705d1c98): 138 tienen confianza alta, 9 media y 8 baja.

## Reproducción de la posesión

Cada pase trae su posesión completa, evento por evento, con la foto 360 de cada evento. Los eventos del rival se reflejan para verlos siempre desde Ecuador, porque StatsBomb guarda cada evento en la dirección de ataque de quien lo hace. Son fotos sueltas, no video: entre una y otra no se sabe cómo se movieron los jugadores. Se recorre con ◀ ▶, con ← → o con el botón de reproducir.

## Validación del fantasma (¿lo que el modelo llama "mejor decisión" lleva a más peligro?)

`python validar_fantasma.py` (resultados en `backend/modelos/validacion_fantasma.json`). Para cada pase de los 166 partidos se mide el **xG neto**: el xG que el mismo equipo genera en lo que queda de la posesión, menos el xG del rival en la posesión siguiente, si perdió el balón. Es el xG de StatsBomb, que ningún modelo nuestro usa para entrenar. Todo se calcula **fuera de muestra**: los valores de cada bloque de partidos salen de un modelo de pase y de un xT entrenados sin esos partidos. Los intervalos de confianza se calculan remuestreando partidos completos.

1. **A igual situación** (misma zona y misma mejor opción disponible), los pases que el sistema valora más terminan con más xG neto. Correlación parcial, de menor a mayor:

   | Versión del valor | Correlación parcial | IC 95% |
   |---|---|---|
   | Solo xT del destino (sin modelo de pase) | +0,032 | [+0,021, +0,041] |
   | Con modelo de pase, sin riesgo | +0,037 | [+0,027, +0,047] |
   | Con riesgo, sin calibrar | +0,037 | [+0,027, +0,044] |
   | **Con riesgo, calibrado (la app)** | **+0,043** | **[+0,034, +0,051]** |

   Las correlaciones son pequeñas, como era de esperar: un solo pase explica poco de lo que pasa después (el xG es muy ruidoso). Lo importante es que todas son positivas y que la versión de la app es la mejor.

2. **Los pases marcados con fantasma terminan peor** que pases sin fantasma en situaciones comparables. Con el margen actual (0,01), 12% de los pases tienen fantasma y terminan, en promedio, con **0,0065 menos de xG neto** [IC 95%: −0,0082, −0,0049]. Como el xG neto medio por pase es 0,0098, es una diferencia grande. La versión calibrada es significativa con todos los márgenes; la versión sin calibrar deja de serlo a partir de 0,02. **Esto resuelve la duda sobre la calibración**: aunque propone más opciones arriesgadas, distingue mejor las malas decisiones. El margen de 0,01 se queda, porque los datos no muestran uno claramente mejor.

3. **Por equipo y partido** (332 casos), los equipos que dejan más valor en la mesa generan menos xG neto (correlación de −0,16). Ojo: esto puede reflejar la calidad del equipo además de sus decisiones. No es una prueba de causa.

**Límites de la validación:** es correlacional y no causal; el resultado de una jugada depende de mucho más que el pase. El sesgo de selección (el modelo solo ve pases intentados) sigue presente, aunque los resultados indican que no invalida al fantasma.

**Efecto de descontar el riesgo** (pases de Ecuador en los 3 partidos, medido antes de pasar a metros y calibrar):

| | Sin riesgo | Con riesgo |
|---|---|---|
| Fantasmas | 51 | 97 |
| Probabilidad media de que llegue el fantasma | 66% | 76% |
| Fantasmas con menos de 60% de llegar | 41% | 20% |

Los fantasmas nuevos son sobre todo pases arriesgados en campo propio que antes no se detectaban.

**Limitaciones:**
- El punto donde se perdería el balón es una estimación geométrica, no un modelo aprendido.
- Solo cuenta los compañeros que se ven en la cámara.
- El destino al que iba el pase se estima (el compañero de la foto más cercano o en la dirección del pase).
- Sesgo de selección en las opciones no elegidas (ver arriba).
- Con un partido no se califica a nadie: la tabla de jugadores favorece a los defensas.

## Ranking del Mundial: ¿quién decidió mejor?

`python ranking_mundial.py` (después de `validar_altura.py`), pestaña **Mundial**. Para cada una de las 32 selecciones del Mundial 2022 (49.309 pases), cuánto valor dejó en la mesa por pase comparado con lo normal para un pase que sale de esa misma zona y nivel de amenaza. Los valores son **fuera de muestra** (cada partido se valora con modelos que no lo vieron) y la incertidumbre viene de remuestrear los partidos de cada selección.

- **Ecuador queda 11.ª de 32** (15% de pases con fantasma), pero con solo 3 partidos su puesto real puede estar entre el 6.º y el 19.º. Antes de valorar los pases altos con su propio modelo salía 8.ª (rango 2.º–20.º): el cambio cae dentro de la incertidumbre, y la mayor parte viene de sus pases largos por arriba (ver abajo).
- Arriba: Argentina, España, Países Bajos, Bélgica, Croacia, Inglaterra, Canadá. Abajo: Costa Rica, Australia, Japón, Gales.
- Relación con la etapa alcanzada (Spearman): −0,35. Los que deciden mejor tienden a llegar más lejos, pero con 32 equipos es una señal débil (p ≈ 0,06) y la etapa depende de mucho más.
- Solo los extremos de la tabla se distinguen con claridad.

## Pases altos en el análisis

El modelo general de pase se equivoca con los pases altos (predice 60%, llegan 45%; ver *Pase por arriba* más abajo). Desde la versión `77705d1c98`, el fantasma valora el pase real con el modelo de su altura, y cada opción vale lo mejor entre darla raso o por arriba (`python validar_altura.py` → `modelos/validacion_altura.json`, todo fuera de muestra, bootstrap pareado por partido):

| Versión | Correlación parcial del valor con el xG neto posterior | Mejora contra la anterior | Pases con fantasma |
|---|---|---|---|
| Anterior (todo con el modelo general) | +0,044 [+0,037; +0,052] | | 12,5% |
| Pase real alto con su modelo | +0,051 [+0,043; +0,058] | +0,007 [+0,002; +0,011] | 16,1% |
| **Además, opciones raso o por arriba (la actual)** | **+0,052 [+0,044; +0,060]** | **+0,008 [+0,004; +0,013]** | 16,4% |

El valor del fantasma se relaciona mejor con el peligro que viene después, y a nivel equipo-partido también (−0,19 → −0,24). La diferencia de xG neto de los pases con fantasma no cambia de forma clara (−0,0058 → −0,0065, cambio no significativo). En Ecuador (registro `aa5d37b1d9` → `77705d1c98`) los fantasmas pasan de 87 a 155: 67 de los 72 nuevos son pases altos reales, y el 64% de los pases por arriba de Ecuador tiene ahora una opción mejor, casi siempre un pase raso (148 de los 155 fantasmas proponen pase raso). El ± de un pase alto usa los remuestreos y la curva de calibración del modelo de pases altos.

## Juego: tú contra la IA

Pestaña **⚽ Jugar contra la IA**. Eliges tu selección (48 con datos 360: Mundial 2022, Euro 2020 y Euro 2024) y la IA juega con otra. Los jugadores son muñequitos con los colores de cada país (aproximados, sin escudos ni números). No hay cuentas: el historial se guarda en el navegador y el resultado se comparte por WhatsApp o copiándolo.

**Qué es real y qué es del juego:**
- **Real:** cada foto es una situación de un partido (posiciones de StatsBomb 360). La probabilidad de que llegue cada pase es la del modelo, y la de gol la de un modelo de xG propio (abajo).
- **Del juego:** el balón llega o no tirando un dado con esa probabilidad. Si llega, la jugada sigue en **otra foto real** del mismo equipo con el balón a menos de 7 m del receptor (no es la continuación verdadera: esa no existe). El movimiento de los muñequitos entre fotos es animación.
- **La IA** decide con la misma regla que el fantasma: el pase de mayor valor, o tirar si el xG del tiro es mayor.
- **Reglas** (ajustadas con simulación): 5 ataques por lado, máximo 6 pases, 8 segundos por decisión y los ataques empiezan en campo rival. Si empatan en goles, hay **tanda de penales**. Desde campo propio, con las probabilidades reales, solo 1 de cada 120 ataques simulados terminaba en gol.
- **La IA siempre juega a su máximo:** no hay niveles de dificultad. En la cancha elige siempre la opción de más valor; en los penales aprende de ti.
- **Pase al espacio:** tocas el césped y el modelo valora ese punto con la misma fórmula; el compañero más cercano corre a buscarla. Es **experimental**: el modelo aprendió sobre todo de pases al pie y ahí es optimista. Por eso solo se permite dentro de la zona que cubren los jugadores de la foto (aproxima lo que veía la cámara) y a entre 4 y 45 m. La IA también puede jugar al espacio, pero solo si supera a todo lo demás por 0,01 (el mismo margen del análisis); así lo elige en ~3% de las jugadas, no en el 75% que salía sin margen.
- **Penales** (`python preparar_juego.py` → `modelos/penales.json`): 204 penales reales de StatsBomb (142 de tandas). Lo real: 67% terminan en gol; cuánto se patea a cada lado (izquierda 48%, centro 10%, derecha 42%) y cuánto se va afuera en cada zona. La regla del juego: el arquero ataja solo si adivina la zona, con una probabilidad (77%) calibrada para que, adivinando al azar, la conversión sea la real. Un solo valor para todas las zonas: calculado por zona daba que al centro nunca se ataja (solo hay 21 penales al centro) y se podía abusar. **La IA aprende de tus penales** (guardados en tu navegador): como arquera se tira adonde más pateas, partiendo de lo que hacen los profesionales; como pateadora busca la zona con más probabilidad de gol contra adonde sueles tirarte, con algo de azar para no ser predecible. También hay un modo **Solo penales**.
- **Pase por arriba** (`python entrenar_alto.py` → `modelos/pase_alto.joblib`, `modelos/evaluacion_alto.json`). StatsBomb marca la altura de cada pase: 16.145 de 129.997 son altos y solo llegan el 45% (los rasos, el 91%). En esos pases, evaluados en partidos que no vio, el modelo general se equivoca: predice 60% y los calcula peor que la tasa base (Brier 0,275 contra 0,247). Un modelo con las mismas 7 variables entrenado solo con pases altos llega a AUC 0,73 y Brier 0,204, con 45% predicho contra 45% real. Aprendió lo esperable: en un pase por arriba casi no importa el rival que está en la línea (coeficiente 0,71 → −0,04) y pesa mucho más la marca sobre el receptor (0,56 → 1,27). En el juego eliges **Raso** o **Por arriba**; por arriba el balón vuela en parábola y hace curva. La curva es solo dibujo: los datos dan inicio, fin y altura, no la trayectoria. Si no llega, la gana el rival más cercano al receptor. La IA también puede pasar por arriba (lo elige en ~5% de las jugadas).
- **Defender:** cuando ataca la IA, antes de cada decisión tienes 6 segundos para arrastrar a tus jugadores, hasta 5 m cada uno (regla del juego, aplicada también en la API). La IA vuelve a calcular todo con tus posiciones: si tapas la línea de un pase, su probabilidad baja y la IA busca otra opción.
- **¿La IA juega bien?** (`python evaluar_ia.py` → `modelos/evaluacion_ia.json`). 6000 ataques simulados con las reglas del juego (1500 arranques × 4), los mismos arranques y dados para cada forma de decidir, rangos bootstrap del 95%. **Validación cruzada por partido:** el plan se construye con una mitad de los partidos y se juega solo con fotos de la otra mitad.

  | Forma de decidir | Goles por ataque | Diferencia con la IA de antes | Pierde el balón |
  |---|---|---|---|
  | **IA que planifica (la del juego)** | **0,029** [0,027; 0,030] | **+0,008** [+0,006; +0,009] | 66% |
  | IA de antes (una jugada adelante) | 0,021 [0,020; 0,022] | | 49% |
  | Ambiciosa (pase al sitio de más xT) | 0,017 | −0,004 [−0,005; −0,003] | 73% |
  | Lo que hizo el jugador real | 0,008 | −0,013 [−0,015; −0,012] | 55% |
  | Al azar | 0,002 | −0,019 | 88% |
  | Pase más seguro | 0,001 | −0,020 | 17% |
  | Tirar en el primer toque | 0,001 | −0,020 | 0% |

  Números con el xG de 8 variables (con presión); con el anterior eran 0,032 contra 0,024, la misma ventaja. Los goles bajan porque en el juego casi siempre hay un rival cerca del que tira.

  Cómo leerlo: la IA aprovecha las reglas del juego mejor que cualquier regla simple, pero **no prueba que decida mejor que un futbolista**: los dados usan las probabilidades del mismo modelo con el que la IA decide, y el jugador real veía cosas que la foto no muestra.
- **La IA que planifica** (`fantasma/plan.py`, se construye sola la primera vez en `data/plan.npz`). En vez de mirar una sola jugada, calcula cuántos goles espera el ataque completo sabiendo cuántos pases le quedan: Vₕ(s) = máx(xG, máx pase P(llega) × E[Vₕ₋₁ | balón cerca del receptor]), con las mismas fotos reales y el mismo encadenamiento a 7 m que el juego (iteración de valores, la forma más simple de aprendizaje por refuerzo; grillas de 105 × 68 por equipo, sin GPU). Hallazgos:
  - Con los mismos partidos con que se construyó ganaba por +0,010; con partidos que no vio, por solo +0,003. Era **sobreajuste**: en zonas con pocas fotos el promedio es ruidoso y el plan perseguía zonas que solo parecían buenas por azar. Se corrigió con **contracción bayesiana**: en cada zona, el promedio del equipo se mezcla con el de las 48 selecciones, que pesa como 300 fotos. La fuerza se eligió con otra partición de partidos (sin contracción 0,0287; con 30, 0,0301; con 300, 0,0318; con 3000, 0,0317; solo el promedio de todas, 0,0314). Conclusión lateral: el estilo propio de cada selección casi no ayuda a planificar.
  - La IA nueva arriesga más (pierde el balón en el 66% de los ataques contra 49%) y aun así mete un 36% más de goles: busca las zonas desde donde el ataque vale más, no el pase que vale más ahora.
  - Los pases al espacio no entran en el plan (siguen siendo experimentales).
- **Narrador y sonidos:** habla solo después de una acción (tu pase, tu tiro, la decisión de la IA, el resultado), nunca mientras esperas; frases armadas que cuentan la jugada con el nombre real de quien tenía el balón en esa foto y con los porcentajes del modelo ("Pase de Caicedo, el modelo le da 72%"). Usa la voz del sistema (speechSynthesis) y sonidos sintetizados en el navegador (silbato, patada, tribuna), sin archivos ni servicios externos. Se puede silenciar. Todavía no es un modelo de lenguaje.
- **Reto del día:** el rival y las fotos iniciales salen de la fecha, iguales para todos.

**Modelo de xG del juego** (`fantasma/xg.py`, `python entrenar_xg.py`): regresión logística con 8 variables que se pueden medir en una foto 360 (distancia, su logaritmo, ángulo al arco, rivales en el triángulo balón-postes, si el arquero está en él, **presión**: distancia al rival de campo más cercano y rivales a menos de 3 m, y **distancia del arquero al arco**; si la cámara no muestra al arquero, se supone en su sitio). Entrenado con 3.670 tiros de juego abierto con el pie, evaluado por partidos completos:

| | AUC | Brier | Log loss |
|---|---|---|---|
| Tasa constante | 0,50 | 0,084 | 0,309 |
| Solo distancia | 0,76 | 0,076 | 0,271 |
| Modelo anterior (5 variables) | 0,78 | 0,074 | 0,263 |
| **Modelo del juego (con presión y arquero)** | **0,79** | **0,073** | **0,260** |
| xG de StatsBomb (referencia profesional) | 0,81 | 0,068 | 0,243 |

Qué se probó (`python experimento_xg.py` → `modelos/experimento_xg.json`, diferencias pareadas con bootstrap por partido):
- **Presión y arquero:** mejora la log loss en +0,0039 [+0,0009; +0,0069]. Los coeficientes tienen sentido: más espacio alrededor del que tira, más gol; arquero adelantado, más gol. Cierra cerca de un 18% de la distancia con el xG de StatsBomb.
- **Boosting** (HistGradientBoosting de scikit-learn, sin dependencias nuevas): no mejora (−0,0005 [−0,0074; +0,0071]); con 3.670 tiros no hay datos para que un modelo más flexible gane. Se queda la logística.
- **Parte del cuerpo:** no entra. El juego no puede saber si un tiro sería de cabeza, así que el modelo se entrena solo con tiros con el pie.
- Lo que más ayudaría ahora son **más tiros**: StatsBomb Open Data tiene muchas más competiciones con fotos de cada tiro; no se descargaron (varios GB).

Por distancia está calibrado (a 25–30 m: 2,5% predicho contra 2,2% real). Más allá de 35 m casi no hay tiros en los datos, así que el juego no deja tirar. Con solo el logaritmo de la distancia daba el doble de lo real a 30 m; por eso se agregó la distancia lineal.

## Tú decides (modo juego)

Pestaña **Tú decides**: 10 jugadas reales de Ecuador. Ves la foto del momento del pase (sin la respuesta ni el destino real) y eliges a quién pasar. Después se revela qué hizo el jugador y qué proponía el modelo, y al final se compara tu resultado con el de la selección.
- Las jugadas salen de `/api/reto`: 6 con una opción claramente mejor (ganancia ≥ 0,02) y 4 donde el jugador ya eligió lo mejor, todas con confianza alta y al menos 3 compañeros visibles. Así la respuesta no es siempre "se equivocó".
- Para el juego, el empate es una diferencia menor a 0,3 centésimas de gol. Con el margen del fantasma (1 centésima), 8 de cada 10 respuestas salían "igual".
- El juez es el modelo, no la verdad: no ve a los jugadores fuera de cámara ni hacia dónde corrían. La pantalla lo dice.

## Registro de predicciones

`python registro.py guardar` guarda lo que dice la versión actual del modelo sobre cada pase de Ecuador (`modelos/registro/<versión>.json`), y `python registro.py comparar A B` compara dos versiones. La versión (huella de los archivos del modelo) se muestra en el encabezado de la app y en `/api/info`.

## Próximos pasos

1. Narración con un LLM y presentación (informe o póster).
2. Tracking (posiciones de los 22 jugadores en todo momento) para predecir desmarques.
3. Video de la LigaPro: sacar las posiciones de la transmisión y usar el mismo motor.

## Datos

[StatsBomb Open Data](https://github.com/statsbomb/open-data). Si publican resultados, citen a StatsBomb como fuente.

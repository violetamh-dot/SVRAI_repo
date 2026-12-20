# SVRAI · Coordinación en una colonia de agentes recolectores

Proyecto final de la asignatura **SVRAI**.

Una colonia de hormigas virtuales tiene que encontrar comida en un mapa y llevarla al nido.
Se comparan **tres formas de coordinar a los agentes** en exactamente las mismas condiciones
para ver cuál recoge más comida, más rápido y con menos esfuerzo:

| Tipo | Clase | Cómo se coordina |
|---|---|---|
| **Aleatoria** | `RandomAgent` | No se coordina. Explora al azar. Es la línea base con la que comparar. |
| **Feromona** | `PheromoneAgent` | De forma indirecta, a través del entorno (estigmergia): deja feromona al volver con comida y los demás siguen el rastro. |
| **BDI** | `BDI_Agent` | De forma explícita, con mensajes. Cada agente tiene creencias, deseos e intenciones (BDI), planifica el camino con A* y reparte las fuentes con el protocolo **Contract Net**. |

La simulación está hecha en Python con [Mesa](https://mesa.readthedocs.io/).

---

## El entorno

- Cuadrícula de **50 × 50** casillas. Cada casilla tiene 8 vecinas (también en diagonal).
- **Nido** en el centro. Todos los agentes empiezan ahí.
- **4 fuentes de comida** de 3 × 3 casillas con 10 unidades cada casilla → **360 unidades** en total.
- **Obstáculos** en el 5 % de las casillas, colocados al azar.
- La **feromona** se evapora (5 % por paso) y se difunde a las casillas vecinas (10 % por paso).
- La **semilla** fija el azar: con la misma semilla, los tres tipos de agente juegan en el mismo mapa.

---

## Estructura del proyecto

```
.
├── SVRAI_utils/            # paquete de Python con todo el código
│   ├── models.py           # entorno: ColoniaModel, ColoniaComunicacionModel y Mensaje
│   ├── agents.py           # agentes (Aleatoria, Feromona, BDI) y el algoritmo A*
│   ├── experiments.py      # lanza simulaciones y guarda los resultados en CSV
│   ├── metrics.py          # resume cada simulación y calcula las métricas
│   ├── figures.py          # funciones para las gráficas
│   └── utils.py            # localiza la raíz del proyecto y lee paths.json
├── 01_simulation/          # notebooks de prueba: MVP.ipynb y BDI_agent.ipynb
│   └── figures/
├── 02_experiments/         # experiments.ipynb (experimentos 1 a 4)
│   ├── data/               # CSV con los resultados
│   └── figures/
├── 03_report/              # memoria del proyecto
├── paths.json              # rutas de las carpetas anteriores
├── pyproject.toml          # permite instalar SVRAI_utils como paquete
└── requirements.txt        # dependencias
```

---

## Instalación

Hace falta **Python 3.12 o superior**.

```bash
# 1. Crear y activar un entorno virtual
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate

# 2. Instalar las dependencias y el paquete SVRAI_utils
pip install -r requirements.txt
```

El último paso instala también `SVRAI_utils` en modo editable (`-e .`), así los notebooks
pueden hacer `from SVRAI_utils.agents import ...` desde cualquier carpeta y los cambios
en el código se aplican sin reinstalar.

---

## Cómo usarlo

Abrir Jupyter desde la raíz del proyecto:

```bash
jupyter lab
```

Orden recomendado:

1. **`01_simulation/MVP.ipynb`**: dibuja el entorno, muestra cómo se evapora y se difunde la feromona y compara Aleatoria con Feromona en un mapa.
2. **`01_simulation/BDI_agent.ipynb`**: añade el agente BDI y compara los tres tipos en un mapa.
3. **`02_experiments/experiments.ipynb`**: los experimentos completos con muchas semillas.

También se puede lanzar una simulación desde Python:

```python
from SVRAI_utils.experiments import ejecutar

datos = ejecutar("BDI", semilla=0)              # una fila por paso
print(datos["comida_total"].iloc[-1])           # comida recogida al final
```

> **Los resultados se guardan en caché.** Si el CSV de un experimento ya existe en
> `02_experiments/data/`, el notebook lo carga en lugar de volver a simular.
> Para repetir un experimento, borra su CSV. Con 100 semillas, algunos experimentos
> (sobre todo el de 500 agentes) tardan bastante.

---

## Experimentos

Todos se repiten con **100 semillas** (100 mapas distintos) para que el resultado no dependa de un solo mapa.

| Exp. | Pregunta | Qué cambia | Agentes comparados |
|---|---|---|---|
| **1** | ¿Cuál funciona mejor en condiciones normales? | Nada (entorno fijo, 30 agentes). Para cuando se acaba la comida. | Aleatoria, Feromona, BDI |
| **2** | ¿Cuál se adapta mejor a un entorno que cambia? | Cada 200 pasos desaparece una fuente con comida y aparece otra. Dura 5000 pasos. | Aleatoria, Feromona, BDI |
| **3** | ¿Cuál aguanta mejor que fallen agentes? | En el paso 300 se elimina el 0 %, 25 % o 50 % de los agentes. | Feromona, BDI |
| **4a** | ¿Cómo escala con más agentes? | Número de agentes: 10, 30, 60, 100, 300, 500. | Feromona, BDI |
| **4b** | ¿Hay una evaporación óptima? | Evaporación de la feromona: 0.01, 0.05, 0.2. | Feromona |

---

## Métricas

Las calcula `metricas_por_simulacion()` (una fila por simulación) y las resume `resumen_exp()` (media de las semillas).

| Aspecto | Métrica | Qué significa |
|---|---|---|
| Cantidad | `comida_recogida`, `porcentaje_recogido` | Comida que llegó al nido. |
| Rapidez | `pasos`, `paso_50`, `agota_el_mapa` | Duración, paso en que se recoge la mitad y si se vació el mapa. |
| Energía | `comida_por_100_mov` | Comida recogida por cada 100 movimientos. Cuanto más alto, menos esfuerzo. |
| Comunicación | `mensajes`, `mensajes_por_comida` | Mensajes enviados. Solo es distinto de 0 en el BDI. |

---

## Autora

Violeta Manzano Hernández · Máster · Asignatura SVRAI

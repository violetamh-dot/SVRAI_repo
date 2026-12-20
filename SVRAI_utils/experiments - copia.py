"""Funciones para lanzar los experimentos E1-E4 y guardar los datos en CSV.

Aquí NO se calcula ningún resumen (ni medias ni totales): se guarda todo lo
que mide la simulación en cada paso. El análisis se hace después, en el notebook.

No modifica ningún archivo anterior: usa los modelos y agentes tal cual y
añade dos "eventos" que se aplican desde fuera, entre paso y paso:
  - cambiar_fuente():   una fuente desaparece y aparece otra (E2, entorno dinámico)
  - eliminar_agentes(): se quita una fracción de las hormigas (E3, fallos)
"""
import pandas as pd

from model import ColoniaModel, ColoniaComunicacionModel
from agents import RandomAgent, HormigaFeromona, 

# Para cada tipo de agente: qué modelo usa y qué clase de agente
TIPOS = {
    "Aleatoria": (ColoniaModel, RandomAgent),
    "Feromona": (ColoniaModel, HormigaFeromona),
    "BDI": (ColoniaComunicacionModel, HormigaBDI),
}

# ########################################################################
# Eventos que se aplican al modelo desde fuera
########################################################################
def comida_en_fuente(m, fuente):
    """Cuánta comida queda en el cuadrado 3x3 de una fuente."""
    x, y = fuente.coordinate
    return m.grid.comida.data[x - 1:x + 2, y - 1:y + 2].sum()


def cambiar_fuente(m, comida_por_casilla):
    """Experimento 2: una fuente que aún tiene comida desaparece y aparece otra nueva."""
    # 1) Elegir al azar una fuente con comida y vaciarla
    fuentes_con_comida = [f for f in m.fuentes if comida_en_fuente(m, f) > 0]
    if fuentes_con_comida:
        fuente = m.random.choice(fuentes_con_comida)
        x, y = fuente.coordinate
        m.grid.comida.data[x - 1:x + 2, y - 1:y + 2] = 0

    # 2) Crear una fuente nueva. Se reutiliza el método del modelo, pidiéndole
    # una fuente más de las que ya hay (así coloca exactamente una).
    m._colocar_fuentes(len(m.fuentes) + 1, comida_por_casilla)

    # 3) Si la fuente nueva ha caído encima de obstáculos, se quitan
    x, y = m.fuentes[-1].coordinate
    m.grid.obstaculo.data[x - 1:x + 2, y - 1:y + 2] = False


def eliminar_agentes(m, fraccion):
    """Experimento E3: elimina al azar una fracción de las hormigas (simula que fallan)."""
    n = round(len(m.agents) * fraccion)
    for hormiga in m.random.sample(list(m.agents), n):
        hormiga.remove()


# Una simulación: genera una tabla con los datos de cada paso
def ejecutar(tipo, semilla, pasos=1500, n_agentes=30, evaporacion=0.05,
             comida_por_casilla=10, periodo_cambio=None,
             fraccion_fallo=0.0, paso_fallo=300):
    """Ejecuta una simulación y devuelve una tabla con una fila por paso.

    Parámetros de los experimentos:
      periodo_cambio: cada cuántos pasos cambia una fuente (None = entorno fijo).
      fraccion_fallo: fracción de hormigas que se eliminan (0 = sin fallos).
      paso_fallo:     en qué paso se eliminan.
    """
    # Crear el modelo con el tipo de hormiga elegido
    Modelo, Hormiga = TIPOS[tipo]
    m = Modelo(n_agentes=n_agentes, tipo_agente=Hormiga, evaporacion=evaporacion,
               comida_por_casilla=comida_por_casilla, semilla=semilla)
    dinamico = periodo_cambio is not None

    # Datos extra que no recoge el DataCollector (uno por fila, igual que él)
    agentes_vivos = [len(m.agents)]   # fila 0 = estado inicial
    eventos = [""]                    # qué evento ha ocurrido antes de cada paso

    # Bucle de simulación
    for _ in range(pasos):
        # En el entorno fijo se para cuando se acaba la comida.
        # En el dinámico no, porque luego aparecerán fuentes nuevas.
        if not m.running and not dinamico:
            break
        m.running = True

        # Eventos antes del paso
        evento = ""
        if dinamico and m.steps > 0 and m.steps % periodo_cambio == 0:
            cambiar_fuente(m, comida_por_casilla)
            evento = "cambio_fuente"
        if fraccion_fallo > 0 and m.steps == paso_fallo:
            eliminar_agentes(m, fraccion_fallo)
            evento = "fallo"

        m.step()
        agentes_vivos.append(len(m.agents))
        eventos.append(evento)

    # Construir la tabla de resultados
    datos = m.datacollector.get_model_vars_dataframe()   # métricas del modelo, una fila por paso
    datos["paso"] = range(len(datos))
    datos["agentes_vivos"] = agentes_vivos
    datos["evento"] = eventos

    # Los modelos sin comunicación no tienen columnas de mensajes: se ponen a 0
    # para que todas las tablas tengan las mismas columnas
    for columna in ("mensajes_paso", "mensajes_total"):
        if columna not in datos:
            datos[columna] = 0

    # Se añaden los parámetros de la simulación, para saber de dónde sale cada fila
    datos["tipo"] = tipo
    datos["semilla"] = semilla
    datos["n_agentes"] = n_agentes
    datos["evaporacion"] = evaporacion
    datos["comida_por_casilla"] = comida_por_casilla
    datos["periodo_cambio"] = periodo_cambio
    datos["fraccion_fallo"] = fraccion_fallo
    datos["paso_fallo"] = paso_fallo
    return datos

# Un experimento (muchas simulaciones guardadas en un CSV)
def experimento(archivo, tipos=("Aleatoria", "Feromona", "BDI"), semillas=range(10), **params):
    """Ejecuta todas las combinaciones de tipo x semilla y guarda los datos en 'archivo'.
    Devuelve un DataFrame con todos los datos concatenados.
    """
    tablas = []
    for tipo in tipos:
        for semilla in semillas:
            tablas.append(ejecutar(tipo, semilla, **params))
    datos = pd.concat(tablas, ignore_index=True)
    datos.to_csv(archivo, index=False)
    return datos
import pandas as pd   
import glob
from SVRAI_utils.models import ColoniaModel, ColoniaComunicacionModel
from SVRAI_utils.agents import RandomAgent, PheromoneAgent, BDI_Agent

# Relacionar cada tipo con su pareja (clase del modelo, clase del agente)
TIPOS = {
    "Aleatoria": (ColoniaModel, RandomAgent),           # línea base, sin coordinación
    "Feromona": (ColoniaModel, PheromoneAgent),         # coordinación indirecta a través del entorno
    "BDI": (ColoniaComunicacionModel, BDI_Agent),       # coordinación explícita con Contract Net
}


# PERTURBACIONES DEL ENTORNO
def comida_en_fuente(m, fuente):
    """Devuelve la comida que queda en las 3x3 casillas de una fuente."""
    x, y = fuente.coordinate    # coordenadas del centro de la fuente
    # el límite final de un rango no se incluye, por eso se llega hasta x + 2
    # así se toman las posiciones x - 1, x y x + 1, y lo mismo con y
    return m.grid.comida.data[x - 1:x + 2, y - 1:y + 2].sum()


def cambiar_fuente(m, comida_por_casilla):
    """Quita una fuente que aún tiene comida y crea otra en un lugar nuevo (exp2).

    Los agentes no se enteran. Sus rastros o sus creencias sobre la fuente quedan
    desactualizados, y se mide cuánto tardan en adaptarse.
    """
    # solo se puede quitar una fuente que no esté ya agotada
    fuentes_con_comida = [f for f in m.fuentes if comida_en_fuente(m, f) > 0]
    if fuentes_con_comida:
        # m.random es el azar del modelo, así el cambio se repite con la misma semilla
        fuente = m.random.choice(fuentes_con_comida)
        x, y = fuente.coordinate
        m.grid.comida.data[x - 1:x + 2, y - 1:y + 2] = 0    # vacía sus 9 casillas

    # _colocar_fuentes añade fuentes hasta llegar al total que se le pide
    # al pedir una más de las que hay, coloca exactamente una
    m._colocar_fuentes(len(m.fuentes) + 1, comida_por_casilla)

    # la fuente nueva es la última de la lista, y puede haber caído sobre obstáculos
    # se quitan para que los agentes puedan llegar a toda la comida
    x, y = m.fuentes[-1].coordinate
    m.grid.obstaculo.data[x - 1:x + 2, y - 1:y + 2] = False


def eliminar_agentes(m, fraccion):
    """Elimina al azar una fracción de los agentes para simular que fallan (exp3).

    Si un agente eliminado llevaba comida, esa unidad se pierde. Si era el manager de un
    CFP, los contractors dejan de esperarlo cuando se agota su tiempo de espera.
    """
    n = round(len(m.agents) * fraccion)    # cuántos se eliminan, redondeado a un número entero
    # sample elige n agentes distintos, sin repetir ninguno
    # list hace una copia, para no recorrer la colección mientras se eliminan elementos
    for agente in m.random.sample(list(m.agents), n):
        agente.remove()    # lo retira del modelo y de su casilla


# UNA SIMULACIÓN
def ejecutar(tipo, semilla, pasos=int(1e6), n_agentes=30, evaporacion=0.05,
             comida_por_casilla=10, periodo_cambio=None,
             fraccion_fallo=0.0, paso_fallo=300):
    """Ejecuta una simulación y devuelve una tabla con una fila por paso.

    tipo es el tipo de agente, una de las claves de TIPOS.
    semilla fija el azar. Con la misma semilla, los tres tipos empiezan en el mismo mapa.
    pasos es la duración máxima de la simulación.
    n_agentes, evaporacion y comida_por_casilla son parámetros del modelo.
    periodo_cambio indica cada cuántos pasos cambia una fuente. Con None no cambia ninguna.
    fraccion_fallo es la parte de los agentes que se elimina. Con 0 no hay fallos.
    paso_fallo es el número de pasos completados cuando se eliminan.
    """
    # obtiene las dos clases y crea el modelo, que a su vez crea los agentes
    Modelo, Agente = TIPOS[tipo]
    m = Modelo(n_agentes=n_agentes, tipo_agente=Agente, evaporacion=evaporacion,
               comida_por_casilla=comida_por_casilla, semilla=semilla)

    dinamico = periodo_cambio is not None    # True si las fuentes cambian durante la simulación

    # datos que el modelo no registra, con un valor por fila igual que sus métricas
    # el primer valor corresponde al estado inicial, antes de dar ningún paso
    agentes_vivos = [len(m.agents)]    # agentes que siguen activos
    eventos = [""]                     # perturbación aplicada justo antes de cada paso

    for _ in range(pasos):
        # el modelo pone running a False cuando no queda comida en el mapa
        # si las fuentes no cambian, la simulación ha terminado
        # si cambian, continúa porque aparecerán fuentes nuevas
        if not m.running and not dinamico:
            break
        m.running = True

        evento = ""    # la mayoría de los pasos no tienen perturbación

        # m.steps son los pasos completados hasta ahora
        # el resto de la división (%) es 0 cada periodo_cambio pasos
        # m.steps > 0 evita cambiar una fuente antes de empezar
        if dinamico and m.steps > 0 and m.steps % periodo_cambio == 0:
            cambiar_fuente(m, comida_por_casilla)
            evento = "cambio_fuente"

        # el fallo ocurre una sola vez
        if fraccion_fallo > 0 and m.steps == paso_fallo:
            eliminar_agentes(m, fraccion_fallo)
            evento = "fallo"

        m.step()    # actúan los agentes, cambia el entorno y el modelo guarda sus métricas
        agentes_vivos.append(len(m.agents))
        eventos.append(evento)

    # convierte las métricas del modelo en una tabla, la fila 0 es el estado inicial
    datos = m.datacollector.get_model_vars_dataframe()
    datos["paso"] = range(len(datos))
    datos["agentes_vivos"] = agentes_vivos
    datos["evento"] = eventos

    # sin comunicación no existen estas columnas, se crean con 0 mensajes
    # así las tablas de los tres tipos tienen las mismas columnas y se pueden unir
    for columna in ("mensajes_paso", "mensajes_total"):
        if columna not in datos:
            datos[columna] = 0

    # guarda los parámetros en todas las filas
    # al unir muchas simulaciones se sabe de cuál procede cada dato
    datos["tipo"] = tipo
    datos["semilla"] = semilla
    datos["n_agentes"] = n_agentes
    datos["evaporacion"] = evaporacion
    datos["comida_por_casilla"] = comida_por_casilla
    datos["periodo_cambio"] = periodo_cambio
    datos["fraccion_fallo"] = fraccion_fallo
    datos["paso_fallo"] = paso_fallo
    return datos


# UN EXPERIMENTO COMPLETO
def experimento(archivo, tipos=("Aleatoria", "Feromona", "BDI"), semillas=range(10), **params):
    """Ejecuta cada tipo con cada semilla, guarda todo en un CSV y devuelve la tabla.

    archivo es la ruta del CSV.
    tipos son los tipos de agente que se comparan.
    semillas son las repeticiones. Como hay azar, una sola simulación no es concluyente.
    params reúne los demás parámetros, como n_agentes=60, y los pasa a ejecutar().
    """
    tablas = []    # una tabla por simulación
    for tipo in tipos:
        for semilla in semillas:
            tablas.append(ejecutar(tipo, semilla, **params))

    # une las tablas una debajo de otra, ignore_index vuelve a numerar las filas desde 0
    datos = pd.concat(tablas, ignore_index=True)
    datos.to_csv(archivo, index=False)    # index=False no escribe el número de fila
    return datos


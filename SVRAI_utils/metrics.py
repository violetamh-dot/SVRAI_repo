import glob
import matplotlib.pyplot as plt
import pandas as pd

# Columnas que identifican una simulación.
PARAMETROS = ["tipo", "semilla", "n_agentes", "evaporacion", "comida_por_casilla",
              "periodo_cambio", "fraccion_fallo", "paso_fallo"]

# Orden en el que se muestran los tipos de agente en tablas y gráficas
ORDEN_TIPOS = ["Aleatoria", "Feromona", "BDI"]

################## LEER RESULTADOS DE UN EXPERIMENTO ##################
def leer(patron):
    """
    Lee todos los archivos CSV cuya ruta coincide con el patrón indicado
    (por ejemplo, 'data/experimento_*.csv') y los junta en una sola tabla.
    """
    archivos = sorted(glob.glob(patron))
    tablas = [pd.read_csv(archivo) for archivo in archivos]
    return pd.concat(tablas, ignore_index=True)

def _ordenar_por_tipo(tabla):
    """Ordena las filas según ORDEN_TIPOS (Aleatoria, Feromona, BDI).

    Se crea una columna auxiliar con la posición de cada tipo en la lista,
    se ordena por ella y se borra.s
    """
    posicion = tabla["tipo"].map({tipo: i for i, tipo in enumerate(ORDEN_TIPOS)})
    tabla = tabla.assign(_posicion=posicion)
    tabla = tabla.sort_values("_posicion", kind="stable") # 'stable' mantiene el orden original dentro de cada tipo (por ejemplo, las semillas siguen ordenadas)
    return tabla.drop(columns="_posicion")

##############################################
################## METRICAS ##################
##############################################

def curva_media(datos, columna):
    """
    Calcula la media de una métrica en cada paso, agrupando las simulaciones
    por tipo y promediando entre semillas.

    Si una simulación termina antes que las demás, mantiene su último valor
    para los pasos restantes.
    """
    # Organizar los datos: filas = pasos, columnas = tipo y semilla
    tabla = datos.pivot_table(
        index="paso",
        columns=["tipo", "semilla"],
        values=columna
    )

    # Rellenar los pasos que faltan con el último valor disponible
    tabla = tabla.ffill()

    # Calcular la media entre semillas para cada tipo
    media = tabla.T.groupby(level="tipo").mean().T

    return media

# primer paso en el que se ha recogido la mitad de la comida (NaN si nunca)
def _paso_mitad(simulacion):
    """Primer paso en el que se ha recogido la mitad de la comida inicial.

    'simulacion' son todas las filas (pasos) de UNA simulación.
    Devuelve NaN si la simulación nunca llega a la mitad.
    """
    mitad = simulacion["comida_restante"].iloc[0] / 2              # comida en el paso 0, entre 2
    llegado = simulacion[simulacion["comida_total"] >= mitad]      # pasos en los que ya se ha llegado
    if len(llegado) == 0:
        return float("nan")
    return llegado["paso"].iloc[0]                                 # el primero de ellos


def metricas_por_simulacion(datos):
    """Resume cada simulación en UNA FILA con sus métricas finales.

    Métricas a calcular: 
    
    Cantidad ->         comida_inicial, comida_recogida, porcentaje_recogido
    Rapidez ->          pasos, agota_el_mapa, paso_50
    Energía ->          agentes_finales, movimientos_totales, comida_por_100_mov
    Comunicación ->     mensajes, mensajes_por_comida
    """
    # Agrupar las filas por simulación.
    # dropna=False es necesario porque en el entorno fijo 'periodo_cambio' está vacío (NaN),
    # y por defecto pandas descarta los grupos con claves vacías.
    grupos = datos.groupby(PARAMETROS, dropna=False)

    # Primera fila (paso 0) y última fila (estado final) de cada simulación.
    # set_index pone los parámetros como índice, para que ambas tablas se alineen fila a fila.
    inicio = grupos.head(1).set_index(PARAMETROS)
    fin = grupos.tail(1).set_index(PARAMETROS)

    # Tabla vacía con una fila por simulación; se va rellenando columna a columna
    sim = pd.DataFrame(index=fin.index)

    # Eficacia
    sim["comida_inicial"] = inicio["comida_restante"]
    sim["comida_recogida"] = fin["comida_total"]
    sim["porcentaje_recogido"] = 100 * sim["comida_recogida"] / sim["comida_inicial"]

    # Rapidez
    sim["pasos"] = fin["paso"]                               # duración de la simulación
    sim["agota_el_mapa"] = fin["comida_restante"] == 0       # True / False
    # apply ejecuta _paso_mitad sobre las filas de cada simulación por separado
    sim["paso_50"] = grupos[["paso", "comida_total", "comida_restante"]].apply(_paso_mitad)

    # Eficiencia energética
    # Movimientos de todo el grupo = distancia media por agente x nº de agentes
    sim["agentes_finales"] = fin["agentes_vivos"]
    sim["movimientos_totales"] = fin["distancia_media"] * fin["agentes_vivos"]
    sim["comida_por_100_mov"] = 100 * sim["comida_recogida"] / sim["movimientos_totales"]

    # Coste de comunicación
    sim["mensajes"] = fin["mensajes_total"]
    sim["mensajes_por_comida"] = sim["mensajes"] / sim["comida_recogida"]

    # reset_index devuelve los parámetros a columnas normales
    return _ordenar_por_tipo(sim.reset_index())

def resumen_exp(sim, por="tipo"):
    """Agrupa las simulaciones y calcula la media de cada métrica.

    'sim' es la salida de metricas_por_simulacion().
    'por' indica cómo agrupar:
        "tipo"                    -> una fila por tipo de agente (E1, E2)
        ["tipo", "n_agentes"]     -> una fila por tipo y nº de agentes (E4)

    Cada grupo contiene las 10 semillas de una configuración, así que cada
    valor de la tabla es la media de 10 simulaciones.
    """
    if isinstance(por, str):        # se admite una columna sola o una lista
        por = [por]

    # sort=False mantiene el orden de 'sim' (Aleatoria, Feromona, BDI)
    # Cada línea de agg es:  nombre_en_la_tabla=(columna_de_sim, operación)
    tabla = sim.groupby(por, sort=False).agg(
        comida_media=("comida_recogida", "mean"),
        comida_std=("comida_recogida", "std"),             # variabilidad entre semillas
        porcentaje=("porcentaje_recogido", "mean"),
        sims_que_agotan=("agota_el_mapa", "sum"),          # suma de True = cuántas lo agotan
        pasos_medios=("pasos", "mean"),
        paso_50_medio=("paso_50", "mean"),                 # la media ignora los NaN
        sims_que_llegan_50=("paso_50", "count"),           # count no cuenta los NaN
        comida_por_100_mov=("comida_por_100_mov", "mean"),
        mensajes=("mensajes", "mean"),
        mensajes_por_comida=("mensajes_por_comida", "mean"),
    )
    return tabla.round(2)
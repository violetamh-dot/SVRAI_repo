import matplotlib.pyplot as plt
from SVRAI_utils.metrics import ORDEN_TIPOS

def _como_tupla(clave):
    """Al agrupar por una columna, pandas da claves sueltas ("BDI");
    al agrupar por varias, da tuplas (("BDI", 60)). Esto lo unifica a tupla."""
    return clave if isinstance(clave, tuple) else (clave,)

def _etiqueta(clave, por):
    """Texto para la leyenda: "BDI" o "BDI | n_agentes=60"."""
    clave = _como_tupla(clave)
    partes = [str(clave[0])]                               # el tipo de agente
    for columna, valor in zip(por[1:], clave[1:]):         # el resto de parámetros
        partes.append(f"{columna}={valor}")
    return " | ".join(partes)

def curva_metrica(datos, columna="comida_total", por="tipo", titulo="", ylabel=None,
                   linea_horizontal=None, marcar_eventos=True):
    """Evolución de una métrica a lo largo de los pasos: media ± desviación entre semillas.

    'datos' es la tabla de pasos (el CSV), no la de simulaciones.
    Se dibuja una curva por grupo de 'por' y una banda sombreada de ± 1 desviación.
    linea_horizontal: línea de referencia (ejemplo: 360 = comida inicial).
    marcar_eventos: líneas verticales donde hubo un cambio de fuente o un fallo.
    """
    if isinstance(por, str):
        por = [por]

    # pivot_table crea una matriz con una fila por paso y una columna por simulación
    # (cada columna se identifica por los valores de 'por' + la semilla).
    curvas = datos.pivot_table(index="paso", columns=por + ["semilla"], values=columna)

    # Las simulaciones que terminan antes (por agotar el mapa) tienen huecos al final.
    # ffill rellena esos huecos repitiendo su último valor: la comida recogida ya no cambia.
    curvas = curvas.ffill()

    # Media y desviación entre semillas para cada paso.
    # .T traspone (simulaciones en filas) para poder agrupar por 'por' y luego se deshace.
    media = curvas.T.groupby(level=por, sort=False).mean().T
    desv = curvas.T.groupby(level=por, sort=False).std().T

    # Orden de las curvas en la leyenda: primero según ORDEN_TIPOS, luego por el resto de valores
    claves = sorted(media.columns,
                    key=lambda c: (ORDEN_TIPOS.index(_como_tupla(c)[0]), str(c)))

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for clave in claves:
        ax.plot(media.index, media[clave], label=_etiqueta(clave, por))
        ax.fill_between(media.index,                       # banda de ± 1 desviación
                        media[clave] - desv[clave],
                        media[clave] + desv[clave], alpha=0.2)

    if linea_horizontal is not None:
        ax.axhline(linea_horizontal, color="gray", ls="--", lw=0.8)

    if marcar_eventos:
        # Pasos en los que la columna 'evento' tiene algo escrito
        hay_evento = datos["evento"].notna() & (datos["evento"] != "")
        for paso in datos.loc[hay_evento, "paso"].unique():
            ax.axvline(paso, color="gray", ls=":", lw=0.8)

    ax.set(xlabel="Paso", ylabel=ylabel or columna, title=titulo)
    ax.legend(fontsize=8)
    plt.tight_layout()

def analisis_semilla(sim, columna="comida_recogida", por="tipo", titulo="", ylabel=None):
    """Cómo varía una métrica de una simulación (semilla) a otra.

    Cada caja resume las semillas de un grupo: la línea es la mediana, la caja
    va del percentil 25 al 75 y los círculos son valores atípicos.
    """
    if isinstance(por, str):
        por = [por]

    # Para cada grupo: su clave y los valores de la métrica (uno por semilla)
    grupos = [(clave, filas[columna].dropna())
              for clave, filas in sim.groupby(por, sort=False)]

    # Etiqueta del eje x: un valor por línea
    etiquetas = ["\n".join(str(v) for v in _como_tupla(clave)) for clave, _ in grupos]

    ancho = max(7, 1.3 * len(grupos))                      # más ancha si hay muchas cajas
    fig, ax = plt.subplots(figsize=(ancho, 4))
    ax.boxplot([valores for _, valores in grupos])
    ax.set_xticks(range(1, len(grupos) + 1), etiquetas)
    ax.set(title=titulo, ylabel=ylabel or columna, xlabel=" / ".join(por))
    plt.tight_layout()

def grafica_resumen(tabla, columna, titulo="", ylabel=None):
    """Barras con una columna de la tabla resumen (una barra por fila de la tabla)."""
    ax = tabla[columna].plot.bar(rot=0, figsize=(7, 4))
    ax.set(title=titulo, xlabel="", ylabel=ylabel or columna)
    plt.tight_layout()

def analisis_agentes(tabla, columna, eje_x, titulo="", ylabel=None):
    """Una línea por tipo de agente frente a un parámetro (por ejemplo n_agentes en el exp4).

    'tabla' debe ser una tabla resumen agrupada por ["tipo", eje_x].
    """
    # unstack pasa los tipos de agente de filas a columnas: una columna = una línea
    datos = tabla[columna].unstack("tipo")
    datos = datos[[t for t in ORDEN_TIPOS if t in datos.columns]]   # orden de las líneas
    datos = tabla[columna].unstack("tipo").sort_index()
    ax = datos.plot(marker="o", figsize=(7, 4))
    ax.set(title=titulo, xlabel=eje_x, ylabel=ylabel or columna)
    plt.tight_layout()

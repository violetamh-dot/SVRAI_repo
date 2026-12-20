import numpy as np                                      # operaciones con tablas, para la feromona y las medias
from mesa import Model                                  # clase base de Mesa para una simulación
from mesa.datacollection import DataCollector           # guarda las métricas en cada paso
from mesa.discrete_space import OrthogonalMooreGrid     # cuadrícula en la que cada casilla tiene 8 vecinas
from dataclasses import dataclass                       # crea clases que solo guardan datos


class ColoniaModel(Model):
    """Entorno de la simulación, con el nido, la comida, los obstáculos y la feromona.

    Guarda el estado del mundo y ofrece a los agentes lo que pueden consultar y modificar.
    No decide por ellos, cada agente elige sus acciones de forma autónoma.

    Propiedades del entorno:
    - Discreto, porque es una cuadrícula y el tiempo avanza en pasos.
    - Multiagente y cooperativo, porque todos los agentes llevan comida al mismo nido.
    - Parcialmente observable, porque cada agente solo percibe sus casillas vecinas.
    - Dinámico, porque entre dos turnos de un agente cambian la comida, la feromona y los demás.
    - Estocástico, porque el orden de actuación y parte de las decisiones dependen del azar.
    - Secuencial, porque cada acción influye en las decisiones futuras.
    """

    def __init__(
        self,
        ancho=50,                   # número de casillas en horizontal
        alto=50,                    # número de casillas en vertical
        n_agentes=30,               # cuántos agentes se crean
        tipo_agente=None,           # clase de los agentes, con None el entorno queda vacío
        n_fuentes=4,                # cuántas fuentes de comida hay
        comida_por_casilla=10,      # unidades en cada casilla, una fuente ocupa 3x3 y tiene 90
        densidad_obstaculos=0.05,   # probabilidad de que una casilla sea obstáculo
        evaporacion=0.05,           # fracción de feromona que se pierde en cada paso
        difusion=0.1,               # fracción de feromona que pasa a las casillas vecinas
        semilla=None,               # fija el azar, con la misma semilla se repite el experimento
    ):
        # inicia la parte de Mesa, que crea self.random (azar), self.agents y self.steps
        super().__init__(rng=semilla)

        # parámetros que otros métodos necesitan después
        self.ancho, self.alto = ancho, alto
        self.evaporacion = evaporacion
        self.difusion = difusion

        # CUADRÍCULA Y CAPAS

        # torus=False indica que los bordes no se conectan, quien llega al borde no sale por el otro lado
        # random=self.random hace que la cuadrícula use el mismo azar que el modelo
        self.grid = OrthogonalMooreGrid((ancho, alto), torus=False, random=self.random)

        # una capa es una tabla con un valor por casilla
        # se lee casilla a casilla (cell.comida) o entera (self.grid.comida.data)
        self.grid.create_property_layer("feromona", default_value=0.0)                    # cantidad de feromona
        self.grid.create_property_layer("comida", default_value=0, dtype=int)             # unidades de comida
        self.grid.create_property_layer("obstaculo", default_value=False, dtype=bool)     # True si hay obstáculo

        # MEDIDAS DE RENDIMIENTO

        self.comida_total = 0   # unidades entregadas en el nido desde el inicio
        self.comida_paso = 0    # unidades entregadas solo en el paso actual

        # CONSTRUCCIÓN DEL ENTORNO

        # el orden importa, las fuentes necesitan la posición del nido
        # y los obstáculos necesitan saber dónde están el nido y la comida
        self.fuentes = []    # casilla central de cada fuente, se crea vacía una sola vez
        self._colocar_nido()
        self._colocar_fuentes(n_fuentes, comida_por_casilla)
        self._colocar_obstaculos(densidad_obstaculos)
        self._crear_agentes(tipo_agente, n_agentes)

        # RECOGIDA DE DATOS

        # model_reporters asocia el nombre de cada métrica con la forma de obtenerla
        # un texto es el nombre de un atributo del modelo
        # una función lambda recibe el modelo (m) y calcula el valor
        self.datacollector = DataCollector(
            model_reporters={
                "comida_paso": "comida_paso",
                "comida_total": "comida_total",
                # comida que queda en las casillas, no incluye la que transportan los agentes
                "comida_restante": lambda m: int(m.grid.comida.data.sum()),
                # movimientos medios por agente (energía), vale 0 si no hay agentes
                # para no calcular la media de una lista vacía
                "distancia_media": lambda m: (
                    np.mean([a.distancia_recorrida for a in m.agents]) if len(m.agents) else 0
                ),
            }
        )
        # guarda el estado inicial, antes del primer paso
        self.datacollector.collect(self)

    # PREPARACIÓN DEL ENTORNO
    # el guion bajo inicial indica que son métodos de uso interno

    def _colocar_nido(self):
        """Sitúa el nido en la casilla central."""
        # // es la división entera, porque las coordenadas no pueden tener decimales
        self.nido = self.grid[(self.ancho // 2, self.alto // 2)]

    def _colocar_fuentes(self, n_fuentes, comida_por_casilla):
        """Añade fuentes al azar hasta que haya n_fuentes en total.

        Quedan lejos del nido y separadas entre sí. Las que ya existen no se modifican,
        así que puede llamarse durante la simulación para añadir una fuente nueva.
        """
        # distancia mínima al nido, una cuarta parte del lado menor (12 en un mapa de 50x50)
        # así hay que explorar para encontrarlas
        distancia_minima = min(self.ancho, self.alto) // 4

        # prueba posiciones al azar hasta tener todas las fuentes
        while len(self.fuentes) < n_fuentes:
            # randrange no incluye el límite superior
            # evita el borde para que la fuente de 3x3 quepa entera
            x = self.random.randrange(1, self.ancho - 1)
            y = self.random.randrange(1, self.alto - 1)
            centro = self.grid[(x, y)]

            # continue descarta la posición y vuelve a probar con otra
            if self.distancia_al_nido(centro) < distancia_minima:
                continue    # demasiado cerca del nido
            if any(self._distancia(centro, f) < 4 for f in self.fuentes):
                continue    # demasiado cerca de otra fuente, así no se tocan ni se solapan

            self.fuentes.append(centro)    # posición válida

            # dx y dy son el desplazamiento respecto al centro
            # sus combinaciones recorren el centro y las 8 casillas que lo rodean
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    self.grid.comida.data[x + dx, y + dy] = comida_por_casilla

    def _colocar_obstaculos(self, densidad):
        """Convierte casillas en obstáculos al azar, con probabilidad igual a densidad."""
        for cell in self.grid.all_cells:
            # respeta la comida y deja despejado el nido y 2 casillas a su alrededor
            if cell.comida > 0 or self.distancia_al_nido(cell) <= 2:
                continue
            # random() da un número entre 0 y 1, es menor que 0.05 el 5 % de las veces
            if self.random.random() < densidad:
                cell.obstaculo = True

    def _crear_agentes(self, tipo_agente, n_agentes):
        """Crea los agentes, todos del mismo tipo y en el nido."""
        if tipo_agente is None:    # permite crear el entorno sin agentes
            return
        # tipo_agente es una clase, al llamarla se crea un agente
        # no hace falta guardarlo, al crearse queda registrado en self.agents
        for _ in range(n_agentes):
            tipo_agente(self, self.nido)

    # CONSULTAS Y ACCIONES DISPONIBLES PARA LOS AGENTES

    def _distancia(self, a, b):
        """Distancia de Chebyshev, los pasos entre a y b si no hubiera obstáculos.

        Un paso en diagonal avanza a la vez en horizontal y en vertical. Por eso el número
        de pasos es la mayor de las dos diferencias, y no su suma.
        También es la heurística de A* y el coste de las propuestas en Contract Net.
        """
        (x1, y1), (x2, y2) = a.coordinate, b.coordinate    # coordenadas de cada casilla
        return max(abs(x1 - x2), abs(y1 - y2))

    def distancia_al_nido(self, cell):
        """Distancia desde una casilla hasta el nido."""
        return self._distancia(cell, self.nido)

    def es_libre(self, cell):
        """Devuelve True si la casilla no es un obstáculo. Puede haber otros agentes en ella."""
        return not cell.obstaculo

    def hay_comida(self, cell):
        """Devuelve True si queda comida en la casilla."""
        return cell.comida > 0

    def coger_comida(self, cell):
        """Retira una unidad de comida. Devuelve True si lo consigue."""
        # comprueba y resta en la misma llamada, y los agentes actúan de uno en uno
        # por eso dos agentes nunca pueden llevarse la misma unidad
        if cell.comida > 0:
            cell.comida -= 1
            return True
        return False

    def entregar_comida(self):
        """Suma una unidad entregada en el nido a las dos medidas."""
        self.comida_total += 1
        self.comida_paso += 1

    def depositar_feromona(self, cell, cantidad=1.0):
        """Añade feromona a la casilla. Se acumula, así que un camino muy usado atrae más."""
        cell.feromona += cantidad

    # DINÁMICA DEL ENTORNO

    def actualizar_feromona(self):
        """Evapora y difunde la feromona de todas las casillas a la vez.

        La evaporación hace que el sistema olvide los rastros que ya nadie refuerza, como los
        de una fuente agotada. La difusión ensancha el rastro y lo hace más fácil de percibir.
        """
        # F es la tabla de feromona, la original y no una copia, los cambios afectan al entorno
        F = self.grid.feromona.data

        # evaporación, con 0.05 cada casilla conserva el 95 %
        F *= 1 - self.evaporacion

        # P es una copia de F con un marco de ceros
        # gracias a él las casillas del borde también tienen 8 vecinas
        P = np.pad(F, 1)

        # suma_vecinas contiene, para cada casilla, la feromona total de sus 8 vecinas
        # cada término es la tabla desplazada una casilla en una dirección
        # al sumar las 8 se obtiene el resultado sin recorrer las casillas con un bucle
        suma_vecinas = (
            P[:-2, :-2] + P[:-2, 1:-1] + P[:-2, 2:]     # vecinas con x menor
            + P[1:-1, :-2] + P[1:-1, 2:]                # vecinas con la misma x, sin la propia casilla
            + P[2:, :-2] + P[2:, 1:-1] + P[2:, 2:]      # vecinas con x mayor
        )

        # difusión, con 0.1 el valor nuevo es el 90 % del propio más el 10 % de la media de las vecinas
        # los corchetes escriben dentro de la misma tabla, sin ellos F sería otra y el entorno no cambiaría
        F[:] = (1 - self.difusion) * F + self.difusion * suma_vecinas / 8

        # los obstáculos no retienen feromona
        # la tabla de True y False selecciona solo las casillas con obstáculo
        F[self.grid.obstaculo.data] = 0.0

    def step(self):
        """Un paso de simulación. Actúan los agentes, cambia el entorno y se guardan los datos."""
        self.comida_paso = 0               # reinicia la medida del paso
        # cada agente ejecuta su step(), uno detrás de otro y en un orden que se sortea en cada paso
        # así ninguno tiene siempre la ventaja de actuar primero
        self.agents.shuffle_do("step")
        self.actualizar_feromona()         # evaporación y difusión, cuando ya han actuado todos
        self.datacollector.collect(self)   # guarda las métricas de este paso

        # condición de parada, no queda comida en ninguna casilla
        # running es el atributo de Mesa que indica si la simulación debe continuar
        if self.grid.comida.data.sum() == 0:
            self.running = False


# @dataclass genera el constructor a partir de los campos, en este mismo orden
@dataclass
class Mensaje:
    """Mensaje entre agentes, versión simplificada de FIPA-ACL.

    Separa el performativo, que es la intención comunicativa, del contenido.
    Todos los agentes interpretan igual la fuente y el coste. Esa es su ontología compartida,
    y sin ella no se podrían comparar las propuestas.
    """
    tipo: str              # performativo, puede ser CFP, PROPOSE, REFUSE, ACCEPT o REJECT
    emisor: object         # agente que lo envía
    receptor: object       # agente que lo recibe
    fuente: object = None  # contenido, casilla de la fuente de la que trata
    coste: float = None    # contenido, distancia hasta la fuente, solo se usa en PROPOSE


class ColoniaComunicacionModel(ColoniaModel):
    """El mismo entorno con comunicación explícita entre agentes.

    Hereda todo de ColoniaModel, así la comparación entre mecanismos de coordinación es justa.
    Añade el envío de mensajes, su recuento como métrica y el parámetro max_recolectoras
    de Contract Net. Solo transporta los mensajes, el protocolo lo siguen los agentes.
    """

    def __init__(self, max_recolectoras=5, **kwargs):
        # se definen antes de super().__init__() porque ahí se crean los agentes
        # así ya están disponibles si algún agente los necesita al crearse
        self.max_recolectoras = max_recolectoras  # máximo de propuestas que acepta un manager por CFP
        self.mensajes_total = 0                   # mensajes enviados desde el inicio
        self.mensajes_paso = 0                    # mensajes enviados solo en el paso actual

        # construye el entorno y los agentes igual que ColoniaModel
        # **kwargs reúne los demás parámetros (n_agentes, semilla...) y los pasa sin cambios
        super().__init__(**kwargs)

        # sustituye el recolector de datos por otro que también registra los mensajes
        self.datacollector = DataCollector(
            model_reporters={
                **self.datacollector.model_reporters,  # copia las métricas de ColoniaModel
                "mensajes_paso": "mensajes_paso",
                "mensajes_total": "mensajes_total",
            }
        )
        # el recolector nuevo está vacío, por eso vuelve a guardar el estado inicial
        self.datacollector.collect(self)

    def enviar(self, mensaje):
        """Entrega el mensaje en el buzón del receptor, que lo leerá en su próximo turno."""
        mensaje.receptor.buzon.append(mensaje)
        # cada mensaje cuenta como coste de comunicación
        self.mensajes_total += 1
        self.mensajes_paso += 1

    def step(self):
        """Un paso de simulación que además reinicia el recuento de mensajes."""
        self.mensajes_paso = 0
        super().step()    # el resto es igual que en ColoniaModel
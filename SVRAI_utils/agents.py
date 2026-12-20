from mesa.discrete_space import CellAgent   # agente de Mesa que ocupa una casilla de la cuadrícula
import heapq                                # cola con prioridad, la usa A* para ordenar la frontera
from SVRAI_utils.models import Mensaje      # mensaje que intercambian los agentes BDI


class BaseAgent(CellAgent):
    """Parte común a todos los agentes, con el ciclo percepción, decisión y acción.

    Reúne los sensores (percibir) y los actuadores (moverse, coger y entregar comida).
    La función del agente, que convierte percepciones en acciones, queda sin definir.
    Cada subclase la implementa en decidir_y_actuar() según su arquitectura.
    """

    def __init__(self, model, cell):
        super().__init__(model)         # registra el agente en el modelo, que hace de entorno
        self.cell = cell                # casilla que ocupa ahora, al principio es el nido
        self.lleva_comida = False       # estado interno, True si transporta una unidad de comida
        self.distancia_recorrida = 0    # medida de rendimiento, movimientos hechos (energía gastada)

    # PERCEPCIÓN (sensores)

    def percibir(self):
        """Devuelve las casillas vecinas transitables, es decir, sin obstáculo.

        La percepción es local. El agente solo ve las casillas contiguas, así que
        para él el entorno es parcialmente observable.
        """
        # neighborhood son las casillas contiguas a la actual
        # es_libre descarta los obstáculos, por lo que ninguna decisión posterior puede elegirlos
        return [c for c in self.cell.neighborhood if self.model.es_libre(c)]

    # ACCIONES BÁSICAS (actuadores)

    def mover_a(self, casilla):
        """Mueve el agente a la casilla indicada. Todo movimiento pasa por aquí."""
        self.cell = casilla              # al cambiar cell, Mesa actualiza la posición en la cuadrícula
        self.distancia_recorrida += 1    # cada movimiento cuesta 1, también en diagonal

    def mover_al_azar(self, vecinas):
        """Exploración. Se mueve a una vecina elegida al azar, todas con la misma probabilidad."""
        if vecinas:    # si está rodeado de obstáculos la lista está vacía y no se mueve
            # self.random es el generador del modelo, con la misma semilla se repite el experimento
            self.mover_a(self.random.choice(vecinas))

    def volver_al_nido(self, vecinas):
        """Da un paso hacia el nido con una estrategia voraz.

        Elige la vecina que más le acerca en este momento, sin planificar el camino entero.
        Es rápido, pero un obstáculo puede dejarlo en un óptimo local, una casilla desde la
        que ninguna vecina mejora la distancia. Para salir de ahí da un paso al azar.
        """
        # d_actual es la distancia al nido desde la casilla que ocupa
        d_actual = self.model.distancia_al_nido(self.cell)

        # mejores son las vecinas que están estrictamente más cerca del nido
        mejores = [c for c in vecinas if self.model.distancia_al_nido(c) < d_actual]

        if mejores:
            # d_min es la menor distancia al nido que puede alcanzar con un paso
            d_min = min(self.model.distancia_al_nido(c) for c in mejores)

            # candidatas son todas las vecinas empatadas a esa distancia mínima
            candidatas = [c for c in mejores if self.model.distancia_al_nido(c) == d_min]

            # el empate se rompe al azar para no favorecer siempre la misma dirección
            self.mover_a(self.random.choice(candidatas))
        else:
            # óptimo local, acepta un paso que no mejora para poder rodear el obstáculo
            self.mover_al_azar(vecinas)

    def intentar_coger_comida(self):
        """Coge una unidad de comida de su casilla. Devuelve True si lo consigue."""
        # coger_comida es del modelo porque la comida pertenece al entorno
        # resta una unidad de la casilla y devuelve False si no quedaba ninguna
        if self.model.coger_comida(self.cell):
            self.lleva_comida = True
            return True
        return False

    def intentar_entregar_comida(self):
        """Entrega la comida si está en el nido. Devuelve True si lo consigue."""
        # tienen que cumplirse las dos condiciones, llevar comida y estar en el nido
        if self.lleva_comida and self.cell == self.model.nido:
            self.model.entregar_comida()    # el modelo suma la unidad al total recolectado
            self.lleva_comida = False       # queda disponible para buscar más
            return True
        return False

    # CICLO DEL AGENTE

    def step(self):
        """Un ciclo completo. El modelo lo ejecuta una vez por agente en cada paso."""
        vecinas = self.percibir()         # percepción
        self.decidir_y_actuar(vecinas)    # decisión y acción

    def decidir_y_actuar(self, vecinas):
        """Función del agente. Recibe la percepción y ejecuta una acción."""
        # da error si una subclase olvida definirla, así el fallo no pasa desapercibido
        raise NotImplementedError


class RandomAgent(BaseAgent):
    """Agente reactivo que explora al azar. Es la línea base (baseline) de la comparativa.

    Funciona con reglas condición-acción. No planifica, no se comunica y no recuerda
    dónde encontró comida. Cualquier mecanismo de coordinación útil debería superarlo.
    """

    def decidir_y_actuar(self, vecinas):
        if self.lleva_comida:
            # si ya está en el nido entrega la comida, y si no, se acerca un paso
            if not self.intentar_entregar_comida():
                self.volver_al_nido(vecinas)
        else:
            # si hay comida en su casilla la coge, y si no, sigue explorando
            if not self.intentar_coger_comida():
                self.mover_al_azar(vecinas)


class PheromoneAgent(BaseAgent):
    """Agente reactivo que se coordina con los demás mediante feromona.

    No envía mensajes. Deja feromona en las casillas y los otros agentes reaccionan a ella,
    de modo que la coordinación es indirecta y pasa por el entorno (estigmergia).
    Los caminos entre el nido y la comida son un comportamiento emergente, porque ningún
    agente los tiene programados ni conoce el patrón global.

    Las reglas están ordenadas por prioridad. Si una se cumple, inhibe a las siguientes.
    1. Evitar obstáculos. Ya está resuelta en percibir(), que no devuelve esas casillas.
    2. Si lleva comida, volver al nido dejando feromona. Si está sobre comida, cogerla.
    3. Si percibe un rastro, seguirlo sin acercarse al nido.
    4. Si no se cumple nada de lo anterior, explorar al azar.
    """

    def __init__(self, model, cell, cantidad_feromona=1.0, prob_seguir=0.8, umbral=0.01):
        super().__init__(model, cell)
        self.cantidad_feromona = cantidad_feromona  # feromona que deposita cada vez que marca una casilla
        self.prob_seguir = prob_seguir              # probabilidad de explotar el rastro, el resto explora
        self.umbral = umbral                        # con este nivel de feromona o menos, ignora el rastro

    def decidir_y_actuar(self, vecinas):
        # Regla 2, lleva comida y su prioridad es volver al nido
        if self.lleva_comida:
            if not self.intentar_entregar_comida():
                # primero marca la casilla que va a dejar y después avanza
                self.model.depositar_feromona(self.cell, self.cantidad_feromona)
                self.volver_al_nido(vecinas)
            return    # inhibe las reglas de menor prioridad

        # Regla 2, está sobre comida y la coge
        if self.intentar_coger_comida():
            # marca también la fuente para que el rastro llegue hasta ella
            self.model.depositar_feromona(self.cell, self.cantidad_feromona)
            return    # coger comida consume el paso, la vuelta empieza en el siguiente

        # Regla 3, sigue el rastro si existe
        siguiente = self.elegir_por_feromona(vecinas)    # mejor casilla del rastro, o None
        # self.random.random() da un número entre 0 y 1, es menor que 0.8 el 80 % de las veces
        # así equilibra explotación (seguir el rastro) y exploración (buscar fuentes nuevas)
        if siguiente is not None and self.random.random() < self.prob_seguir:
            self.mover_a(siguiente)
            return

        # Regla 4, no hay rastro o ha tocado explorar
        self.mover_al_azar(vecinas)

    def elegir_por_feromona(self, vecinas):
        """Devuelve la vecina con más feromona que no acerque al nido, o None si no hay rastro.

        El rastro une el nido con la comida, pero la feromona no indica el sentido.
        Descartar las casillas más cercanas al nido evita recorrerlo al revés.
        """
        # d_actual es la distancia al nido desde la casilla que ocupa
        d_actual = self.model.distancia_al_nido(self.cell)

        # candidatas son las vecinas que cumplen las dos condiciones
        # tienen feromona por encima del umbral y están igual o más lejos del nido
        candidatas = [
            c for c in vecinas
            if c.feromona > self.umbral and self.model.distancia_al_nido(c) >= d_actual
        ]
        if not candidatas:
            return None

        # key indica a max que compare las casillas por su nivel de feromona
        return max(candidatas, key=lambda c: c.feromona)


def a_estrella(model, inicio, objetivo):
    """Búsqueda informada A*. Devuelve el camino más corto que esquiva los obstáculos.

    El resultado es la lista de casillas por recorrer, sin incluir la de inicio.
    Si no existe camino, devuelve una lista vacía.

    En cada iteración expande el nodo de la frontera con menor f(n) = g(n) + h(n).
    g(n) es el coste real desde el inicio hasta n. Cada movimiento cuesta 1, también en
    diagonal, porque cada casilla tiene 8 vecinas.
    h(n) es la heurística, una estimación del coste que falta desde n hasta el objetivo.
    Se usa la distancia de Chebyshev, los pasos que harían falta si no hubiera obstáculos.

    Los obstáculos solo pueden alargar el camino, así que h nunca sobreestima el coste real.
    Eso la hace admisible y garantiza que el camino encontrado es óptimo.
    """
    if inicio == objetivo:
        return []    # ya está en el objetivo, no hay nada que recorrer

    h = model._distancia    # función heurística, se guarda con el nombre corto h
    contador = 0            # orden de llegada a la cola, rompe los empates de f
                            # sin él, heapq compararía dos casillas entre sí y daría error

    # abiertos es la frontera, los nodos descubiertos que faltan por expandir
    # cada elemento es (f, contador, casilla), y al inicio f es igual a h porque g vale 0
    abiertos = [(h(inicio, objetivo), contador, inicio)]

    coste = {inicio: 0}       # g(n), menor coste conocido desde el inicio hasta cada casilla
    padre = {inicio: None}    # casilla desde la que se llegó a cada una, sirve para reconstruir el camino

    while abiertos:    # si la frontera se vacía, no existe camino
        # heappop saca el nodo con menor f, los guiones bajos ignoran f y contador
        _, _, actual = heapq.heappop(abiertos)

        # el objetivo se comprueba al sacarlo de la frontera y no al descubrirlo
        # al descubrirlo aún podría existir otro camino más corto hasta él
        if actual == objetivo:
            camino = []
            while actual != inicio:         # retrocede de padre en padre hasta el inicio
                camino.append(actual)
                actual = padre[actual]
            return camino[::-1]             # se construyó al revés, así que se invierte

        # expande el nodo, es decir, genera sus sucesores
        for vecina in actual.neighborhood:
            if not model.es_libre(vecina):
                continue                    # un obstáculo no es un sucesor válido

            nuevo_coste = coste[actual] + 1    # g de la vecina si se llega desde actual

            # solo interesa si es la primera vez que se alcanza o si este camino es más corto
            # una casilla sin coste conocido cuenta como infinito, por eso siempre entra
            if nuevo_coste < coste.get(vecina, float("inf")):
                coste[vecina] = nuevo_coste
                padre[vecina] = actual
                contador += 1
                # entra en la frontera con f = g + h
                heapq.heappush(abiertos, (nuevo_coste + h(vecina, objetivo), contador, vecina))

    return []    # frontera agotada sin alcanzar el objetivo


class BDI_Agent(BaseAgent):
    """Agente con arquitectura híbrida de tres capas.

    Capa deliberativa, con el modelo BDI.
        Creencias, lo que cree sobre el mundo. Son las fuentes que conoce, la que tiene
        asignada y si lleva comida. Pueden estar incompletas o desactualizadas.
        Deseos, los estados que querría alcanzar. Son explorar, recolectar y volver al nido.
        Intención, el deseo que persigue ahora junto con el plan para cumplirlo, un camino
        de A*. Persiste entre pasos y solo se reconsidera si hay un motivo.

    Capa reactiva. Si la siguiente casilla del plan está ocupada, se aparta. Tiene
    prioridad sobre el plan, que se descarta y se vuelve a calcular.

    Capa social. Reparte el trabajo con el protocolo Contract Net, sin controlador central.
        1. Anuncio. El agente que descubre una fuente actúa como manager y envía un CFP
           (petición de propuestas) a todos los demás.
        2. Propuestas. Cada agente libre responde PROPOSE con su coste, que es su distancia
           a la fuente. Los ocupados responden REFUSE.
        3. Adjudicación. Cuando vence el plazo, el manager envía ACCEPT a las propuestas más
           baratas, hasta max_recolectoras, y REJECT al resto.
        4. Ejecución. Los contractors elegidos van a la fuente y recolectan.
    """

    # constantes de clase, iguales para todos los agentes BDI y medidas en pasos de simulación
    ESPERA_PROPUESTAS = 2   # plazo que da el manager para recibir propuestas antes de adjudicar
    ESPERA_RESPUESTA = 5    # espera máxima de un contractor tras enviar su propuesta

    def __init__(self, model, cell):
        super().__init__(model, cell)
        # Creencias
        self.fuentes_conocidas = set()   # casillas donde cree que hay comida, un set evita repetidos
        self.fuente_asignada = None      # fuente en la que trabaja, None si no tiene tarea
        # Intención
        self.plan = []                   # casillas que le quedan por recorrer, en orden
        self.destino = None              # casilla a la que lleva el plan
        # Comunicación
        self.buzon = []                  # mensajes recibidos que aún no ha leído
        self.cfp_abierto = None          # datos de su CFP en curso si es manager, si no, None
        self.oferta_pendiente = None     # (manager, paso del envío) si espera respuesta, si no, None

    def decidir_y_actuar(self, vecinas):
        """Ciclo deliberativo. Actualiza creencias, elige un deseo y actúa.

        Los deseos se comprueban por prioridad y cada return cierra el paso, de modo que
        en cada paso se ejecuta como mucho una acción física.
        """
        # capa social, va primero para decidir con las creencias actualizadas
        self.procesar_mensajes()
        self.gestionar_contract_net()

        # Deseo 1, si lleva comida quiere volver al nido
        if self.lleva_comida:
            if not self.intentar_entregar_comida():
                self.ir_hacia(self.model.nido, vecinas)
            return

        # si está sobre comida la coge, tanto en su fuente como en una que encuentra de paso
        if self.intentar_coger_comida():
            # sin tarea asignada significa que la ha encontrado explorando
            if self.fuente_asignada is None:
                self.descubrir_fuente(self.cell)
            return

        # Deseo 2, si tiene una fuente asignada quiere recolectar en ella
        if self.fuente_asignada is not None:
            if self.cell == self.fuente_asignada:
                # ha llegado, pero la casilla está vacía porque no ha podido coger nada
                self.buscar_comida_alrededor(vecinas)
            else:
                self.ir_hacia(self.fuente_asignada, vecinas)
            return

        # Deseo 3, si no tiene tarea quiere explorar
        # con_comida son las vecinas en las que percibe comida
        con_comida = [c for c in vecinas if self.model.hay_comida(c)]
        if con_comida:
            self.mover_a(self.random.choice(con_comida))
        else:
            self.mover_al_azar(vecinas)

    # CREENCIAS SOBRE LAS FUENTES

    def descubrir_fuente(self, cell):
        """Registra la fuente que acaba de encontrar y, si es nueva, la anuncia a los demás."""
        # una fuente ocupa varias casillas juntas, así que a 2 pasos o menos de una
        # conocida se considera la misma y no se anuncia otra vez
        # se calcula antes de añadir cell, si no, la encontraría siempre a distancia 0
        ya_conocida = any(self.model._distancia(cell, f) <= 2 for f in self.fuentes_conocidas)

        self.fuente_asignada = cell         # se asigna la tarea a sí mismo
        self.fuentes_conocidas.add(cell)    # creencia nueva

        # solo gestiona un CFP a la vez
        if not ya_conocida and self.cfp_abierto is None:
            self.lanzar_cfp(cell)

    def buscar_comida_alrededor(self, vecinas):
        """Revisa su creencia sobre la fuente cuando la casilla asignada se ha vaciado."""
        # con_comida son las vecinas en las que percibe comida
        con_comida = [c for c in vecinas if self.model.hay_comida(c)]
        if con_comida:
            # la fuente sigue activa, cambia la tarea a una casilla contigua con comida
            nueva = self.random.choice(con_comida)
            self.fuente_asignada = nueva
            self.mover_a(nueva)
        else:
            # la da por agotada, la intención ya no es posible y por eso la abandona
            self.fuentes_conocidas.discard(self.fuente_asignada)    # discard no falla si no estaba
            self.fuente_asignada = None
            self.plan, self.destino = [], None

    # INTENCIÓN Y CAPA REACTIVA

    def ir_hacia(self, destino, vecinas):
        """Avanza un paso hacia el destino siguiendo el plan de A*."""
        # la intención persiste, solo replanifica si cambia el destino o no queda plan
        if destino != self.destino or not self.plan:
            self.destino = destino
            self.plan = a_estrella(self.model, self.cell, destino)
            if not self.plan:    # A* no ha encontrado camino
                self.mover_al_azar(vecinas)
                return

        siguiente = self.plan[0]    # próxima casilla del plan, la consulta sin sacarla todavía

        # capa reactiva, comprueba si hay otro agente justo antes de moverse
        ocupada = len(siguiente.agents) > 0

        # en el nido y en el destino se permite coincidir porque varios agentes van al mismo sitio
        if ocupada and siguiente != self.model.nido and siguiente != destino:
            vacias = [c for c in vecinas if len(c.agents) == 0]    # vecinas sin ningún agente
            if vacias:
                self.mover_a(self.random.choice(vacias))
                # se ha salido del camino, el plan ya no vale y se recalcula en el siguiente paso
                self.plan = []
                return
            # si no hay ninguna vacía sigue el plan y comparte casilla, así no se bloquea

        # pop(0) saca la primera casilla del plan y el agente se mueve a ella
        self.mover_a(self.plan.pop(0))

    # CAPA SOCIAL (Contract Net)

    def procesar_mensajes(self):
        """Lee el buzón y reacciona según el performativo de cada mensaje.

        El performativo (msg.tipo) es la intención comunicativa del mensaje.
        El contenido es la fuente de la que trata y, en un PROPOSE, también el coste.
        """
        for msg in self.buzon:
            # recibe un anuncio, actúa como posible contractor
            if msg.tipo == "CFP":
                # aprende que existe la fuente aunque luego no participe
                self.fuentes_conocidas.add(msg.fuente)
                if self.esta_libre():
                    # su coste es la distancia en pasos, una estimación que no cuenta obstáculos
                    coste = self.model._distancia(self.cell, msg.fuente)
                    # Mensaje recibe performativo, emisor, receptor, fuente y coste
                    self.model.enviar(Mensaje("PROPOSE", self, msg.emisor, msg.fuente, coste))
                    # guarda a quién ha hecho la oferta y en qué paso para controlar la espera
                    self.oferta_pendiente = (msg.emisor, self.model.steps)
                else:
                    self.model.enviar(Mensaje("REFUSE", self, msg.emisor, msg.fuente))

            # recibe una propuesta, actúa como manager
            elif msg.tipo == "PROPOSE":
                # la guarda solo si el CFP sigue abierto y es de esa fuente
                # las propuestas que llegan fuera de plazo se ignoran
                if self.cfp_abierto is not None and msg.fuente == self.cfp_abierto["fuente"]:
                    self.cfp_abierto["propuestas"].append(msg)

            # le adjudican la tarea, adopta una nueva intención
            elif msg.tipo == "ACCEPT":
                self.fuente_asignada = msg.fuente
                self.oferta_pendiente = None
                # borra el plan anterior para que ir_hacia calcule uno hasta la nueva fuente
                self.plan, self.destino = [], None

            # rechazan su propuesta, puede volver a ofertar en otro CFP
            elif msg.tipo == "REJECT":
                self.oferta_pendiente = None

            # un REFUSE no requiere respuesta, solo cuenta en la métrica de mensajes
        self.buzon = []    # todos leídos, vacía el buzón

    def esta_libre(self):
        """Devuelve True si puede comprometerse con una tarea nueva."""
        return (
            self.fuente_asignada is None          # no tiene tarea
            and not self.lleva_comida             # no está transportando comida
            and self.oferta_pendiente is None     # no espera respuesta de otro manager
        )

    def lanzar_cfp(self, fuente):
        """Fase de anuncio. Como manager, difunde la tarea a todos los demás agentes."""
        self.cfp_abierto = {
            "fuente": fuente,                                        # tarea que se anuncia
            "plazo": self.model.steps + self.ESPERA_PROPUESTAS,      # paso en el que adjudica
            "propuestas": [],                                        # mensajes PROPOSE recibidos
        }
        for otro in self.model.agents:
            if otro is not self:    # no se envía el anuncio a sí mismo
                self.model.enviar(Mensaje("CFP", self, otro, fuente))

    def gestionar_contract_net(self):
        """Controla los plazos del protocolo, como manager y como contractor."""
        # Como manager, adjudica la tarea cuando vence el plazo
        if self.cfp_abierto is not None and self.model.steps >= self.cfp_abierto["plazo"]:
            # ordena las propuestas de menor a mayor coste
            propuestas = sorted(self.cfp_abierto["propuestas"], key=lambda m: m.coste)
            k = self.model.max_recolectoras    # número máximo de agentes que acepta
            for msg in propuestas[:k]:         # las k más baratas ganan la tarea
                self.model.enviar(Mensaje("ACCEPT", self, msg.emisor, msg.fuente))
            for msg in propuestas[k:]:         # el resto queda rechazado
                self.model.enviar(Mensaje("REJECT", self, msg.emisor, msg.fuente))
            self.cfp_abierto = None            # cierra el CFP y ya puede lanzar otro

        # Como contractor, deja de esperar si el manager no contesta, por ejemplo porque ha fallado
        # sin este límite no volvería a estar libre para otras ofertas
        if self.oferta_pendiente is not None:
            _, paso = self.oferta_pendiente    # solo necesita el paso en que hizo la oferta
            if self.model.steps - paso > self.ESPERA_RESPUESTA:
                self.oferta_pendiente = None
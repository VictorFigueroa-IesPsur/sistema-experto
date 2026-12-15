"""
Validador de la base de conocimiento.

Revisa reglas.yaml (y casos.yaml) ANTES de usarlos y avisa de:
  - premisas huérfanas: ni tienen pregunta ni las concluye ninguna regla;
  - reglas que nunca se disparan (reglas muertas);
  - ciclos entre reglas (A necesita B y B necesita A);
  - problemas con los hechos incompatibles;
  - otros avisos: preguntas sin usar, conclusiones que no sirven para nada,
    reglas repetidas y casos de prueba mal escritos.

Errores = la base está mal y hay que arreglarla.
Avisos  = no rompe nada, pero conviene revisarlo.
"""

from dataclasses import dataclass, field

from .motor import Motor, a_booleano


@dataclass
class Informe:
    errores: list = field(default_factory=list)
    avisos: list = field(default_factory=list)
    resumen: list = field(default_factory=list)

    @property
    def correcto(self):
        return not self.errores


# ---------------------------------------------------------------------------
# Comprobaciones
# ---------------------------------------------------------------------------

def _ids_repetidos(base, informe):
    vistos = set()
    for r in base.reglas:
        if r.id in vistos:
            informe.errores.append(f"El id de regla {r.id} está repetido.")
        vistos.add(r.id)


def _premisas_huerfanas(base, informe):
    """Una premisa sin pregunta y sin regla que la concluya es un error."""
    conclusiones = base.conclusiones()
    for r in base.reglas:
        for p in r.si:
            if not base.es_preguntable(p) and p not in conclusiones:
                informe.errores.append(
                    f"Premisa huérfana en {r.id}: «{p}» no tiene pregunta "
                    f"y ninguna regla la concluye.")


def _hechos_alcanzables(base):
    """Punto fijo: qué hechos pueden llegar a ser ciertos alguna vez.

    Empezamos con todo lo que se puede preguntar y vamos añadiendo las
    conclusiones de las reglas cuyas premisas son alcanzables y no son
    incompatibles entre sí.
    """
    alcanzables = set(base.preguntas)
    reglas_posibles = set()
    cambio = True
    while cambio:
        cambio = False
        for r in base.reglas:
            if r.id in reglas_posibles:
                continue
            if all(p in alcanzables for p in r.si) and not _premisas_incompatibles(base, r):
                reglas_posibles.add(r.id)
                if r.entonces not in alcanzables:
                    alcanzables.add(r.entonces)
                cambio = True
    return alcanzables, reglas_posibles


def _premisas_incompatibles(base, regla):
    for i, a in enumerate(regla.si):
        for b in regla.si[i + 1:]:
            if b in base.incompatibles_de(a):
                return (a, b)
    return None


def _reglas_muertas(base, informe):
    _, posibles = _hechos_alcanzables(base)
    for r in base.reglas:
        if r.id in posibles:
            continue
        par = _premisas_incompatibles(base, r)
        if par:
            motivo = f"pide a la vez «{par[0]}» y «{par[1]}», que son incompatibles"
        else:
            motivo = "alguna premisa no puede llegar a ser cierta nunca"
        informe.errores.append(f"La regla {r.id} nunca se dispara: {motivo}.")


def _ciclos(base, informe):
    """Busca ciclos en el grafo premisa -> conclusión (búsqueda en profundidad)."""
    grafo = {}
    for r in base.reglas:
        for p in r.si:
            grafo.setdefault(p, []).append((r.entonces, r.id))

    # Colores de la búsqueda: sin visitar, en el camino actual, terminado.
    BLANCO, GRIS, NEGRO = 0, 1, 2
    color = {}
    camino = []          # nodos del camino actual
    reglas_camino = []   # regla usada para llegar a cada nodo del camino

    def visitar(nodo):
        color[nodo] = GRIS
        camino.append(nodo)
        for siguiente, id_regla in grafo.get(nodo, []):
            if color.get(siguiente, BLANCO) == GRIS:
                # Volvemos a un nodo del camino actual: hay un ciclo.
                inicio = camino.index(siguiente)
                nodos = camino[inicio:] + [siguiente]
                reglas = reglas_camino[inicio:] + [id_regla]
                informe.errores.append(
                    f"Ciclo entre reglas: {' -> '.join(nodos)} "
                    f"(reglas {', '.join(reglas)})")
            elif color.get(siguiente, BLANCO) == BLANCO:
                reglas_camino.append(id_regla)
                visitar(siguiente)
                reglas_camino.pop()
        camino.pop()
        color[nodo] = NEGRO

    for nodo in list(grafo):
        if color.get(nodo, BLANCO) == BLANCO:
            visitar(nodo)


def _incompatibles(base, informe):
    conocidos = set(base.preguntas) | base.conclusiones() | base.premisas()
    for a, b in base.incompatibles:
        if a == b:
            informe.errores.append(f"Par incompatible mal escrito: [{a}, {b}] es el mismo hecho.")
        for h in (a, b):
            if h not in conocidos:
                informe.avisos.append(f"El hecho incompatible «{h}» no aparece en ninguna "
                                      f"pregunta ni regla.")

    # Una regla que concluye algo incompatible con su propia premisa.
    avisados = set()
    for r in base.reglas:
        for p in r.si:
            if r.entonces in base.incompatibles_de(p):
                avisados.add(frozenset((p, r.entonces)))
                informe.errores.append(
                    f"La regla {r.id} concluye «{r.entonces}», incompatible con su "
                    f"premisa «{p}».")

    # Si una regla se cumple, ¿se acaba deduciendo una pareja incompatible?
    # Lo comprobamos encadenando hacia delante desde sus premisas. (Las reglas
    # muertas ya se han avisado antes y no se repiten aquí.)
    _, posibles = _hechos_alcanzables(base)
    for r in base.reglas:
        if r.id not in posibles:
            continue
        motor = Motor(base, "orden")
        motor.adelante({p: True for p in r.si})
        for a, b in motor.contradicciones:
            par = frozenset((a, b))
            if par in avisados:
                continue
            avisados.add(par)
            informe.errores.append(
                f"Encadenando desde {r.id} se llega a «{a}» y a «{b}», "
                f"que son incompatibles.")


def _otros_avisos(base, informe):
    premisas = base.premisas()
    conclusiones = base.conclusiones()
    objetivos = set(base.objetivos)

    for h in base.preguntas:
        if h not in premisas:
            informe.avisos.append(f"La pregunta «{h}» no se usa en ninguna regla.")

    for obj in base.objetivos:
        if obj not in conclusiones:
            informe.errores.append(f"El objetivo «{obj}» no lo concluye ninguna regla.")

    for c in sorted(conclusiones):
        if c not in premisas and c not in objetivos:
            informe.avisos.append(
                f"La conclusión «{c}» no es objetivo ni premisa de otra regla: "
                f"no sirve para nada.")

    vistas = {}
    for r in base.reglas:
        clave = (frozenset(r.si), r.entonces)
        if clave in vistas:
            informe.avisos.append(f"Las reglas {vistas[clave]} y {r.id} son iguales.")
        else:
            vistas[clave] = r.id

    for h in sorted(set(base.preguntas) & conclusiones):
        informe.avisos.append(f"«{h}» se puede preguntar y también deducir: "
                              f"hacia atrás se intentan primero las reglas.")


def validar_casos(base, casos, informe):
    """Comprueba que los casos de prueba usan hechos que existen."""
    conocidos = set(base.preguntas) | base.conclusiones()
    ids = set()
    for caso in casos:
        cid = caso.get("id", "?")
        if cid in ids:
            informe.errores.append(f"El caso {cid} está repetido.")
        ids.add(cid)
        respuestas = caso.get("respuestas") or {}
        for h in respuestas:
            if not base.es_preguntable(h):
                informe.errores.append(f"Caso {cid}: «{h}» no es una pregunta de la base.")
        ciertos = [h for h, v in respuestas.items() if a_booleano(v)]
        for a, b in base.incompatibles:
            if a in ciertos and b in ciertos:
                informe.errores.append(f"Caso {cid}: responde «sí» a «{a}» y a «{b}», "
                                       f"que son incompatibles.")
        for clave in ("espera", "no_espera"):
            for h in caso.get(clave) or []:
                if h not in conocidos:
                    informe.errores.append(f"Caso {cid}: «{h}» ({clave}) no lo concluye "
                                           f"ninguna regla.")


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

def validar(base, casos=None):
    informe = Informe()
    _ids_repetidos(base, informe)
    _premisas_huerfanas(base, informe)
    _reglas_muertas(base, informe)
    _ciclos(base, informe)
    _incompatibles(base, informe)
    _otros_avisos(base, informe)
    if casos is not None:
        validar_casos(base, casos, informe)

    alcanzables, posibles = _hechos_alcanzables(base)
    informe.resumen = [
        f"{len(base.reglas)} reglas ({len(posibles)} se pueden disparar)",
        f"{len(base.preguntas)} preguntas",
        f"{len(base.incompatibles)} pares incompatibles",
        f"{len(base.objetivos)} objetivos",
    ]
    if casos is not None:
        informe.resumen.append(f"{len(casos)} casos de prueba")
    return informe

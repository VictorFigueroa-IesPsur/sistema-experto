"""
Motor de inferencia genérico: encadenamiento hacia delante, hacia atrás y
estrategias de resolución de conflictos.

IMPORTANTE: este archivo no sabe nada de piscinas. No aparece ningún síntoma,
umbral ni diagnóstico. Todo el conocimiento se lee de conocimiento/reglas.yaml.
Si mañana cambiamos el YAML por uno de coches, el motor funciona igual.
"""

from dataclasses import dataclass, field
from pathlib import Path

import yaml


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def a_booleano(valor):
    """Convierte una respuesta (si/no/sí/True/False...) en True o False.

    Ojo: PyYAML lee la palabra `no` como False y `si` como el texto "si".
    Por eso normalizamos todas las respuestas aquí.
    """
    if isinstance(valor, bool):
        return valor
    texto = str(valor).strip().lower()
    return texto in ("si", "sí", "s", "true", "1", "yes", "y", "verdadero")


# ---------------------------------------------------------------------------
# Base de conocimiento
# ---------------------------------------------------------------------------

@dataclass
class Regla:
    """Una regla SI premisas ENTONCES conclusión, tal cual está en el YAML."""
    id: str
    si: list
    entonces: str
    prioridad: int = 0
    orden: int = 0            # posición de la regla en el archivo (0, 1, 2...)
    fila: str = ""            # fila del dosier de la que sale
    descripcion: str = ""

    def texto(self):
        premisas = " Y ".join(self.si)
        return f"{self.id}: SI {premisas} ENTONCES {self.entonces}"

    def __str__(self):
        return self.texto()


class BaseConocimiento:
    """Lo que hay en reglas.yaml: preguntas, incompatibles, reglas y objetivos."""

    def __init__(self, preguntas, incompatibles, reglas, objetivos=None):
        self.preguntas = dict(preguntas or {})
        self.incompatibles = [tuple(par) for par in (incompatibles or [])]
        self.reglas = list(reglas)
        self._objetivos = list(objetivos or [])

    @classmethod
    def cargar(cls, ruta):
        """Lee el YAML y construye la base."""
        with open(Path(ruta), encoding="utf-8") as f:
            datos = yaml.safe_load(f) or {}
        reglas = []
        for i, r in enumerate(datos.get("reglas") or []):
            si = r.get("si") or []
            if isinstance(si, str):
                si = [si]
            reglas.append(Regla(
                id=str(r["id"]),
                si=[str(p) for p in si],
                entonces=str(r["entonces"]),
                prioridad=int(r.get("prioridad", 0) or 0),
                orden=i,
                fila=str(r.get("fila", "") or ""),
                descripcion=str(r.get("descripcion", "") or ""),
            ))
        return cls(datos.get("preguntas"), datos.get("incompatibles"),
                   reglas, datos.get("objetivos"))

    # --- Consultas sobre la base ---------------------------------------
    def es_preguntable(self, hecho):
        return hecho in self.preguntas

    def reglas_que_concluyen(self, hecho):
        return [r for r in self.reglas if r.entonces == hecho]

    def reglas_que_usan(self, hecho):
        return [r for r in self.reglas if hecho in r.si]

    def regla(self, id_regla):
        for r in self.reglas:
            if r.id == id_regla:
                return r
        return None

    def incompatibles_de(self, hecho):
        """Hechos que no pueden ser ciertos a la vez que `hecho`."""
        otros = set()
        for a, b in self.incompatibles:
            if a == hecho:
                otros.add(b)
            elif b == hecho:
                otros.add(a)
        return otros

    def conclusiones(self):
        return {r.entonces for r in self.reglas}

    def premisas(self):
        return {p for r in self.reglas for p in r.si}

    @property
    def objetivos(self):
        """Conclusiones finales que el encadenamiento hacia atrás intenta probar.

        Si el YAML trae la lista `objetivos`, se usa en ese orden. Si no,
        son las conclusiones que no sirven de premisa a ninguna otra regla.
        """
        if self._objetivos:
            return list(self._objetivos)
        vistas, finales = set(), []
        for r in self.reglas:
            if r.entonces not in self.premisas() and r.entonces not in vistas:
                vistas.add(r.entonces)
                finales.append(r.entonces)
        return finales


# ---------------------------------------------------------------------------
# Estrategias de resolución de conflictos
# ---------------------------------------------------------------------------
# Cuando varias reglas se pueden aplicar a la vez (el «conjunto conflicto»),
# la estrategia decide cuál va primero. Cada estrategia es una clave de orden:
# la regla con la clave más pequeña gana.

ESTRATEGIAS = {
    # Gana la de mayor prioridad; si empatan, la que está antes en el archivo.
    "prioridad": lambda r: (-r.prioridad, r.orden),
    # Gana la más específica (la que tiene más premisas); empate: orden.
    "especificidad": lambda r: (-len(r.si), r.orden),
    # Gana la que está antes en el archivo.
    "orden": lambda r: (r.orden,),
}


def ordenar(reglas, estrategia):
    if estrategia not in ESTRATEGIAS:
        raise ValueError(f"Estrategia desconocida: {estrategia}. "
                         f"Usa una de: {', '.join(ESTRATEGIAS)}")
    return sorted(reglas, key=ESTRATEGIAS[estrategia])


# ---------------------------------------------------------------------------
# Motor
# ---------------------------------------------------------------------------

@dataclass
class Ciclo:
    """Un paso del encadenamiento hacia delante, para poder explicarlo."""
    numero: int
    conjunto_conflicto: list      # ids de las reglas que se podían disparar
    elegida: str                  # id de la regla que se disparó


class Motor:
    """Hace los dos encadenamientos sobre una BaseConocimiento.

    Estado que guarda (lo usa explicacion.py):
      hechos        hecho -> True / False
      origen        hecho -> "usuario", "regla" o "incompatible"
      justificacion hecho -> Regla que lo concluyó
      disparadas    reglas disparadas, en orden
      pila          (objetivo, regla) que se están intentando ahora mismo
                    (solo hacia atrás; sirve para el «¿por qué?»)
    """

    def __init__(self, base, estrategia="prioridad"):
        if estrategia not in ESTRATEGIAS:
            raise ValueError(f"Estrategia desconocida: {estrategia}")
        self.base = base
        self.estrategia = estrategia
        self.reiniciar()

    def reiniciar(self):
        self.hechos = {}
        self.origen = {}
        self.justificacion = {}
        self.disparadas = []
        self.preguntadas = []
        self.ciclos = []
        self.avisos = []
        self.contradicciones = []   # pares (hecho, otro) que chocaron
        self.pila = []
        self._en_curso = set()

    # --- Afirmar hechos respetando los incompatibles --------------------
    def afirmar(self, hecho, valor, origen="usuario", regla=None):
        """Guarda un hecho. Si es cierto, sus incompatibles pasan a falsos.

        Devuelve False si no se pudo afirmar por una contradicción.
        """
        valor = bool(valor)
        if valor:
            for otro in self.base.incompatibles_de(hecho):
                if self.hechos.get(otro) is True:
                    self.contradicciones.append((hecho, otro))
                    self.avisos.append(
                        f"Contradicción: «{hecho}» y «{otro}» son incompatibles; "
                        f"se ignora «{hecho}».")
                    return False
            for otro in self.base.incompatibles_de(hecho):
                if otro not in self.hechos:
                    self.hechos[otro] = False
                    self.origen[otro] = f"incompatible:{hecho}"
        if hecho in self.hechos and self.hechos[hecho] != valor:
            self.avisos.append(f"Contradicción con «{hecho}»: se mantiene el valor anterior.")
            return False
        self.hechos[hecho] = valor
        self.origen.setdefault(hecho, origen)
        if regla is not None:
            self.justificacion.setdefault(hecho, regla)
        return True

    def _disparar(self, regla):
        self.disparadas.append(regla)
        if self.hechos.get(regla.entonces) is not True:
            self.afirmar(regla.entonces, True, "regla", regla)

    def cierto(self, hecho):
        return self.hechos.get(hecho) is True

    def conclusiones(self):
        """Hechos deducidos por reglas (no los que respondió el usuario)."""
        return [h for h in self.justificacion if self.cierto(h)]

    # =================================================================
    # Encadenamiento HACIA DELANTE (de los datos a las conclusiones)
    # =================================================================
    def adelante(self, hechos_iniciales):
        """Parte de los hechos conocidos y dispara reglas hasta que no quede ninguna.

        En cada ciclo:
          1. Busca todas las reglas cuyas premisas son ciertas y que aún no
             se han disparado (conjunto conflicto).
          2. La estrategia elige UNA.
          3. Se dispara y su conclusión pasa a ser un hecho nuevo.
        """
        for hecho, valor in hechos_iniciales.items():
            self.afirmar(hecho, a_booleano(valor), "usuario")

        ya_disparadas = set()
        numero = 0
        while True:
            conjunto = [r for r in self.base.reglas
                        if r.id not in ya_disparadas
                        and all(self.cierto(p) for p in r.si)]
            if not conjunto:
                break
            numero += 1
            elegida = ordenar(conjunto, self.estrategia)[0]
            self.ciclos.append(Ciclo(numero, [r.id for r in ordenar(conjunto, self.estrategia)],
                                     elegida.id))
            ya_disparadas.add(elegida.id)
            self._disparar(elegida)
        return self.conclusiones()

    # =================================================================
    # Encadenamiento HACIA ATRÁS (de los objetivos a las preguntas)
    # =================================================================
    def atras(self, preguntar, objetivos=None):
        """Intenta demostrar cada objetivo y solo pregunta lo que necesita.

        `preguntar(hecho, motor)` es una función que devuelve True o False:
        en la línea de comandos pregunta al usuario; en `probar` lee la
        respuesta del caso de prueba.
        """
        self._preguntar = preguntar
        objetivos = objetivos or self.base.objetivos
        for objetivo in objetivos:
            self.demostrar(objetivo)
        return [o for o in objetivos if self.cierto(o)]

    def demostrar(self, hecho):
        # 1. Si ya se sabe, no se vuelve a calcular ni a preguntar.
        if hecho in self.hechos:
            return self.hechos[hecho]
        # 2. Protección contra ciclos (A necesita B y B necesita A).
        if hecho in self._en_curso:
            return False
        self._en_curso.add(hecho)

        # 3. Probar las reglas que lo concluyen, en el orden de la estrategia.
        demostrado = False
        for regla in ordenar(self.base.reglas_que_concluyen(hecho), self.estrategia):
            self.pila.append((hecho, regla))
            # all() se para en la primera premisa falsa: así NO se pregunta
            # lo que ya no hace falta.
            cumple = all(self.demostrar(p) for p in regla.si)
            self.pila.pop()
            if cumple:
                self._disparar(regla)
                demostrado = True
                break

        # 4. Si ninguna regla lo concluye y tiene pregunta, se pregunta.
        if not demostrado and hecho not in self.hechos:
            if self.base.es_preguntable(hecho):
                respuesta = a_booleano(self._preguntar(hecho, self))
                self.preguntadas.append(hecho)
                self.afirmar(hecho, respuesta, "usuario")
            else:
                # Mundo cerrado: lo que no se puede demostrar se toma como falso.
                self.hechos[hecho] = False
                self.origen[hecho] = "no_demostrado"

        self._en_curso.discard(hecho)
        return self.hechos.get(hecho, False)

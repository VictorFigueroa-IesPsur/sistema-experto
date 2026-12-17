"""
Simulación del cloro libre de la piscina y comparación de controladores.

Modelo (simplificado, decisión del grupo; el dosier no da uno):

    cloro_siguiente = cloro
                      + aporte de la bomba (con retraso)
                      - consumo por temperatura
                      - consumo por bañistas

  - Aporte: con la bomba al 100 % entran DOSIS_MAX mg/l por hora. Lo que se
    dosifica tarda RETRASO_MIN minutos en llegar al sensor (el agua tiene que
    recircular y mezclarse). Ese retraso es lo que hace difícil el control.
  - Consumo por temperatura: el cloro se descompone en proporción a lo que
    hay, y más deprisa con calor: k(T) = K20 · 1,08^(T − 20) por hora.
  - Consumo por bañistas: cada bañista aporta materia orgánica que gasta
    cloro. Depende de la ocupación (0 a 1) del horario de apertura.
  - El sensor mide con un pequeño ruido.

Un «controlador» es cualquier función f(cloro_medido, temperatura) -> caudal %.
"""

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from .difuso import difuso

# ---------------------------------------------------------------------------
# Parámetros del modelo
# ---------------------------------------------------------------------------
PASO_MIN = 5              # minutos por paso de simulación
DOSIS_MAX = 1.2           # mg/l por hora con la bomba al 100 %
K20 = 0.04                # descomposición por hora a 20 °C
THETA = 1.08              # cuánto aumenta la descomposición por cada °C
CONSUMO_BANISTAS = 0.35   # mg/l por hora con el aforo completo
RETRASO_MIN = 60          # minutos hasta que el cloro dosificado llega al sensor
RUIDO_SENSOR = 0.03       # desviación típica del ruido del sensor (mg/l)
CLORO_INICIAL = 1.0       # mg/l al empezar

# Límites legales (RD 742/2013, fila A2)
RANGO_MIN, RANGO_MAX = 0.5, 2.0
CIERRE_MAX = 5.0


# ---------------------------------------------------------------------------
# Escenarios: temperatura del agua y ocupación a lo largo del tiempo
# ---------------------------------------------------------------------------

def _ocupacion_normal(hora_dia):
    """Ocupación de 0 a 1: abre de 10 a 21 h con pico a las 17 h."""
    if hora_dia < 10 or hora_dia >= 21:
        return 0.0
    return max(0.0, math.sin(math.pi * (hora_dia - 10) / 11)) ** 1.5


def escenario_verano(hora):
    temp = 27 + 3 * math.sin(2 * math.pi * (hora - 9) / 24)     # 24–30 °C
    return temp, _ocupacion_normal(hora % 24)


def escenario_ola_de_calor(hora):
    subida = min(hora / 24, 1.0) * 5                              # sube 5 °C en un día
    temp = 28 + subida + 1.5 * math.sin(2 * math.pi * (hora - 9) / 24)
    return temp, _ocupacion_normal(hora % 24)


def escenario_evento(hora):
    """Verano normal, pero el segundo día hay una competición con el doble de gente."""
    temp, ocup = escenario_verano(hora)
    if 24 + 11 <= hora < 24 + 15:
        ocup = 2.0
    return temp, ocup


def escenario_invierno(hora):
    """Vaso exterior en invierno, con poca gente."""
    temp = 18 + 2 * math.sin(2 * math.pi * (hora - 9) / 24)     # 16–20 °C
    return temp, 0.3 * _ocupacion_normal(hora % 24)


ESCENARIOS = {
    "verano": escenario_verano,
    "ola_de_calor": escenario_ola_de_calor,
    "evento": escenario_evento,
    "invierno": escenario_invierno,
}


# ---------------------------------------------------------------------------
# Controladores para comparar
# ---------------------------------------------------------------------------

def todo_o_nada(cloro_medido, temp_agua):
    """Bomba al 100 % si el cloro está por debajo de 1,25 mg/l (centro del rango)."""
    return 100.0 if cloro_medido < 1.25 else 0.0


class Histeresis:
    """Todo o nada con histéresis: enciende por debajo de 1,0 y apaga por encima de 1,5.

    Entre 1,0 y 1,5 mantiene lo que estaba haciendo. Necesita recordar su
    estado, por eso es una clase con __call__ y no una función.
    """

    def __init__(self, encender=1.0, apagar=1.5):
        self.encender = encender
        self.apagar = apagar
        self.encendida = False

    def __call__(self, cloro_medido, temp_agua):
        if cloro_medido < self.encender:
            self.encendida = True
        elif cloro_medido > self.apagar:
            self.encendida = False
        return 100.0 if self.encendida else 0.0


def controladores():
    """Los tres controladores de la comparación (nuevos en cada simulación)."""
    return {
        "Todo o nada": todo_o_nada,
        "Histéresis": Histeresis(),
        "Difuso": difuso,
    }


# ---------------------------------------------------------------------------
# Simulación
# ---------------------------------------------------------------------------

@dataclass
class Resultado:
    nombre: str
    horas: np.ndarray
    cloro: np.ndarray          # cloro real
    medido: np.ndarray         # lo que ve el sensor
    caudal: np.ndarray
    temperatura: np.ndarray
    ocupacion: np.ndarray


def paso(cloro, aporte_retrasado, temp, ocupacion):
    """Un paso del modelo: devuelve el cloro al cabo de PASO_MIN minutos."""
    h = PASO_MIN / 60
    k = K20 * THETA ** (temp - 20)
    consumo = k * cloro + CONSUMO_BANISTAS * ocupacion
    return max(0.0, cloro + (aporte_retrasado - consumo) * h)


def simular(controlador, escenario="verano", horas=48, semilla=1, nombre=""):
    funcion_escenario = ESCENARIOS[escenario]
    rng = np.random.default_rng(semilla)       # misma semilla = mismo ruido
    pasos = int(horas * 60 / PASO_MIN)
    retraso = deque([0.0] * max(1, RETRASO_MIN // PASO_MIN))

    cloro = CLORO_INICIAL
    reg = {k: [] for k in ("horas", "cloro", "medido", "caudal", "temperatura", "ocupacion")}
    for i in range(pasos):
        hora = i * PASO_MIN / 60
        temp, ocup = funcion_escenario(hora)
        medido = max(0.0, cloro + rng.normal(0, RUIDO_SENSOR))
        u = float(np.clip(controlador(medido, temp), 0, 100))

        retraso.append(DOSIS_MAX * u / 100)       # lo que se dosifica ahora...
        aporte = retraso.popleft()                # ...llega dentro de RETRASO_MIN
        for clave, valor in zip(reg, (hora, cloro, medido, u, temp, ocup)):
            reg[clave].append(valor)
        cloro = paso(cloro, aporte, temp, ocup)

    return Resultado(nombre, *(np.array(reg[k]) for k in reg))


def comparar(escenario="verano", horas=48, semilla=1):
    return [simular(c, escenario, horas, semilla, nombre)
            for nombre, c in controladores().items()]


# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------

def metricas(r):
    """Las métricas de la comparación.

    - horas_fuera_rango: tiempo con el cloro fuera de 0,5–2,0 mg/l (la del dosier)
    - cloro_min / cloro_max: lo más cerca que ha estado de quedarse sin cloro
      o del cierre por exceso (5 mg/l)
    - caudal_medio: cuánto producto se gasta (coste)
    - cambios_bruscos: veces que la bomba cambia más de 30 puntos de un paso a
      otro (desgaste de la bomba y picos de cloro)
    """
    h = PASO_MIN / 60
    fuera = (r.cloro < RANGO_MIN) | (r.cloro > RANGO_MAX)
    cambios = np.abs(np.diff(r.caudal)) > 30
    return {
        "horas_fuera_rango": round(float(fuera.sum() * h), 2),
        "pct_fuera_rango": round(float(100 * fuera.mean()), 1),
        "cloro_min": round(float(r.cloro.min()), 2),
        "cloro_max": round(float(r.cloro.max()), 2),
        "caudal_medio": round(float(r.caudal.mean()), 1),
        "cambios_bruscos": int(cambios.sum()),
    }


ETIQUETAS = {
    "horas_fuera_rango": "Horas fuera de 0,5–2,0",
    "pct_fuera_rango": "% del tiempo fuera",
    "cloro_min": "Cloro mínimo (mg/l)",
    "cloro_max": "Cloro máximo (mg/l)",
    "caudal_medio": "Caudal medio (%)",
    "cambios_bruscos": "Cambios bruscos",
}


def tabla_metricas(resultados):
    """Tabla de texto con una columna por controlador."""
    ms = {r.nombre: metricas(r) for r in resultados}
    nombres = list(ms)
    ancho = max(len(e) for e in ETIQUETAS.values()) + 2
    lineas = ["".ljust(ancho) + "".join(n.rjust(14) for n in nombres)]
    for clave, etiqueta in ETIQUETAS.items():
        lineas.append(etiqueta.ljust(ancho) +
                      "".join(str(ms[n][clave]).replace(".", ",").rjust(14) for n in nombres))
    return "\n".join(lineas)

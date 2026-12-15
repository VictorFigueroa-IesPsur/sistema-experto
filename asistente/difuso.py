"""
Controlador difuso (Mamdani) del caudal de la bomba dosificadora de cloro.

Entradas (dosier, «Control difuso: dosis de cloro»):
  - cloro libre medido: 0–5 mg/l   -> muy_bajo, bajo, correcto, alto
  - temperatura del agua: 15–35 °C -> fria, templada, calida
Salida:
  - caudal de la bomba: 0–100 %    -> parada, baja, media, alta

Objetivo: mantener el cloro libre en 0,5–2,0 mg/l (RD 742/2013, fila A2)
sin acercarse al cierre (más de 5 mg/l o sin cloro).

Los rangos de las etiquetas NO salen de la normativa: el dosier dice que son
una propuesta para empezar. Los valores de abajo son los que ha elegido el
grupo (ver README).
"""

import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

# ---------------------------------------------------------------------------
# 1. Universos de discurso (los rangos de cada variable)
# ---------------------------------------------------------------------------
cloro = ctrl.Antecedent(np.arange(0, 5.001, 0.01), "cloro")
temperatura = ctrl.Antecedent(np.arange(15, 35.01, 0.1), "temperatura")
caudal = ctrl.Consequent(np.arange(0, 100.1, 0.5), "caudal")
caudal.defuzzify_method = "centroid"     # centro de gravedad, como en clase

# ---------------------------------------------------------------------------
# 2. Funciones de pertenencia
# ---------------------------------------------------------------------------
# Cloro libre (mg/l). El rango legal es 0,5–2,0; el centro «correcto» se pone
# en 1,2–1,6 para tener margen por los dos lados.
cloro["muy_bajo"] = fuzz.trapmf(cloro.universe, [0, 0, 0.3, 0.6])
cloro["bajo"] = fuzz.trimf(cloro.universe, [0.4, 0.8, 1.2])
cloro["correcto"] = fuzz.trapmf(cloro.universe, [0.9, 1.2, 1.6, 2.0])
cloro["alto"] = fuzz.trapmf(cloro.universe, [1.6, 2.2, 5, 5])

# Temperatura del agua (°C). Con más calor el cloro se gasta antes.
temperatura["fria"] = fuzz.trapmf(temperatura.universe, [15, 15, 20, 24])
temperatura["templada"] = fuzz.trimf(temperatura.universe, [20, 26, 32])
temperatura["calida"] = fuzz.trapmf(temperatura.universe, [28, 32, 35, 35])

# Caudal de la bomba (%).
caudal["parada"] = fuzz.trimf(caudal.universe, [0, 0, 20])
caudal["baja"] = fuzz.trimf(caudal.universe, [5, 25, 45])
caudal["media"] = fuzz.trimf(caudal.universe, [30, 50, 70])
caudal["alta"] = fuzz.trapmf(caudal.universe, [55, 80, 100, 100])

# ---------------------------------------------------------------------------
# 3. Reglas (4 etiquetas de cloro x 3 de temperatura = 12 reglas)
# ---------------------------------------------------------------------------
#                 fria       templada    calida
#   muy_bajo      media      alta        alta
#   bajo          baja       media       alta
#   correcto      parada     parada      baja
#   alto          parada     parada      parada
#
# Ajuste: la primera versión tenía «correcto y templada -> baja». Por la
# noche, sin bañistas, la bomba seguía echando cloro y en el escenario de
# verano el cloro pasaba de 2,0 mg/l (9,8 h fuera de rango en 48 h). Con
# «parada» el agua templada solo se dosifica cuando el cloro baja, y el
# tiempo fuera de rango pasa a 0 h. Con calor sí se deja una dosis baja de
# mantenimiento porque el cloro se descompone más deprisa.
TABLA = {
    ("muy_bajo", "fria"): "media",
    ("muy_bajo", "templada"): "alta",
    ("muy_bajo", "calida"): "alta",
    ("bajo", "fria"): "baja",
    ("bajo", "templada"): "media",
    ("bajo", "calida"): "alta",
    ("correcto", "fria"): "parada",
    ("correcto", "templada"): "parada",
    ("correcto", "calida"): "baja",
    ("alto", "fria"): "parada",
    ("alto", "templada"): "parada",
    ("alto", "calida"): "parada",
}

reglas = [ctrl.Rule(cloro[c] & temperatura[t], caudal[salida])
          for (c, t), salida in TABLA.items()]

# El sistema se construye UNA vez (si se crea en cada paso, va muy lento).
_sistema = ctrl.ControlSystem(reglas)
_sim = ctrl.ControlSystemSimulation(_sistema)


def difuso(cloro_medido, temp_agua):
    """Controlador difuso: recibe cloro (mg/l) y temperatura (°C), devuelve caudal (%)."""
    # Recortamos a los universos para que una medida rara no rompa el cálculo.
    _sim.input["cloro"] = float(np.clip(cloro_medido, 0, 5))
    _sim.input["temperatura"] = float(np.clip(temp_agua, 15, 35))
    _sim.compute()
    return float(_sim.output["caudal"])


def superficie(pasos=41):
    """Caudal para una rejilla de cloro x temperatura (para la gráfica 3D/mapa)."""
    cs = np.linspace(0, 3, pasos)
    ts = np.linspace(15, 35, pasos)
    z = np.array([[difuso(c, t) for c in cs] for t in ts])
    return cs, ts, z

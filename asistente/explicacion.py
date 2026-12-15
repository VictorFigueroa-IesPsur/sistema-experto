"""
Módulo de explicación: responde a «¿por qué me lo preguntas?» y a
«¿cómo lo has concluido?». Igual que el motor, no sabe nada del tema: solo
lee el estado que el motor ha ido guardando (pila, justificaciones, origen).
"""


def _si_no(valor):
    return "sí" if valor else "no"


def _cabecera_regla(regla):
    extra = []
    if regla.fila:
        extra.append(f"fila {regla.fila}")
    extra.append(f"prioridad {regla.prioridad}")
    texto = f"{regla.id} ({', '.join(extra)})"
    if regla.descripcion:
        texto += f" «{regla.descripcion}»"
    return texto


# ---------------------------------------------------------------------------
# ¿Por qué me lo preguntas?
# ---------------------------------------------------------------------------

def por_que(motor, hecho):
    """Explica por qué el sistema necesita saber `hecho`.

    Hacia atrás usa la pila: la regla que se está intentando, el objetivo
    que persigue esa regla, y así hasta el objetivo principal.
    """
    lineas = []
    if motor.pila:
        lineas.append(f"Necesito saber «{hecho}» porque:")
        # La pila va del objetivo principal (abajo) a la regla actual (arriba).
        for nivel, (objetivo, regla) in enumerate(reversed(motor.pila)):
            sangria = "  " * (nivel + 1)
            pendientes = [p for p in regla.si if p not in motor.hechos]
            cumplidas = [p for p in regla.si if motor.hechos.get(p) is True]
            verbo = "estoy aplicando" if nivel == 0 else "que a su vez necesito para"
            lineas.append(f"{sangria}- {verbo} la regla {_cabecera_regla(regla)}")
            lineas.append(f"{sangria}  {regla.texto()}")
            if cumplidas:
                lineas.append(f"{sangria}  ya sé que se cumple: {', '.join(cumplidas)}")
            if pendientes:
                lineas.append(f"{sangria}  me falta comprobar: {', '.join(pendientes)}")
            lineas.append(f"{sangria}  y esa regla sirve para demostrar «{objetivo}».")
        objetivo_principal = motor.pila[0][0]
        lineas.append(f"El objetivo que estoy comprobando es «{objetivo_principal}».")
    else:
        # Hacia delante no hay pila: decimos en qué reglas se usa el hecho.
        reglas = motor.base.reglas_que_usan(hecho)
        if reglas:
            lineas.append(f"Necesito saber «{hecho}» porque es premisa de:")
            for r in reglas:
                lineas.append(f"  - {r.texto()}")
        else:
            lineas.append(f"«{hecho}» no aparece en ninguna regla.")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# ¿Cómo lo has concluido?
# ---------------------------------------------------------------------------

def como(motor, hecho, nivel=0, vistos=None):
    """Árbol de cómo se ha llegado a `hecho`, nombrando cada regla."""
    vistos = set() if vistos is None else vistos
    sangria = "   " * nivel
    if hecho in vistos:
        return f"{sangria}- «{hecho}» (ya explicado arriba)"
    vistos.add(hecho)

    if hecho not in motor.hechos:
        return f"{sangria}- «{hecho}»: no se ha llegado a comprobar."

    valor = motor.hechos[hecho]
    origen = motor.origen.get(hecho, "")

    if hecho in motor.justificacion and valor:
        regla = motor.justificacion[hecho]
        lineas = [f"{sangria}- «{hecho}» se concluye con la regla {_cabecera_regla(regla)}",
                  f"{sangria}  {regla.texto()}"]
        for premisa in regla.si:
            lineas.append(como(motor, premisa, nivel + 1, vistos))
        return "\n".join(lineas)

    if origen == "usuario":
        return f"{sangria}- «{hecho}»: lo has respondido tú ({_si_no(valor)})."
    if origen.startswith("incompatible:"):
        otro = origen.split(":", 1)[1]
        return (f"{sangria}- «{hecho}»: es falso porque «{otro}» es cierto "
                f"y son incompatibles.")
    if origen == "no_demostrado":
        return f"{sangria}- «{hecho}»: ninguna regla lo ha podido demostrar (se toma como falso)."
    return f"{sangria}- «{hecho}»: {_si_no(valor)}."


def por_que_no(motor, hecho):
    """Explica por qué NO se ha concluido `hecho`: qué premisa falló en cada regla."""
    reglas = motor.base.reglas_que_concluyen(hecho)
    if not reglas:
        return f"Ninguna regla concluye «{hecho}»."
    lineas = [f"«{hecho}» no se ha concluido:"]
    for r in reglas:
        fallan = [p for p in r.si if motor.hechos.get(p) is not True]
        detalle = []
        for p in fallan:
            origen = motor.origen.get(p, "")
            if p not in motor.hechos:
                detalle.append(f"{p} (no se llegó a preguntar)")
            elif origen.startswith("incompatible:"):
                detalle.append(f"{p} = no (incompatible con {origen.split(':', 1)[1]})")
            else:
                detalle.append(f"{p} = no")
        lineas.append(f"  - {r.id} no se aplica porque falla: {', '.join(detalle)}")
    return "\n".join(lineas)


def reglas_usadas(motor, hecho, vistos=None):
    """Ids de todas las reglas que intervienen en la conclusión de `hecho`."""
    vistos = set() if vistos is None else vistos
    if hecho in vistos or hecho not in motor.justificacion:
        return []
    vistos.add(hecho)
    regla = motor.justificacion[hecho]
    ids = [regla.id]
    for p in regla.si:
        for i in reglas_usadas(motor, p, vistos):
            if i not in ids:
                ids.append(i)
    return ids


def resumen(motor, conclusiones):
    """Explicación completa del diagnóstico: una entrada por conclusión."""
    if not conclusiones:
        return "No se ha llegado a ninguna conclusión: no hace falta ninguna acción."
    bloques = []
    for c in conclusiones:
        bloques.append(como(motor, c))
        bloques.append(f"   Reglas usadas: {', '.join(reglas_usadas(motor, c))}")
    return "\n".join(bloques)


def traza_ciclos(motor):
    """Cómo ha ido el encadenamiento hacia delante, ciclo a ciclo."""
    if not motor.ciclos:
        return "No se ha disparado ninguna regla."
    lineas = [f"Estrategia: {motor.estrategia}"]
    for c in motor.ciclos:
        lineas.append(f"  Ciclo {c.numero}: conjunto conflicto {c.conjunto_conflicto} "
                      f"-> se dispara {c.elegida}")
    return "\n".join(lineas)

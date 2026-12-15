"""
Única puerta de entrada del sistema experto de la piscina.

    python cli.py diagnosticar [--modo atras|adelante] [--estrategia prioridad|especificidad|orden] [--caso C8]
    python cli.py simular      [--escenario verano|ola_de_calor|evento|invierno|todos] [--horas 48]
    python cli.py validar
    python cli.py probar       [--estrategia ...|todas] [--modo adelante|atras|ambos] [-v]
"""

import argparse
import sys
from pathlib import Path

import yaml

from asistente import explicacion
from asistente.motor import ESTRATEGIAS, BaseConocimiento, Motor, a_booleano
from asistente.validador import validar

RAIZ = Path(__file__).resolve().parent
REGLAS = RAIZ / "conocimiento" / "reglas.yaml"
CASOS = RAIZ / "conocimiento" / "casos.yaml"

# En Windows la consola a veces no usa UTF-8: así no fallan las tildes ni «¿».
for flujo in (sys.stdout, sys.stderr):
    try:
        flujo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def cargar_casos(ruta):
    with open(ruta, encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("casos") or []


def titulo(texto):
    print(f"\n{texto}\n{'=' * len(texto)}")


# ===========================================================================
# diagnosticar
# ===========================================================================

NOMBRE_MODO = {"atras": "atrás", "adelante": "delante"}

PALABRAS_POR_QUE = {"?", "por que", "por qué", "porque", "porqué", "pq", "p"}


def preguntar_usuario(hecho, motor):
    """Pregunta al usuario. Acepta si/no y «por qué» para la explicación."""
    texto = motor.base.preguntas[hecho]
    while True:
        try:
            respuesta = input(f"\n{texto} [si / no / por qué] > ").strip().lower()
        except EOFError:
            print()
            return False
        if respuesta in PALABRAS_POR_QUE:
            print(explicacion.por_que(motor, hecho))
        elif respuesta in ("si", "sí", "s", "no", "n"):
            return respuesta in ("si", "sí", "s")
        else:
            print("Responde «si», «no» o «por qué».")


def preguntar_desde_caso(respuestas):
    """Para --caso: responde con lo que pone el caso; lo que no está es «no»."""
    def preguntar(hecho, motor):
        valor = a_booleano(respuestas.get(hecho, False))
        print(f"{motor.base.preguntas[hecho]}  -> {'sí' if valor else 'no'}")
        return valor
    return preguntar


def acciones_en_orden(motor, objetivos):
    """Conclusiones finales en el orden de la estrategia (la más importante primero)."""
    ciertas = [o for o in objetivos if motor.cierto(o)]
    reglas = {o: motor.justificacion.get(o) for o in ciertas}
    clave = ESTRATEGIAS[motor.estrategia]
    return sorted(ciertas, key=lambda o: clave(reglas[o]) if reglas[o] else (0,))


def cmd_diagnosticar(args):
    base = BaseConocimiento.cargar(args.base)
    motor = Motor(base, args.estrategia)
    respuestas = None
    if args.caso:
        caso = next((c for c in cargar_casos(args.casos) if c.get("id") == args.caso), None)
        if caso is None:
            print(f"No existe el caso {args.caso} en {args.casos}")
            return 1
        respuestas = caso.get("respuestas") or {}
        print(f"Caso {args.caso}: {caso.get('descripcion', '')}")

    titulo(f"Diagnóstico de la piscina · encadenamiento hacia {NOMBRE_MODO[args.modo]} · "
           f"estrategia {args.estrategia}")

    if args.modo == "atras":
        preguntar = preguntar_desde_caso(respuestas) if respuestas is not None else preguntar_usuario
        motor.atras(preguntar)
    else:
        # Hacia delante se recogen primero los datos (todas las preguntas)
        # y después se razona. Se saltan las que ya se saben por incompatibles.
        preguntar = preguntar_desde_caso(respuestas) if respuestas is not None else preguntar_usuario
        for hecho in base.preguntas:
            if hecho in motor.hechos:
                continue
            valor = preguntar(hecho, motor)
            motor.preguntadas.append(hecho)
            motor.afirmar(hecho, valor, "usuario")
        motor.adelante({})
        titulo("Cómo ha razonado el motor (ciclo a ciclo)")
        print(explicacion.traza_ciclos(motor))

    for aviso in motor.avisos:
        print(f"AVISO: {aviso}")

    acciones = acciones_en_orden(motor, base.objetivos)
    titulo("Resultado")
    print(f"Preguntas hechas: {len(motor.preguntadas)} de {len(base.preguntas)}")
    if not acciones:
        print("No hace falta ninguna acción: todo lo preguntado está dentro de rango.")
    for i, accion in enumerate(acciones, 1):
        regla = motor.justificacion[accion]
        print(f"  {i}. {accion}   [{regla.id}, prioridad {regla.prioridad}]")

    if respuestas is not None or args.explicar:
        titulo("¿Cómo lo has concluido?")
        print(explicacion.resumen(motor, acciones))
        return 0

    bucle_explicacion(motor, acciones)
    return 0


def bucle_explicacion(motor, acciones):
    print("\nPuedes preguntar:  como  |  como <número o hecho>  |  por que no <hecho>  "
          "|  Enter para terminar")
    while True:
        try:
            orden = input("\n> ").strip()
        except EOFError:
            break
        if not orden:
            break
        bajo = orden.lower()
        if bajo in ("como", "cómo"):
            print(explicacion.resumen(motor, acciones))
        elif bajo.startswith(("como ", "cómo ")):
            objetivo = orden.split(maxsplit=1)[1].strip()
            if objetivo.isdigit() and 1 <= int(objetivo) <= len(acciones):
                objetivo = acciones[int(objetivo) - 1]
            print(explicacion.como(motor, objetivo))
            print(f"   Reglas usadas: {', '.join(explicacion.reglas_usadas(motor, objetivo)) or '-'}")
        elif bajo.startswith(("por que no ", "por qué no ")):
            print(explicacion.por_que_no(motor, orden.split(maxsplit=3)[3].strip()))
        else:
            print("No entiendo la orden.")


# ===========================================================================
# validar
# ===========================================================================

def cmd_validar(args):
    base = BaseConocimiento.cargar(args.base)
    informe = validar(base, cargar_casos(args.casos))
    titulo("Validación de la base de conocimiento")
    for linea in informe.resumen:
        print(f"  - {linea}")
    print(f"\nErrores: {len(informe.errores)}")
    for e in informe.errores:
        print(f"  [ERROR] {e}")
    print(f"Avisos: {len(informe.avisos)}")
    for a in informe.avisos:
        print(f"  [AVISO] {a}")
    print("\nLa base es correcta." if informe.correcto else "\nHay errores que corregir.")
    return 0 if informe.correcto else 1


# ===========================================================================
# probar
# ===========================================================================

def ejecutar_caso(base, caso, modo, estrategia):
    respuestas = {h: a_booleano(v) for h, v in (caso.get("respuestas") or {}).items()}
    motor = Motor(base, estrategia)
    if modo == "adelante":
        motor.adelante(respuestas)
    else:
        motor.atras(lambda hecho, m: respuestas.get(hecho, False))
    faltan = [h for h in caso.get("espera") or [] if not motor.cierto(h)]
    sobran = [h for h in caso.get("no_espera") or [] if motor.cierto(h)]
    return motor, faltan, sobran


def cmd_probar(args):
    base = BaseConocimiento.cargar(args.base)
    casos = cargar_casos(args.casos)
    estrategias = list(ESTRATEGIAS) if args.estrategia == "todas" else [args.estrategia]
    modos = ["adelante", "atras"] if args.modo == "ambos" else [args.modo]

    total_fallos = 0
    for modo in modos:
        for estrategia in estrategias:
            titulo(f"Casos de prueba · hacia {NOMBRE_MODO[modo]} · estrategia {estrategia}")
            fallos = []
            for caso in casos:
                motor, faltan, sobran = ejecutar_caso(base, caso, modo, estrategia)
                ok = not faltan and not sobran
                marca = "OK   " if ok else "FALLA"
                print(f"  {marca} {caso['id']:<5} {caso.get('descripcion', '')}")
                if not ok:
                    fallos.append(caso["id"])
                    if faltan:
                        print(f"          falta: {', '.join(faltan)}")
                    if sobran:
                        print(f"          sobra: {', '.join(sobran)}")
                if args.verbose or not ok:
                    hechas = len(motor.preguntadas) if modo == "atras" else len(caso.get("respuestas") or {})
                    conclusiones = [h for h in motor.conclusiones()]
                    print(f"          conclusiones: {', '.join(conclusiones) or '(ninguna)'}")
                    if modo == "atras":
                        print(f"          preguntas que haría: {hechas}")
            print(f"\n  Resultado: {len(casos) - len(fallos)}/{len(casos)} casos correctos"
                  + (f" · fallan: {', '.join(fallos)}" if fallos else ""))
            total_fallos += len(fallos)
    return 0 if total_fallos == 0 else 1


# ===========================================================================
# simular
# ===========================================================================

def cmd_simular(args):
    # Importamos aquí: así diagnosticar/validar/probar no necesitan scikit-fuzzy.
    from asistente import graficas
    from asistente.simulacion import ESCENARIOS, comparar, tabla_metricas

    escenarios = list(ESCENARIOS) if args.escenario == "todos" else [args.escenario]
    carpeta = RAIZ / args.carpeta
    for escenario in escenarios:
        titulo(f"Simulación · escenario «{escenario}» · {args.horas} h")
        resultados = comparar(escenario, args.horas, args.semilla)
        print(tabla_metricas(resultados))
        if not args.sin_graficas:
            ruta = graficas.comparacion(resultados, escenario, carpeta, args.mostrar)
            print(f"\n  Gráfica: {ruta}")
    if not args.sin_graficas:
        print(f"  Gráfica: {graficas.funciones_pertenencia(carpeta, args.mostrar)}")
        print(f"  Gráfica: {graficas.superficie_control(carpeta, args.mostrar)}")
    return 0


# ===========================================================================
# Argumentos
# ===========================================================================

def construir_parser():
    p = argparse.ArgumentParser(
        prog="cli.py",
        description="Sistema experto y control difuso de una piscina de uso público.")
    p.add_argument("--base", default=str(REGLAS), help="ruta de reglas.yaml")
    p.add_argument("--casos", default=str(CASOS), help="ruta de casos.yaml")
    sub = p.add_subparsers(dest="orden", required=True)

    d = sub.add_parser("diagnosticar", help="diagnóstico interactivo")
    d.add_argument("--modo", choices=["atras", "adelante"], default="atras")
    d.add_argument("--estrategia", choices=list(ESTRATEGIAS), default="prioridad")
    d.add_argument("--caso", help="responder con un caso de casos.yaml (p. ej. C8)")
    d.add_argument("--explicar", action="store_true",
                   help="mostrar el «cómo» al final sin preguntar")
    d.set_defaults(funcion=cmd_diagnosticar)

    s = sub.add_parser("simular", help="simulación del controlador difuso")
    s.add_argument("--escenario", default="verano",
                   choices=["verano", "ola_de_calor", "evento", "invierno", "todos"])
    s.add_argument("--horas", type=int, default=48)
    s.add_argument("--semilla", type=int, default=1)
    s.add_argument("--carpeta", default="resultados")
    s.add_argument("--sin-graficas", action="store_true")
    s.add_argument("--mostrar", action="store_true", help="abrir las gráficas en ventanas")
    s.set_defaults(funcion=cmd_simular)

    v = sub.add_parser("validar", help="revisar la base de conocimiento")
    v.set_defaults(funcion=cmd_validar)

    t = sub.add_parser("probar", help="pasar todos los casos de prueba")
    t.add_argument("--estrategia", choices=list(ESTRATEGIAS) + ["todas"], default="prioridad")
    t.add_argument("--modo", choices=["adelante", "atras", "ambos"], default="ambos")
    t.add_argument("-v", "--verbose", action="store_true")
    t.set_defaults(funcion=cmd_probar)
    return p


def main(argv=None):
    args = construir_parser().parse_args(argv)
    return args.funcion(args)


if __name__ == "__main__":
    sys.exit(main())

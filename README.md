# Sistema Experto de Diagnóstico y Control Difuso: Gestión de Piscinas

Este proyecto implementa un sistema inteligente en Python compuesto por un **Sistema Experto basado en reglas** para el diagnóstico y toma de decisiones técnico-sanitarias en piscinas de uso público, y un **Controlador Difuso** para la regulación automática del caudal de la bomba dosificadora de cloro.

El conocimiento del sistema se basa en el **Real Decreto 742/2013** y la **Guía de Autocontrol de Piscinas de la Junta de Andalucía**.

---

## 📋 Resumen General y Requisitos del Sistema

El proyecto separa estrictamente la **base de conocimiento**, el **motor de inferencia/diagnóstico** y el **módulo de control**, utilizando una única interfaz de línea de comandos (`cli.py`) como punto de entrada.

### Funcionalidades Principales
1. **Conocimiento desacoplado:** Todas las reglas (entre 20 y 40), preguntas e incompatibilidades residen en archivos YAML (`reglas.yaml`), sin lógica del dominio hardcodeada en el código Python.
2. **Doble Encadenamiento:**
   * **Hacia delante (Forward Chaining):** Deducción a partir de hechos conocidos.
   * **Hacia atrás (Backward Chaining):** El sistema formula únicamente las preguntas necesarias al usuario para alcanzar una conclusión.
3. **Módulo de Explicación:** Soporte interactivo para responder a *"¿por qué me lo preguntas?"* durante el interrogatorio y *"¿cómo lo has concluido?"* al finalizar, detallando la traza de reglas disparadas.
4. **Resolución de Conflictos:** Implementación de al menos dos estrategias seleccionables en tiempo de ejecución (*prioridad*, para asegurar que las órdenes de cierre prevalezcan, *especificidad* y *orden*).
5. **Validador de la Base de Conocimiento:** Herramienta de análisis estático que detecta reglas muertas (nunca se disparan), ciclos infinitos, premisas huérfanas y hechos incompatibles.
6. **Controlador Difuso y Simulación:** Regulación del caudal de la bomba de cloro ($0\text{--}100\%$) en función del cloro libre ($0\text{--}5\text{ mg/l}$) y la temperatura del agua ($15\text{--}35^\circ\text{C}$), evaluado mediante simulación comparativa frente a un controlador todo o nada y otro con histéresis y generación de gráficas.
7. **Batería de Pruebas Automatizada:** Validación continua mediante casos de prueba extraídos del dosier (`casos.yaml`).

---

## 📁 Estructura del Repositorio

```text
sistema-experto/
├── conocimiento/
│   ├── reglas.yaml          # Base de conocimiento: preguntas, hechos incompatibles y reglas
│   └── casos.yaml           # Casos de prueba extraídos del dosier (situación y resultados esperados)
├── asistente/
│   ├── __init__.py
│   ├── motor.py             # Motor de inferencia (encadenamiento hacia delante/atrás y estrategias)
│   ├── explicacion.py       # Módulo de trazabilidad ("¿por qué?" y "¿cómo?")
│   ├── validador.py         # Verificación de integridad (ciclos, reglas muertas, incompatibilidades)
│   ├── difuso.py            # Definición de variables, conjuntos difusos y reglas de control
│   ├── simulacion.py        # Modelo dinámico de la piscina, métricas y controlador comparativo
│   └── graficas.py          # Generación de gráficas comparativas de la simulación
├── resultados/              # Gráficas que genera `simular` (no se sube a git)
├── cli.py                   # Punto de entrada único (órdenes: diagnosticar, simular, validar, probar)
├── requirements.txt         # Dependencias del proyecto (PyYAML, numpy, scipy, networkx, scikit-fuzzy, matplotlib)
└── README.md                # Documentación del proyecto
```

---

## 🚀 Instalación y Uso

### 1. Instalación
Clona el repositorio e instala las dependencias necesarias en un entorno virtual:

```bash
git clone <URL_DEL_REPOSITORIO>
cd sistema-experto
python -m venv venv
source venv/bin/activate  # En Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Comandos Disponibles (`cli.py`)

Toda la interacción con el sistema se realiza a través de `cli.py`. Hay que ejecutarlo desde la carpeta del proyecto.

* **Diagnóstico interactivo:**
  ```bash
  python cli.py diagnosticar                                   # hacia atrás, estrategia prioridad
  python cli.py diagnosticar --modo adelante --estrategia orden
  python cli.py diagnosticar --caso C21                        # responde con un caso de casos.yaml
  ```
  * Ante cualquier pregunta se puede contestar `si`, `no` o `por qué` (también `?`).
  * Al terminar se puede escribir `como` (explica todas las conclusiones), `como 2` (solo la segunda), `por que no accion_cerrar_vaso` o pulsar Enter para salir.
  * Opciones: `--modo atras|adelante`, `--estrategia prioridad|especificidad|orden`, `--explicar` (muestra el «cómo» sin preguntar).

* **Validar la base de conocimiento:**
  ```bash
  python cli.py validar
  ```
  Detecta premisas huérfanas, reglas que nunca se disparan, ciclos, problemas con los hechos incompatibles, preguntas sin usar, conclusiones que no sirven para nada y casos de prueba mal escritos.

* **Pasar los casos de prueba:**
  ```bash
  python cli.py probar                       # los dos encadenamientos, estrategia prioridad
  python cli.py probar --estrategia todas    # las tres estrategias
  python cli.py probar --modo atras -v       # muestra conclusiones y preguntas de cada caso
  ```
  Dice qué casos fallan y por qué (`falta:` lo que debía salir y no ha salido; `sobra:` lo que no debía salir).

* **Simular el controlador difuso:**
  ```bash
  python cli.py simular                      # escenario de verano, 48 h
  python cli.py simular --escenario todos    # verano, ola_de_calor, evento, invierno
  python cli.py simular --mostrar            # además abre las gráficas en ventanas
  ```
  Compara el controlador difuso con un **todo o nada** y un **todo o nada con histéresis**, saca la tabla de métricas y guarda las gráficas en `resultados/`.

---

## 🧠 Decisiones de Diseño (Huecos del Dosier)

Para adaptar la normativa (RD 742/2013 y Guía de la Junta de Andalucía) a un sistema computable, el equipo ha tomado las siguientes decisiones donde el dosier dejaba margen de interpretación:

1. **Entrada de datos por intervalos:** el sistema pregunta por intervalos con respuesta sí/no (`¿El pH está fuera de 7,2–8,0?`) en lugar de pedir el número. Así los casos de prueba son directos y el motor no tiene que convertir números.
2. **Umbrales encajados:** la regla de cierre exige primero el estado «fuera de rango» (por ejemplo, R4 pide `ph_fuera_rango` y `ph_menor_6_o_mayor_9`). Así, hacia atrás, solo se pregunta por el umbral de cierre si el valor ya está fuera de rango.
3. **Hechos intermedios:** `ph_fuera_rango`, `cloro_libre_fuera_rango`, `agua_turbia`, `falta_transparencia` y `contaminacion_microbiologica` agrupan un estado para que varias reglas lo usen y haya encadenamiento real.
4. **Prioridades:** el cierre manda (`prioridad: 10`); medidas sanitarias 8; estados intermedios 5; medidas correctoras 3; equipos 1.
5. **Escalado de medidas correctoras:** J3 con el hecho `filtros_lavados` (primero lavar filtros, después cambiar el material filtrante); J7 escala a J8 cuando el análisis confirma E. coli o Pseudomonas.
6. **Sin negación:** el motor no tiene «NO filtros_lavados», así que con los filtros ya lavados se recomiendan las dos medidas de J3; la estrategia decide cuál va primero.
7. **Langelier y síntomas visuales:** el índice de Langelier se deja como acción («calcular el índice de Langelier»). El agua verde, la espuma o el olor fuerte no están en el dosier y quedan fuera.
8. **Cubiertas y aire:** «en cubiertas, renovar más el aire» (A2) se aplica cuando el cloro libre está fuera de rango en una piscina cubierta. Del cloro combinado (A3) y del bromo (A4) solo se cubre el cierre.
9. **Transparencia (A7):** se cierra solo si no se distingue ni el desagüe ni el disco de Secchi; si solo falla el desagüe, se deduce `falta_transparencia` sin cierre.
10. **Mundo cerrado:** lo que el usuario no responde o ninguna regla demuestra se toma como falso (igual que en `probar`, donde lo que no está en el caso es «no»).
11. **Estrategias de resolución de conflictos:** `prioridad` (mayor prioridad primero), `especificidad` (la regla con más premisas primero) y `orden` (la primera del archivo). Se eligen con `--estrategia`.
12. **Controlador difuso (Mamdani, scikit-fuzzy):**
    * Entradas: cloro libre 0–5 mg/l (`muy_bajo`, `bajo`, `correcto`, `alto`) y temperatura del agua 15–35 °C (`fria`, `templada`, `calida`). Salida: caudal de la bomba 0–100 % (`parada`, `baja`, `media`, `alta`). 12 reglas (4 × 3), desborrosificación por centroide.
    * Ajuste: la primera tabla tenía «cloro correcto y agua templada → caudal bajo» y sobredosificaba de noche (9,8 h fuera de rango en el escenario de verano). Se cambió a «parada» y el tiempo fuera de rango pasó a 0 h.
13. **Modelo de la simulación** (el dosier no da uno): el cloro se descompone más deprisa con calor (`k = 0,04 · 1,08^(T−20)` por hora), los bañistas consumen hasta 0,35 mg/l por hora, la bomba al 100 % aporta 1,2 mg/l por hora y lo dosificado tarda 60 minutos en llegar al sensor. El sensor tiene un pequeño ruido (semilla fija para que los resultados se repitan).
14. **Métricas de la comparación:** horas con el cloro fuera de 0,5–2,0 mg/l (la que propone el dosier), cloro mínimo y máximo, caudal medio (gasto de producto) y cambios bruscos de la bomba (más de 30 puntos de un paso a otro).

### Resultados de la simulación (48 h)

| Escenario | Horas fuera de 0,5–2,0 · Todo o nada | Histéresis | Difuso |
|---|---|---|---|
| Verano | 5,25 | 16,83 | 0,0 |
| Ola de calor | 8,5 | 12,58 | 0,0 |
| Evento (doble de bañistas) | 5,58 | 15,83 | 1,33 |
| Invierno | 11,67 | 24,33 | 0,0 |

El todo o nada y la histéresis dosifican al 100 % y, por el retraso de 60 minutos, se pasan de 2,0 mg/l. La histéresis cambia la bomba menos veces, pero deja bajar más el cloro antes de encender y por eso se pasa todavía más. El difuso dosifica de forma proporcional y no tiene cambios bruscos. Su punto débil es el evento: no sabe cuántos bañistas hay y solo reacciona cuando el cloro ya ha bajado.

---

## 👥 Autores
* Víctor Daniel Rodríguez Figueroa
* Manuel Avecillas Gavilán
* Alejandro López Claro

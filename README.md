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
4. **Resolución de Conflictos:** Implementación de al menos dos estrategias seleccionables en tiempo de ejecución (ej. por *prioridad* para asegurar que las órdenes de cierre prevalezcan, y por *especificidad* u *orden*).
5. **Validador de la Base de Conocimiento:** Herramienta de análisis estático que detecta reglas muertas (nunca se disparan), ciclos infinitos, premisas huérfanas y hechos incompatibles.
6. **Controlador Difuso y Simulación:** Regulación del caudal de la bomba de cloro ($0\text{--}100\%$) en función del cloro libre ($0\text{--}5\text{ mg/l}$) y la temperatura del agua ($15\text{--}35^\circ\text{C}$), evaluado mediante simulación comparativa (ej. frente a un controlador On-Off o PID) y generación de gráficas.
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
├── cli.py                   # Punto de entrada único (órdenes: diagnosticar, simular, validar, probar)
├── requirements.txt         # Dependencias del proyecto (PyYAML, numpy, scikit-fuzzy, matplotlib, etc.)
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

Toda la interacción con el sistema se realiza a través de `cli.py`:

* **Ejecutar un diagnóstico interactivo:**
  ```bash
  python cli.py diagnosticar --estrategia prioridad --modo atras
  ```
  *(Durante la ejecución, escribe `por que` ante cualquier pregunta para conocer el motivo, y `como` al finalizar para ver las reglas aplicadas).*

* **Validar la base de conocimiento:**
  ```bash
  python cli.py validar
  ```
  *(Comprueba ciclos, premisas sin pregunta/conclusión y hechos incompatibles en `reglas.yaml`).*

* **Ejecutar la batería de casos de prueba:**
  ```bash
  python cli.py probar
  ```
  *(Evalúa automáticamente todos los escenarios definidos en `casos.yaml` e informa de los fallos).*

* **Simular el controlador difuso:**
  ```bash
  python cli.py simular
  ```
  *(Ejecuta la simulación de dosificación de cloro, calcula el tiempo fuera del rango legal $0,5\text{--}2,0\text{ mg/l}$ y genera las gráficas comparativas).*

---

## 🧠 Decisiones de Diseño (Huecos del Dosier)

Para adaptar la normativa (RD 742/2013 y Guía de la Junta de Andalucía) a un sistema computable, el equipo ha tomado las siguientes decisiones técnicas donde el dosier dejaba margen de interpretación:

1. **Entrada de datos (Valores numéricos vs. Intervalos):** 
   * *[Completar con vuestra decisión: ej. "El sistema solicita el valor numérico exacto al usuario (ej. nivel de pH o turbidez) y una capa de preprocesamiento los traduce a hechos booleanos (`ph_fuera_7_2_a_8`, `turbidez_mayor_20`) antes de invocar al motor"].*
2. **Jerarquía y encadenamiento de umbrales:**
   * Se han incluido reglas de implicación lógica entre umbrales encajados (por ejemplo, si `turbidez_mayor_20` es cierto, se deduce automáticamente `turbidez_mayor_5` para activar tanto las medidas de mantenimiento como el cierre preventivo).
3. **Prioridad de Cierre del Vaso:**
   * Todas las reglas que conllevan la acción `accion_cerrar_vaso` tienen asignada la máxima prioridad (`prioridad: 10`), garantizando que la seguridad sanitaria prevalezca sobre acciones correctoras menores en la estrategia de resolución de conflictos.
4. **Escalado de medidas correctoras:**
   * En incidencias iterativas (como turbidez en fila J3 o indicadores microbiológicos en J7), se han introducido hechos de estado previo (ej. `filtros_lavados`) para diferenciar la primera intervención de la segunda (cambio de material filtrante).
5. **Cálculo del Índice de Langelier y síntomas visuales:**
   * Siguiendo las directrices del dosier, el cálculo del índice de Langelier ante un pH fuera de rango se modela como una acción final recomendada, y los síntomas subjetivos no normativos (agua verde, olor fuerte) quedan excluidos del sistema.
6. **Parametrización del Controlador Difuso:**
   * *[Completar con vuestros parámetros: ej. "Se han definido funciones de pertenencia trapezoidales/triangulares para el cloro libre ($0\text{--}5\text{ mg/l}$) y temperatura ($15\text{--}35^\circ\text{C}$), comparando el controlador Mamdani frente a un controlador todo/nada (On-Off) usando como métrica principal el porcentaje de tiempo fuera del rango legal ($0,5\text{--}2,0\text{ mg/l}$)"].*

---

## 👥 Autores
* Víctor Daniel Rodríguez Figueroa
* Manuel Avecillas Gavilán
* Alejandro López Claro

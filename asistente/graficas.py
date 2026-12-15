"""
Gráficas de la simulación y del controlador difuso. Se guardan como PNG en
la carpeta resultados/ (se crea sola).
"""

from pathlib import Path

import matplotlib
import numpy as np

from . import difuso as dif
from .simulacion import RANGO_MAX, RANGO_MIN

COLORES = {"Todo o nada": "#d1495b", "Histéresis": "#edae49", "Difuso": "#00798c"}


def _plt(mostrar):
    if not mostrar:
        matplotlib.use("Agg")      # sin ventana: solo guardar archivos
    import matplotlib.pyplot as plt
    return plt


def comparacion(resultados, escenario, carpeta="resultados", mostrar=False):
    """Cloro, caudal de la bomba y condiciones (temperatura y bañistas)."""
    plt = _plt(mostrar)
    fig, ejes = plt.subplots(3, 1, figsize=(11, 9), sharex=True,
                             gridspec_kw={"height_ratios": [3, 2, 1.4]})
    ax_cloro, ax_caudal, ax_cond = ejes

    ax_cloro.axhspan(RANGO_MIN, RANGO_MAX, color="#2e7d32", alpha=0.08,
                     label="Rango legal 0,5–2,0 mg/l")
    for limite in (RANGO_MIN, RANGO_MAX):
        ax_cloro.axhline(limite, color="#2e7d32", ls="--", lw=1)
    for r in resultados:
        ax_cloro.plot(r.horas, r.cloro, color=COLORES.get(r.nombre), lw=1.6, label=r.nombre)
        ax_caudal.plot(r.horas, r.caudal, color=COLORES.get(r.nombre), lw=1.2, label=r.nombre)
    ax_cloro.set_ylabel("Cloro libre (mg/l)")
    ax_cloro.set_title(f"Comparación de controladores · escenario «{escenario}»")
    ax_cloro.legend(loc="upper right", fontsize=9)
    ax_cloro.set_ylim(0, max(3.0, max(r.cloro.max() for r in resultados) + 0.2))

    ax_caudal.set_ylabel("Caudal bomba (%)")
    ax_caudal.set_ylim(-5, 105)

    r0 = resultados[0]
    ax_cond.plot(r0.horas, r0.temperatura, color="#6a4c93", lw=1.4)
    ax_cond.set_ylabel("Temp. agua (°C)", color="#6a4c93")
    ax_ban = ax_cond.twinx()
    ax_ban.fill_between(r0.horas, r0.ocupacion, color="#8ab17d", alpha=0.4, step="mid")
    ax_ban.set_ylabel("Ocupación", color="#5b8a4c")
    ax_cond.set_xlabel("Horas")
    for ax in ejes:
        ax.grid(alpha=0.25)
        ax.set_xticks(np.arange(0, r0.horas[-1] + 1, 6))

    fig.tight_layout()
    ruta = _guardar(fig, carpeta, f"comparacion_{escenario}.png")
    _cerrar(plt, fig, mostrar)
    return ruta


def funciones_pertenencia(carpeta="resultados", mostrar=False):
    """Las funciones de pertenencia de las tres variables."""
    plt = _plt(mostrar)
    fig, ejes = plt.subplots(3, 1, figsize=(9, 8))
    for ax, var, titulo in zip(ejes, (dif.cloro, dif.temperatura, dif.caudal),
                               ("Cloro libre medido (mg/l)", "Temperatura del agua (°C)",
                                "Caudal de la bomba dosificadora (%)")):
        for etiqueta, termino in var.terms.items():
            ax.plot(var.universe, termino.mf, lw=2, label=etiqueta)
        ax.set_title(titulo)
        ax.set_ylabel("Pertenencia")
        ax.set_ylim(-0.05, 1.08)
        ax.legend(loc="center right", fontsize=9)
        ax.grid(alpha=0.25)
    ejes[0].axvspan(RANGO_MIN, RANGO_MAX, color="#2e7d32", alpha=0.08)
    fig.tight_layout()
    ruta = _guardar(fig, carpeta, "funciones_pertenencia.png")
    _cerrar(plt, fig, mostrar)
    return ruta


def superficie_control(carpeta="resultados", mostrar=False):
    """Mapa del caudal que da el difuso para cada cloro y temperatura."""
    plt = _plt(mostrar)
    cs, ts, z = dif.superficie()
    fig, ax = plt.subplots(figsize=(8, 5.5))
    mapa = ax.contourf(cs, ts, z, levels=np.arange(0, 101, 5), cmap="viridis")
    fig.colorbar(mapa, ax=ax, label="Caudal de la bomba (%)")
    ax.axvline(RANGO_MIN, color="white", ls="--", lw=1)
    ax.axvline(RANGO_MAX, color="white", ls="--", lw=1)
    ax.set_xlabel("Cloro libre medido (mg/l)")
    ax.set_ylabel("Temperatura del agua (°C)")
    ax.set_title("Superficie de control del controlador difuso")
    fig.tight_layout()
    ruta = _guardar(fig, carpeta, "superficie_control.png")
    _cerrar(plt, fig, mostrar)
    return ruta


def _guardar(fig, carpeta, nombre):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / nombre
    fig.savefig(ruta, dpi=130)
    return ruta


def _cerrar(plt, fig, mostrar):
    if mostrar:
        plt.show()
    plt.close(fig)

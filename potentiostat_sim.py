#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Имитационное моделирование трёхэлектродного потенциостата.

Выполняется по методичке «Исследование потенциостата» (Томск, 2026):
эксперименты а)-г) раздела 4.4 на модели по рисункам 1 и 2.

Инструменты: spicelib (редактирование netlist и чтение raw) + ngspice (расчёт).
Схема и параметры — в файле potentiostat.cir (R1=R2=10 кОм, Rf=100 кОм,
Rs=100 Ом, Rct=1 кОм, Cdl=20 мкФ, Rre=10 кОм, ОУ — однополюсная макромодель
с усилением 1e6; GBW задаётся параметром).

Запуск:  python potentiostat_sim.py [каталог_для_результатов] [--ngspice <путь>]
         --ngspice — путь к ngspice(.exe/_con.exe) ИЛИ просто к папке с ним
Результаты: 4 графика PNG + сводка в консоли + CSV с числами.

Требуется симулятор ngspice (spicelib только им управляет):
  Windows : архив с https://sourceforge.net/projects/ngspice/files/ng-spice-rework/
            (например ngspice-47_64.7z) распаковать в C:\\ — появится C:\\Spice64\\bin\\ngspice.exe;
            либо  choco install ngspice -y
  Linux   : sudo apt install ngspice
  macOS   : brew install ngspice
Скрипт ищет ngspice сам: в папке из --ngspice, в переменной окружения
NGSPICE_EXE, в PATH и в стандартных расположениях Windows.
"""
import csv
import glob
import json
import os
import shutil
import sys

BUNDLED_NGSPICE = "C:/Users/maksv/Desktop/papka/APP/FPGA/Spice64/bin/ngspice_con.exe"   # путь в песочнице
if os.path.isdir(BUNDLED_NGSPICE) and shutil.which("ngspice") is None:
    os.environ["PATH"] = BUNDLED_NGSPICE + os.pathsep + os.environ.get("PATH", "")

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from spicelib.editor.spice_editor import SpiceEditor
from spicelib.simulators.ngspice_simulator import NGspiceSimulator
from spicelib.raw.raw_read import RawRead


def _parse_argv():
    """Разбирает аргументы командной строки: [каталог_результатов] и --ngspice <путь>."""
    outdir = ngspice = None
    argv = sys.argv[1:]
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--ngspice", "-n") and i + 1 < len(argv):
            ngspice = argv[i + 1]
            i += 2
        elif a.startswith("--ngspice="):
            ngspice = a.split("=", 1)[1]
            i += 1
        elif outdir is None and not a.startswith("-"):
            outdir = a
            i += 1
        else:
            i += 1
    return outdir, ngspice


ARGV_OUTDIR, ARGV_NGSPICE = _parse_argv()


def find_ngspice(hint=None):
    """Ищет ngspice: --ngspice -> переменная NGSPICE_EXE -> PATH -> стандартные папки Windows.

    hint — путь к исполняемому файлу ngspice(.exe/_con.exe) или к папке,
    внутри которой exe ищется рекурсивно (например ...\\FPGA\\Spice64).
    """
    def _try_dir(d):
        hits = (glob.glob(os.path.join(d, "**", "ngspice_con.exe"), recursive=True)
                + glob.glob(os.path.join(d, "**", "ngspice.exe"), recursive=True)
                + glob.glob(os.path.join(d, "**", "ngspice"), recursive=True))
        for h in hits:
            if os.path.isfile(h):
                return h
        return None

    if hint:
        p = os.path.abspath(hint)
        if os.path.isfile(p):
            return p
        if os.path.isdir(p):
            hit = _try_dir(p)
            if hit:
                return hit
            print(f"ВНИМАНИЕ: в «{hint}» не найден исполняемый файл ngspice — ищу дальше")
        else:
            print(f"ВНИМАНИЕ: путь «{hint}» не существует — ищу дальше")
    p = os.environ.get("NGSPICE_EXE")
    if p and os.path.isfile(p):
        return p
    for name in ("ngspice_con", "ngspice", "ngspice_con.exe", "ngspice.exe"):
        w = shutil.which(name)
        if w:
            return w
    if os.name == "nt":
        roots = [r"C:\Spice64", r"C:\Apps\NGSpice64", r"C:\ngspice",
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ngspice"),
                 os.path.join(os.environ.get("PROGRAMFILES", ""), "ngspice")]
        cand = []
        for root in roots:
            cand += [os.path.join(root, "bin", "ngspice_con.exe"),
                    os.path.join(root, "bin", "ngspice.exe"),
                    os.path.join(root, "ngspice_con.exe"),
                    os.path.join(root, "ngspice.exe")]
        cand += glob.glob(r"C:\Spice*\bin\ngspice*.exe")
        cand += glob.glob(r"C:\ngspice*\bin\ngspice*.exe")
        for c in cand:
            if c and os.path.isfile(c):
                return c
    return None


if not NGspiceSimulator.is_available():
    _exe = find_ngspice(ARGV_NGSPICE)
    if _exe:
        NGspiceSimulator = NGspiceSimulator.create_from(_exe)
    else:
        sys.exit(
            "Не найден симулятор ngspice (spicelib лишь управляет им).\n"
            "Варианты:\n"
            " 1) указать, где он лежит (файл или папка):\n"
            "      python potentiostat_sim.py --ngspice \"C:\\Users\\maksv\\Desktop\\papka\\APP\\FPGA\\Spice64\"\n"
            " 2) задать переменную:  set NGSPICE_EXE=C:\\Spice64\\bin\\ngspice_con.exe\n"
            " 3) добавить папку с ngspice.exe в PATH и перезапустить консоль\n"
            " 4) установить: Windows — архив с\n"
            "      https://sourceforge.net/projects/ngspice/files/ng-spice-rework/\n"
            "      (например ngspice-47_64.7z, ~8 МБ, распаковать в C:\\) или choco install ngspice -y;\n"
            "      Linux: sudo apt install ngspice;   macOS: brew install ngspice")

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10.5,
    "axes.grid": True,
    "axes.unicode_minus": False,
    "figure.dpi": 150,
})

RF = 100e3  # Rf, Ом (ток I = UI / Rf)
FRONT = 0.5 # момент ступеньки, с
RISE = 1e-3 # длительность быстрого фронта, с
FAST_PWL = "PWL(0 0 0.5 0 0.501 0.5 0.7 0.5)"   # быстрый фронт 1 мс
DOC_PWL = "PWL(0 0 0.5 0 0.6 0.5 2 0.5)"        # ступенька из методички (фронт 0.1 с)


# ---------------------------------------------------------------- утилиты
def find_base_netlist():
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "potentiostat.cir"),
                 os.path.join(here, "..", "download", "potentiostat.cir"),
                 os.path.join(os.getcwd(), "potentiostat.cir")):
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    sys.exit("Не найден базовый netlist potentiostat.cir")


BASE_NETLIST = find_base_netlist()
OUTDIR = os.path.abspath(ARGV_OUTDIR) if ARGV_OUTDIR else os.path.dirname(os.path.abspath(__file__))
RUNDIR = os.path.join(OUTDIR, "runs")
os.makedirs(RUNDIR, exist_ok=True)


def run_case(name, vset=None, analysis=".tran 50u 0.7", params=None):
    ed = SpiceEditor(BASE_NETLIST)
    ed.remove_instruction(".tran 2m 2")
    if vset is not None:
        ed.set_component_value("Vset", vset)
    for k, v in (params or {}).items():
        ed.set_parameter(k, v)
    ed.add_instruction(analysis)
    run = os.path.join(RUNDIR, f"{name}.cir")
    ed.save_netlist(run)
    NGspiceSimulator.run(run, timeout=180, exe_log=True)
    rawfile = run.replace(".cir", ".raw")
    if not os.path.exists(rawfile):
        with open(run.replace(".cir", ".log"), errors="ignore") as f:
            tail = "\n".join(f.read().strip().splitlines()[-8:])
        sys.exit(f"ngspice не создал raw-файл для {name}:\n{tail}")
    raw = RawRead(rawfile)
    d = {"t": np.asarray(raw.get_trace("time").data)}
    for nm, key in (("v(ng)", "U"), ("v(nI)", "UI"), ("v(nCE)", "VCE"),
                    ("v(nRE)", "VRE"), ("v(nWE)", "VWE"), ("v(nA)", "VA")):
        d[key] = np.asarray(raw.get_trace(nm).data)
    d["I"] = d["UI"] / RF          # ток рабочего электрода, А
    return d


def run_dc(name, params=None):
    """Режим .dc: возврат U, I, VCE, VRE."""
    ed = SpiceEditor(BASE_NETLIST)
    ed.remove_instruction(".tran 2m 2")
    for k, v in (params or {}).items():
        ed.set_parameter(k, v)
    ed.add_instruction(".dc Vset -1 1 0.02")
    run = os.path.join(RUNDIR, f"{name}.cir")
    ed.save_netlist(run)
    NGspiceSimulator.run(run, timeout=180, exe_log=True)
    raw = RawRead(run.replace(".cir", ".raw"))
    u = np.asarray(raw.get_trace("v(ng)").data)
    ui = np.asarray(raw.get_trace("v(ni)").data)
    vce = np.asarray(raw.get_trace("v(nce)").data)
    vre = np.asarray(raw.get_trace("v(nre)").data)
    return u, ui / RF, vce, vre


def fit_tau(t, y, yss, t0, t1):
    """Показательный спад y-yss = A*exp(-(t-t0)/tau): возвращает tau, с."""
    m = (t >= t0) & (t <= t1) & (y - yss > 0.02 * max(y.max() - yss, 1e-12))
    if m.sum() < 5:
        return np.nan
    ln = np.log(y[m] - yss)
    k, _ = np.polyfit(t[m], ln, 1)
    return -1.0 / k if k < 0 else np.nan


def settle_time(t, y, yss, t0, tol=0.02):
    """Время установления (с момента t0) до выхода тока в коридор +-tol*|yss|."""
    tol = tol * abs(yss) if yss else tol * max(abs(y).max(), 1e-12)
    bad = np.where(np.abs(y - yss) > tol)[0]
    bad = bad[t[bad] > t0]
    return t[bad[-1]] - t0 if len(bad) else 0.0


def relax_time(t, y, yss, t0, tol=0.05):
    """Время релаксации после фронта: вход в трубу +-tol*(Imax-yss), с."""
    amp = abs(y.max() - yss)
    tol = tol * amp if amp else tol
    bad = np.where(np.abs(y - yss) > tol)[0]
    bad = bad[t[bad] > t0]
    return t[bad[-1]] - t0 if len(bad) else 0.0


def save_csv(fname, header, rows):
    p = os.path.join(OUTDIR, fname)
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(header)
        w.writerows(rows)
    print(f"  CSV: {p}")


# ---------------------------------------------------------------- эксперимент а
def experiment_a():
    print("\n=== а) Статическая характеристика (.dc, Uупр от -1 до +1 В) ===")
    u, i, vce, vre = run_dc("exp_a_dc")
    slope = np.polyfit(u, i, 1)[0]
    err = np.max(np.abs(u + vre))   # погрешность: Uзад - E(РЭ) = U + V(nRE)
    print(f"  Наклон I(U) = {slope*1e3:.3f} мА/В  (1/Rct = {1/1e3*1e3:.3f} мА/В)")
    print(f"  Максимальная погрешность задания потенциала: {err*1e6:.2f} мкВ")
    print(f"  Ток при U=+-1 В: I(+1)={i[np.searchsorted(u,1.0)]*1e3:.3f} мА, I(-1)={i[np.searchsorted(u,-1.0)]*1e3:.3f} мА")

    fig, ax = plt.subplots(1, 2, figsize=(10, 4.4), constrained_layout=True)
    ax[0].plot(u, i * 1e3, lw=2, color="tab:blue")
    ax[0].set_xlabel("Uупр (Uзад), В")
    ax[0].set_ylabel("I = UI/Rf, мА")
    ax[0].set_title("Ток РЭ от заданного потенциала")
    ax[0].annotate(f"наклон = {slope*1e3:.3f} мА/В ≈ 1/Rct\n(Rct = 1 кОм)",
                   xy=(0.05, 0.05), xycoords="axes fraction", va="bottom")
    ax[1].plot(u, vre, lw=2, color="tab:green", label="V(nRE) = -Uзад (ЭС)")
    ax[1].plot(u, vce, lw=2, color="tab:red", label="V(nCE) — выход DA1")
    ax[1].set_xlabel("Uупр (Uзад), В")
    ax[1].set_ylabel("Напряжение, В")
    ax[1].set_title("Потенциалы узлов контура")
    ax[1].legend(loc="lower left", fontsize=9)
    ax[1].annotate("|V(nCE)| = |Uзад|·(1+Rs/Rct)\nDA1 компенсирует Rs",
                   xy=(0.45, 0.78), xycoords="axes fraction", fontsize=9)
    fig.suptitle("Рисунок 1 — Статическая характеристика потенциостата (эксперимент а)")
    p = os.path.join(OUTDIR, "exp_a_static.png")
    fig.savefig(p)
    plt.close(fig)
    print(f"  PNG: {p}")

    # «Таблица 3» методички: Uупр, UI, I
    rows = []
    for uu in (-1.0, -0.5, 0.0, 0.5, 1.0):
        k = np.searchsorted(u, uu)
        rows.append([f"{uu:+.2f}", f"{i[k]*RF:+.3f}", f"{i[k]*1e6:+.1f}"])
    save_csv("exp_a_table3.csv", ["Uупр, В", "UI, В", "I = UI/Rf, мкА"], rows)
    return {"slope_mA_per_V": slope * 1e3, "err_uV": err * 1e6,
            "table3": rows}


# ---------------------------------------------------------------- эксперимент б
def experiment_b():
    print("\n=== б) Потенциостатическая ступенька 0 -> 0.5 В ===")
    d1 = run_case("exp_b_slow", vset=DOC_PWL, analysis=".tran 2m 1.2",
                  params={"GBW1v": "1e12", "GBW3v": "1e12"})
    d2 = run_case("exp_b_fast", vset=FAST_PWL, analysis=".tran 50u 0.6",
                  params={"GBW1v": "1e12", "GBW3v": "1e12"})
    iss = d2["I"][-1]
    tau = settle_time(d2["t"], d2["I"], iss, FRONT + RISE, tol=0.02)
    spike = d2["I"].max()
    i_theory = 20e-6 * 0.5 / RISE   # Cdl*dU/dt на фронте
    print(f"  Медленный фронт (0.1 с): I на фронте = {d1['I'].max()*1e3:.2f} мА, "
          f"установившееся = {d1['I'][-1]*1e3:.3f} мА (U/Rct = 0.5 мА)")
    print(f"  Быстрый фронт (1 мс): всплеск = {spike*1e3:.1f} мА "
          f"(Cdl·dU/dt = {i_theory*1e3:.0f} мА), спад к {iss*1e3:.2f} мА")
    print(f"  Установление тока в трубу ±2%: {tau*1e3:.2f} мс — тот же масштаб, что Rs·Cdl = 2.0 мс")

    fig, ax = plt.subplots(1, 2, figsize=(10.5, 4.4), constrained_layout=True)
    ax[0].plot(d1["t"], d1["I"] * 1e3, lw=2, color="tab:blue", label="I = UI/Rf")
    axa = ax[0].twinx()
    axa.plot(d1["t"], d1["U"], lw=1.4, ls="--", color="gray", label="Uзад")
    axa.set_ylabel("Uзад, В")
    axa.grid(False)
    ax[0].set_xlabel("t, с")
    ax[0].set_ylabel("I, мА")
    ax[0].set_title("Ступенька по методичке (фронт 0.1 с)")
    ax[0].annotate("на фронте I = U/Rct + Cdl·dU/dt\n= 0.5 мА + 0.1 мА",
                   xy=(0.66, 0.16), xycoords="data", fontsize=9)
    h1, l1 = ax[0].get_legend_handles_labels()
    h2, l2 = axa.get_legend_handles_labels()
    ax[0].legend(h1 + h2, l1 + l2, loc="lower right", fontsize=9)

    m = d2["t"] < FRONT + 15e-3
    ax[1].plot((d2["t"][m] - FRONT) * 1e3, d2["I"][m] * 1e3, lw=2, color="tab:blue")
    ax[1].axhline(iss * 1e3, color="gray", ls=":", lw=1, label="I уст = U/Rct = 0.5 мА")
    ax[1].set_xlabel("t от начала фронта, мс")
    ax[1].set_ylabel("I, мА")
    ax[1].set_title("Быстрый фронт (1 мс): зарядка двойного слоя")
    ax[1].legend(loc="upper right", fontsize=9)
    ax[1].annotate(f"всплеск {spike*1e3:.1f} мА\nустановление (±2%) ~{tau*1e3:.1f} мс\n(Rs·Cdl = 2.0 мс)",
                   xy=(0.42, 0.55), xycoords="axes fraction", fontsize=9)
    fig.suptitle("Рисунок 2 — Потенциостатическая ступенька 0 -> 0.5 В (эксперимент б)")
    p = os.path.join(OUTDIR, "exp_b_step.png")
    fig.savefig(p)
    plt.close(fig)
    print(f"  PNG: {p}")
    return {"I_slow_max_mA": d1["I"].max() * 1e3, "I_ss_mA": iss * 1e3,
            "spike_mA": spike * 1e3, "tau_ms": tau * 1e3}


# ---------------------------------------------------------------- эксперимент в
def experiment_c():
    print("\n=== в) Влияние сопротивления раствора Rs (100/300/1000 Ом) ===")
    data = {}
    rows = []
    for rs in (100, 300, 1000):
        d = run_case(f"exp_c_Rs{rs}", vset=FAST_PWL, params={"Rsv": str(rs)})
        iss = d["I"][-1]
        ts = settle_time(d["t"], d["I"], iss, FRONT + RISE, tol=0.02)
        ratio = (d["I"].max() - iss) / iss if iss else np.nan
        tau_th = (rs * 1000 / (rs + 1000)) * 20e-6      # (Rs||Rct)*Cdl
        data[rs] = d
        rows.append([rs, f"{tau_th*1e3:.2f}", f"{ts*1e3:.1f}", f"{ratio:.0f}",
                     f"{d['I'].max()*1e3:.2f}"])
        print(f"  Rs={rs:4d} Ом: tau_теор=(Rs||Rct)Cdl={tau_th*1e3:5.2f} мс; "
              f"время установления (2%) = {ts*1e3:6.1f} мс; Imax/Iуст = {ratio:4.0f}")

    fig, ax = plt.subplots(1, 2, figsize=(10.5, 4.4), constrained_layout=True)
    colors = {100: "tab:blue", 300: "tab:orange", 1000: "tab:red"}
    for rs, d in data.items():
        m = (d["t"] > FRONT - 2e-3) & (d["t"] < FRONT + 30e-3)
        ax[0].plot((d["t"][m] - FRONT) * 1e3, d["I"][m] * 1e3, lw=1.6,
                   color=colors[rs], label=f"Rs = {rs} Ом")
        ax[1].semilogy((d["t"][m] - FRONT) * 1e3,
                       np.abs(d["I"][m] - d["I"][-1]) * 1e3 + 1e-4, lw=1.6,
                       color=colors[rs], label=f"Rs = {rs} Ом")
    ax[0].set_xlabel("t от начала фронта, мс")
    ax[0].set_ylabel("I, мА")
    ax[0].set_title("Фронт тока при разных Rs")
    ax[0].legend(loc="upper right", fontsize=9)
    ax[1].set_xlabel("t от начала фронта, мс")
    ax[1].set_ylabel("|I - Iуст|, мА")
    ax[1].set_title("Затухание отклонения (лог. шкала)")
    ax[1].legend(loc="upper right", fontsize=9)
    fig.suptitle("Рисунок 3 — Влияние сопротивления раствора Rs (эксперимент в)")
    p = os.path.join(OUTDIR, "exp_c_rs.png")
    fig.savefig(p)
    plt.close(fig)
    print(f"  PNG: {p}")
    save_csv("exp_c_rs.csv",
             ["Rs, Ом", "tau_теор=(Rs||Rct)Cdl, мс", "t_уст(2%), мс", "Imax/Iуст, раз", "I_max, мА"],
             rows)
    return {"rows": rows}


# ---------------------------------------------------------------- эксперимент г
def experiment_d():
    print("\n=== г) Устойчивость контура и подбор Cf ===")
    # г-1: форма выходного напряжения DA1 при Cf=0
    cases = [("Rs=100, Cdl=20мкФ", {"Rsv": "100", "Cfv": "1f"}),
             ("Rs=1000, Cdl=20мкФ", {"Rsv": "1000", "Cfv": "1f"}),
             ("Rs=1000, Cdl=200мкФ", {"Rsv": "1000", "Cdlv": "200u", "Cfv": "1f"})]
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.6), constrained_layout=True)
    p2p_list = []
    for idx, (label, params) in enumerate(cases):
        d = run_case(f"exp_d_case{idx}", vset=FAST_PWL, params=params)
        m = (d["t"] > FRONT - 1e-3) & (d["t"] < FRONT + 30e-3)
        p2p = d["VCE"][m].max() - d["VCE"][m].min()
        p2p_list.append(p2p)
        ax[0].plot((d["t"][m] - FRONT) * 1e3, d["VCE"][m], lw=1.4, label=label)
        print(f"  {label}: размах V(DA1) = {p2p:7.2f} В")
    ax[0].set_xlabel("t от начала фронта, мс")
    ax[0].set_ylabel("V(nCE) — выход DA1, В")
    ax[0].set_title("Cf = 0: колебания растут с Rs и Cdl")
    ax[0].legend(loc="upper right", fontsize=9)

    # г-2: подбор Cf при Rs=1000, Cdl=20мкФ
    cf_list = [("0 (без Cf)", "1f"), ("1 нФ", "1n"), ("100 нФ", "100n"), ("1 мкФ", "1u")]
    rows = []
    for label, cfv in cf_list:
        d = run_case(f"exp_d_Cf{cfv}", vset=FAST_PWL, params={"Rsv": "1000", "Cfv": cfv})
        m = (d["t"] > FRONT - 1e-3) & (d["t"] < FRONT + 30e-3)
        p2p = d["VCE"][m].max() - d["VCE"][m].min()
        iss = d["I"][-1]
        ts = settle_time(d["t"], d["I"], iss, FRONT + RISE, tol=0.02)
        ax[1].plot((d["t"][m] - FRONT) * 1e3, d["VCE"][m], lw=1.5,
                   label=f"Cf = {label}")
        rows.append([label, f"{p2p:.2f}", f"{ts*1e3:.1f}",
                     "колебания" if p2p > 1 else ("практ. монотонный" if p2p < 0.5 else "слабые колебания")])
        print(f"  Cf={label:12s}: размах V(DA1) = {p2p:6.2f} В, время установления = {ts*1e3:6.1f} мс")
    ax[1].set_xlabel("t от начала фронта, мс")
    ax[1].set_ylabel("V(nCE) — выход DA1, В")
    ax[1].set_title("Подбор Cf (Rs=1 кОм, Cdl=20 мкФ)")
    ax[1].legend(loc="upper right", fontsize=9)
    ax[1].annotate("эффективное Cf ≈ Cdl·(Rs||Rct)/(R1||R2) ≈\n≈ 20мкФ·500Ом/5кОм = 2 мкФ",
                   xy=(0.42, 0.08), xycoords="axes fraction", fontsize=9)
    fig.suptitle("Рисунок 4 — Устойчивость контура управления и частотная компенсация (эксперимент г)")
    p = os.path.join(OUTDIR, "exp_d_stability.png")
    fig.savefig(p)
    plt.close(fig)
    print(f"  PNG: {p}")
    save_csv("exp_d_cf.csv", ["Cf", "размах V(DA1), В", "t_уст(2%), мс", "характер процесса"], rows)
    return {"p2p_cases": p2p_list, "cf_rows": rows}


# ---------------------------------------------------------------- main
def main():
    print(f"Базовый netlist : {BASE_NETLIST}")
    print(f"Каталог выхода : {OUTDIR}")
    print(f"Симулятор      : {NGspiceSimulator.spice_exe}")
    res = {}
    res["a"] = experiment_a()
    res["b"] = experiment_b()
    res["c"] = experiment_c()
    res["d"] = experiment_d()
    print("\n=== СВОДКА ===")
    print(f"а) I(U) линейна, наклон {res['a']['slope_mA_per_V']:.3f} мА/В = 1/Rct; "
          f"погрешность управления {res['a']['err_uV']:.1f} мкВ")
    print(f"б) всплеск зарядки Cdl {res['b']['spike_mA']:.1f} мА, установление (±2%) за {res['b']['tau_ms']:.2f} мс (Rs·Cdl = 2 мс)")
    print("в) с ростом Rs растёт время установления фронта (см. exp_c_rs.csv)")
    print("г) при больших Rs и Cdl контур колеблется; в диапазоне 10пФ–1нФ из "
          "методички колебания не устраняются, рабочее значение Cf ~ 0.4–2 мкФ")
    with open(os.path.join(OUTDIR, "results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(f"  JSON: {os.path.join(OUTDIR, 'results.json')}")
    return res


if __name__ == "__main__":
    main()

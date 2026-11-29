#!/usr/bin/env python3
"""
summarize.py                      -> le results/ e gera resumo.csv, tabelas.md, curva_estresse.csv e figura_estresse.png
summarize.py check JTL RAMP PREV  -> imprime "vazao erro% parar(0/1)" (uso interno do run_tests.sh)
Carga: so conta o periodo apos a subida. Estresse (ramp): uma unica execucao por API, com
usuarios subindo de forma continua; a vazao e medida em janelas de 15 s contra os usuarios ativos.
"""
import csv, glob, os, re, sys
from collections import defaultdict
from statistics import mean, median

RES = "results"
RAMP = {"load": 30}
W = 15000  # janela do estresse, em ms

def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))]

def window(jtl, ramp):
    rows = list(csv.DictReader(open(jtl, newline="")))
    if not rows:
        return [], 0, 0
    t0 = min(int(r["timeStamp"]) for r in rows) + ramp * 1000
    rows = [r for r in rows if int(r["timeStamp"]) >= t0]
    if not rows:
        return [], 0, 0
    t1 = max(int(r["timeStamp"]) + int(r["elapsed"]) for r in rows)
    return rows, t0, t1

def basic(rows, t0, t1):
    n = len(rows)
    errs = sum(r["success"] != "true" for r in rows)
    el = [int(r["elapsed"]) for r in rows]
    return n, mean(el), pct(el, .95), n / ((t1 - t0) / 1000), 100 * errs / n

def to_mib(s):
    m = re.match(r"([\d.]+)\s*([A-Za-z]+)", s.strip())
    v, u = float(m.group(1)), m.group(2).lower()
    return v * {"b": 1/1048576, "kb": 1/1024, "kib": 1/1024, "mb": 1, "mib": 1, "gb": 1024, "gib": 1024}[u]

def group(name):  # users-benchmark-node-api-1 -> node-api
    m = re.match(r"users-benchmark-(.+)-\d+$", name)
    return m.group(1) if m else name

def stats(path, grp, t0, t1):
    """CPU% e memoria MiB medios POR CONTEINER do grupo, entre t0 e t1 (ms)."""
    cpu, mem = defaultdict(list), defaultdict(list)
    if not os.path.exists(path):
        return 0.0, 0.0
    for r in csv.DictReader(open(path)):
        if group(r["name"]) != grp:
            continue
        ts = int(r["ts"]) * 1000
        if not (t0 <= ts <= t1):
            continue
        cpu[r["ts"]].append(float(r["cpu"].strip("%")))
        mem[r["ts"]].append(to_mib(r["mem"].split("/")[0]))
    if not cpu:
        return 0.0, 0.0
    return mean(mean(v) for v in cpu.values()), mean(mean(v) for v in mem.values())

if len(sys.argv) > 1 and sys.argv[1] == "check":
    jtl, ramp, prev = sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
    rows, t0, t1 = window(jtl, ramp)
    if not rows:
        print("0 100 1"); sys.exit()
    _, _, _, rps, err = basic(rows, t0, t1)
    print(f"{rps:.1f} {err:.2f} {1 if (err > 5 or (prev and rps < prev * 0.9)) else 0}")
    sys.exit()

ORDER = {"node": 0, "go": 1, "python": 2}
NAMES = {"node": "Node.js", "go": "Go", "python": "Python"}

# ---------- carga ----------
runs = defaultdict(list)
for jtl in sorted(glob.glob(f"{RES}/*_load_*.jtl")):
    m = re.match(r"(\w+)_load_r(\d+)_u(\d+)_n(\d+)\.jtl$", os.path.basename(jtl))
    if not m:
        continue
    api, rep, users, _ = m.groups()
    rows, t0, t1 = window(jtl, RAMP["load"])
    if not rows:
        continue
    n, avg, p95, rps, err = basic(rows, t0, t1)
    st = jtl[:-4] + "_stats.csv"
    cpu, mem = stats(st, f"{api}-api", t0, t1)
    cpu_pg, _ = stats(st, "postgres", t0, t1)
    runs[(api, int(rep), int(users))].append([n, avg, p95, rps, err, cpu, mem, cpu_pg])

summary = [[a, "load", r, u, len(v)] + [median(c) for c in zip(*v)] for (a, r, u), v in runs.items()]
summary.sort(key=lambda r: (ORDER.get(r[0], 9), r[2], r[3]))
head = ["api", "modo", "replicas", "usuarios", "repeticoes", "requisicoes", "media_ms", "p95_ms",
        "req_s", "erros_pct", "cpu_api_pct", "mem_api_mib", "cpu_pg_pct"]
with open(f"{RES}/resumo.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(head)
    for r in summary:
        w.writerow([round(x, 2) if isinstance(x, float) else x for x in r])

md = ["## Tabela 1 - Carga (100 usuarios, 3 replicas)\n",
      "| API | Media (ms) | p95 (ms) | req/s | Erros (%) | CPU (%) | Mem (MiB) | CPU PG (%) |", "|---|---|---|---|---|---|---|---|"]
for r in summary:
    md.append(f"| {NAMES[r[0]]} | {r[6]:.1f} | {r[7]:.1f} | {r[8]:.1f} | {r[9]:.2f} | {r[10]:.1f} | {r[11]:.1f} | {r[12]:.1f} |")

# ---------- estresse (uma execucao com usuarios subindo) ----------
curves = {}
md += ["\n## Tabela 2 - Estresse: pico de vazao e saturacao (usuarios subindo de 0 a 800)\n",
       "| API | Pico (req/s) | Usuarios no pico | CPU API (%) | CPU PG (%) | Erro > 1% a partir de (usuarios) |", "|---|---|---|---|---|---|"]
curve_rows = []
for jtl in sorted(glob.glob(f"{RES}/*_ramp_*.jtl"), key=lambda p: ORDER.get(os.path.basename(p).split("_")[0], 9)):
    m = re.match(r"(\w+)_ramp_r(\d+)_u(\d+)_n(\d+)\.jtl$", os.path.basename(jtl))
    if not m:
        continue
    api = m.group(1)
    rows = list(csv.DictReader(open(jtl, newline="")))
    if not rows:
        continue
    t0 = min(int(r["timeStamp"]) for r in rows)
    buckets = defaultdict(list)
    for r in rows:
        buckets[(int(r["timeStamp"]) - t0) // W].append(r)
    last = max(buckets)
    series = []  # (inicio_ms, usuarios, req/s, p95, erro%)
    for k in sorted(buckets):
        if k == last:
            continue  # janela incompleta
        b = buckets[k]
        el = [int(r["elapsed"]) for r in b]
        series.append((t0 + k * W, mean(int(r["allThreads"]) for r in b), len(b) / (W / 1000),
                       pct(el, .95), 100 * sum(r["success"] != "true" for r in b) / len(b)))
    sm = [mean(s[2] for s in series[max(0, i - 1):i + 2]) for i in range(len(series))]  # media movel de 3 janelas
    ip = max(range(len(sm)), key=lambda i: sm[i])
    seg = series[max(0, ip - 1):ip + 2]
    st = jtl[:-4] + "_stats.csv"
    cpu, _ = stats(st, f"{api}-api", seg[0][0], seg[-1][0] + W)
    cpu_pg, _ = stats(st, "postgres", seg[0][0], seg[-1][0] + W)
    e1 = next((int(s[1]) for s in series if s[4] > 1), None)
    md.append(f"| {NAMES[api]} | {sm[ip]:.1f} | {series[ip][1]:.0f} | {cpu:.1f} | {cpu_pg:.1f} | {e1 if e1 else '-'} |")
    curves[api] = (series, sm)
    for s, v in zip(series, sm):
        curve_rows.append([api, round(s[1]), round(s[2], 1), round(v, 1), round(s[3]), round(s[4], 2)])

with open(f"{RES}/curva_estresse.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["api", "usuarios", "req_s", "req_s_suavizado", "p95_ms", "erros_pct"]); w.writerows(curve_rows)
open(f"{RES}/tabelas.md", "w", encoding="utf-8").write("\n".join(md) + "\n")
print("\n".join(md))

try:
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    color = {"node": "tab:green", "go": "tab:blue", "python": "tab:orange"}
    for api, (series, sm) in curves.items():
        x = [s[1] for s in series]
        ax[0].plot(x, sm, color=color[api], label=NAMES[api])
        ax[1].plot(x, [s[3] for s in series], color=color[api], label=NAMES[api])
    for a, t in zip(ax, ["Vazao (req/s)", "Latencia p95 (ms)"]):
        a.set_xlabel("Usuarios simultaneos"); a.set_ylabel(t); a.grid(alpha=.3)
    if curves:
        ax[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(f"{RES}/figura_estresse.png", dpi=200); fig.savefig(f"{RES}/figura_estresse.pdf")
    print(f"\nFigura: {RES}/figura_estresse.png")
except ImportError:
    print("\n(matplotlib nao instalado: `pip install matplotlib` e depois `python summarize.py`)")

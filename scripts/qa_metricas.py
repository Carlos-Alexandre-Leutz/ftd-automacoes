#!/usr/bin/env python3
"""Métricas de consumo dos testes do QA (lê runs/qa/runs/*/copilot-N.txt, a saída stream-json do Claude).

Uso: python3 scripts/qa_metricas.py [--depois AAAA-MM-DD HH:MM] [--min-chamadas 10]
Cada linha é um turno do Claude (um teste ou um refazer). "Depois" = arquivo gravado depois da hora das correções de consumo (padrão: 2026-12-17 11:23).
"""
import argparse, datetime, glob, json, os, sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runs", "qa", "runs")


def medir(caminho):
    vistos, ctx, saida, reads, ferramentas, res = set(), [], 0, 0, 0, None
    for linha in open(caminho, errors="ignore"):
        try:
            j = json.loads(linha)
        except ValueError:
            continue
        if j.get("type") == "assistant":
            m = j["message"]
            if m["id"] not in vistos:
                vistos.add(m["id"])
                u = m.get("usage", {})
                ctx.append(u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0))
                saida += u.get("output_tokens", 0)
            for b in m["content"]:
                if b.get("type") == "tool_use":
                    ferramentas += 1
                    reads += b["name"] == "Read"
        elif j.get("type") == "result":
            res = j
    if not ctx:
        return None
    return {"chamadas": len(ctx), "ctx_total": sum(ctx), "ctx_medio": sum(ctx) // len(ctx), "ctx_max": max(ctx), "saida": saida, "reads": reads,
            "custo": (res or {}).get("total_cost_usd"), "seg": round((res or {}).get("duration_ms", 0) / 1000) or None, "completo": bool(res)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--depois", nargs=2, default=["2026-12-17", "11:23"])
    ap.add_argument("--min-chamadas", type=int, default=10)
    a = ap.parse_args()
    corte = datetime.datetime.strptime(" ".join(a.depois), "%Y-%m-%d %H:%M").timestamp()
    linhas = []
    for f in sorted(glob.glob(os.path.join(RAIZ, "*", "copilot-*.txt")), key=os.path.getmtime):
        m = medir(f)
        if m and m["chamadas"] >= a.min_chamadas:
            m["id"] = "%s/%s" % (os.path.basename(os.path.dirname(f)), os.path.basename(f)[8:-4])
            m["depois"] = os.path.getmtime(f) >= corte
            linhas.append(m)
    if not linhas:
        print("Nenhum teste com %d chamadas ou mais." % a.min_chamadas)
        return
    print("%-24s %5s %9s %9s %8s %6s %7s %6s  %s" % ("execução/turno", "chams", "ctx total", "ctx médio", "ctx máx", "Reads", "custo$", "seg", ""))
    for m in linhas:
        print("%-24s %5d %8.2fM %8.1fk %7.1fk %6d %7s %6s  %s" % (m["id"], m["chamadas"], m["ctx_total"] / 1e6, m["ctx_medio"] / 1e3, m["ctx_max"] / 1e3, m["reads"],
              "%.2f" % m["custo"] if m["custo"] is not None else "-", m["seg"] or "-", ("DEPOIS" if m["depois"] else "antes") + ("" if m["completo"] else " (cortado)")))
    for nome, g in (("ANTES", [m for m in linhas if not m["depois"]]), ("DEPOIS", [m for m in linhas if m["depois"]])):
        if g:
            n = len(g)
            print("\n%s (%d testes): média %.2fM tokens de contexto, %.0f chamadas, contexto médio %.1fk, máx %.1fk, %.1f Reads de imagem por teste"
                  % (nome, n, sum(m["ctx_total"] for m in g) / n / 1e6, sum(m["chamadas"] for m in g) / n, sum(m["ctx_medio"] for m in g) / n / 1e3,
                     max(m["ctx_max"] for m in g) / 1e3, sum(m["reads"] for m in g) / n))
    if not any(m["depois"] for m in linhas):
        print("\nAinda não há teste real depois das correções. Rode a PBI e execute este script de novo.")


main()

#!/usr/bin/env python3
"""FTD automações QA dentro do painel: o MESMO código de ../qa (api.py, engine.py...), sem cópia.

Aqui só muda de onde vêm as credenciais: o token do Azure (AZDO_PAT) e o link do ambiente de QA (QA_ENV_URL) cadastrados em
Configurações, e o motor de IA é sempre o Claude Code (conta da pessoa). Dados em runs/qa/ (fora do git). O agente avulso
(qa/server.py, usado por quem não tem o painel) roda o mesmo código com a configuração própria. Mexeu em qa/? Vale para os dois."""
import os
import sys

import azdo

HERE = os.path.dirname(os.path.abspath(__file__))
QA = os.path.join(HERE, "..", "qa")
if QA not in sys.path:
    sys.path.append(QA)  # depois do painel: os módulos do painel têm prioridade
import api  # noqa: E402
import store  # noqa: E402


def _fonte():
    e = azdo.ENV
    # dentro do painel o QA usa sonnet com esforço baixo (como o resto do painel), configurável em Configurações; o agente avulso não fixa nada
    return {"azure_pat": e.get("AZDO_PAT", ""), "motor": "claude", "env_url": e.get("QA_ENV_URL", ""),
            "modelo": e.get("QA_MODEL") or "sonnet", "esforco": e.get("QA_EFFORT") or "low"}


store.usar_painel(os.path.join(HERE, "..", "runs", "qa"), _fonte)
api.engine.recuperar()  # teste que ficou rodando antes do reinício não fica preso na tela


def pagina():
    """A tela do QA (a mesma do agente avulso), marcada como painel e com o menu do painel."""
    with open(os.path.join(QA, "index.html"), encoding="utf-8") as f:
        h = f.read()
    h = h.replace("<script>", "<script>window.QA_PAINEL = 1;</script>\n<script>", 1).replace("</body>", '<script src="nav.js"></script>\n</body>', 1)
    return h.encode()


def get(path):
    p = path.split("?")[0][len("/api/qa"):]  # /api/qa/runs -> /runs
    return api.get("/shot" + p[5:] if p.startswith("/shot/") else "/api" + p)


def post(path, data):
    return api.post("/api" + path.split("?")[0][len("/api/qa"):], data)

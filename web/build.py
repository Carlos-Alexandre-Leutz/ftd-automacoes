#!/usr/bin/env python3
"""Monta o site (_site/) com as MESMAS telas do painel local (scripts/*.html) mais web/shim.js.

Uso: python3 web/build.py [pasta-de-saida]   (o workflow .github/workflows/pages.yml roda isto a cada push)
Telas: home -> index, dashboard -> prs. Configurações não vão para o site (têm segredos).
"""
import os
import shutil
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(AQUI, "..", "scripts")
SAIDA = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(AQUI, "..", "_site"))
VER = str(int(time.time()))  # o Pages deixa o navegador guardar os arquivos por 10 min: a versão na URL faz o celular pegar a nova na hora
HEAD = '<head>\n<link rel="manifest" href="manifest.webmanifest">\n<link rel="apple-touch-icon" href="icon.png">\n<script src="shim.js?v=' + VER + '"></script>'
TELAS = {"home.html": "index.html", "dashboard.html": "prs.html", "bugs.html": "bugs.html", "chat.html": "chat.html", "tarefas.html": "tarefas.html", "reunioes.html": "reunioes.html"}

shutil.rmtree(SAIDA, ignore_errors=True)
os.makedirs(SAIDA)
for origem, destino in TELAS.items():
    html = open(os.path.join(SCRIPTS, origem), encoding="utf-8").read()
    assert "<head>" in html, origem
    open(os.path.join(SAIDA, destino), "w", encoding="utf-8").write(html.replace("<head>", HEAD, 1).replace('src="nav.js"', f'src="nav.js?v={VER}"'))
# QA no tablet: a mesma tela do QA (qa/index.html) como painel. Nome qa-painel porque /qa/ do site é o instalador do agente avulso.
qa = open(os.path.join(AQUI, "..", "qa", "index.html"), encoding="utf-8").read()
assert "<head>" in qa and "<script>" in qa
qa = qa.replace("<head>", HEAD, 1).replace("<script>", "<script>window.QA_PAINEL = 1;</script>\n<script>", 1).replace("</body>", '<script src="nav.js?v=' + VER + '"></script>\n</body>', 1)
open(os.path.join(SAIDA, "qa-painel.html"), "w", encoding="utf-8").write(qa)
for arq in (os.path.join(SCRIPTS, "nav.js"), os.path.join(AQUI, "shim.js"), os.path.join(AQUI, "firebase-config.js"), os.path.join(AQUI, "sw.js"), os.path.join(AQUI, "manifest.webmanifest"), os.path.join(AQUI, "icon.png")):
    shutil.copy(arq, SAIDA)
open(os.path.join(SAIDA, ".nojekyll"), "w").close()
print("site em", SAIDA, sorted(os.listdir(SAIDA)))

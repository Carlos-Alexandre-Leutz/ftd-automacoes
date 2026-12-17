"""Cliente mínimo do Azure DevOps para o FTD automações QA (só biblioteca padrão).

Cada usuário usa o próprio token (PAT): Work Items (Read & write) e, para registrar no Test Plan, Test Management (Read & write)."""
import base64
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request

LINK = re.compile(r"https?://(?:dev\.azure\.com/([^/]+)|([^./]+)\.visualstudio\.com)/([^/]+)/(?:[^/]+/)*?_workitems/edit/(\d+)", re.I)
# Taskboard, backlog e quadros abrem o item por ?workitem=ID (ou &workitem=ID)
LINK_QUADRO = re.compile(r"https?://(?:dev\.azure\.com/([^/]+)|([^./]+)\.visualstudio\.com)/([^/?#]+)/[^?#]*\?(?:[^#]*&)?(?:workitem|workItemId)=(\d+)", re.I)


def parse_link(url):
    """Link do item (PBI, Bug...) -> (org, projeto, id). Aceita _workitems/edit/ID e links de quadro com ?workitem=ID."""
    u = urllib.parse.unquote(url or "")
    m = LINK.search(u) or LINK_QUADRO.search(u)
    if not m:
        raise ValueError("Link do item não reconhecido. Use algo como https://dev.azure.com/org/projeto/_workitems/edit/123")
    return m.group(1) or m.group(2), m.group(3), int(m.group(4))


def _req(pat, method, url, body=None, ctype="application/json", timeout=60):
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Authorization", "Basic " + base64.b64encode((":" + pat).encode()).decode())
    r.add_header("Accept", "application/json")
    if data is not None:
        r.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as f:
            return json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError("Azure respondeu %s: %s" % (e.code, e.read()[:300].decode("utf-8", "replace")))


def text(s):
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", s or "")
    return re.sub(r"\n{3,}", "\n\n", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def rotulo(tipo):
    """Tipo do item no Azure -> rótulo curto da tela: Bug, PBI ou o próprio tipo (Task, Feature...)."""
    t = (tipo or "").lower()
    return "Bug" if "bug" in t else "PBI" if "product backlog" in t or "pbi" in t else (tipo or "Item")


def pbi(pat, org, project, wid):
    base = "https://dev.azure.com/%s/%s/_apis/wit" % (urllib.parse.quote(org), urllib.parse.quote(project))
    it = _req(pat, "GET", "%s/workitems/%d?$expand=relations&api-version=7.1" % (base, wid))
    f = it.get("fields", {})
    comments = _req(pat, "GET", "%s/workItems/%d/comments?api-version=7.0-preview.3" % (base, wid)).get("comments", [])
    return {
        "id": wid, "tipo": f.get("System.WorkItemType", ""), "rotulo": rotulo(f.get("System.WorkItemType", "")), "titulo": f.get("System.Title", ""),
        "estado": f.get("System.State", ""), "descricao": text(f.get("System.Description")),
        "criterios": text(f.get("Microsoft.VSTS.Common.AcceptanceCriteria")),
        "repro": text(f.get("Microsoft.VSTS.TCM.ReproSteps")),
        "comentarios": [text(c.get("text")) for c in comments[-8:]],
        "testados_por": [int(r["url"].rsplit("/", 1)[1]) for r in it.get("relations") or [] if r.get("rel") == "Microsoft.VSTS.Common.TestedBy-Forward"],
        "area": f.get("System.AreaPath", ""), "iteracao": f.get("System.IterationPath", ""),
        "url": "https://dev.azure.com/%s/_apis/wit/workItems/%d" % (urllib.parse.quote(org), wid),
    }


def attach(pat, org, project, nome, dados):
    url = "https://dev.azure.com/%s/%s/_apis/wit/attachments?fileName=%s&api-version=7.1" % (
        urllib.parse.quote(org), urllib.parse.quote(project), urllib.parse.quote(nome))
    return _req(pat, "POST", url, dados, "application/octet-stream")["url"]


def create_bug(pat, org, project, titulo, corpo_html, area, iteracao, origem_url):
    """Cria um Bug (campo de passos = o corpo) ligado ao item testado por "Relacionado". Devolve o item criado."""
    url = "https://dev.azure.com/%s/%s/_apis/wit/workitems/$Bug?api-version=7.1" % (urllib.parse.quote(org), urllib.parse.quote(project))
    ops = [{"op": "add", "path": "/fields/System.Title", "value": titulo},
           {"op": "add", "path": "/fields/Microsoft.VSTS.TCM.ReproSteps", "value": corpo_html}]
    for campo, valor in (("System.AreaPath", area), ("System.IterationPath", iteracao)):
        if valor:
            ops.append({"op": "add", "path": "/fields/" + campo, "value": valor})
    ops.append({"op": "add", "path": "/relations/-", "value": {"rel": "System.LinkTypes.Related", "url": origem_url, "attributes": {"comment": "Encontrado no teste do FTD automações QA"}}})
    return _req(pat, "POST", url, ops, "application/json-patch+json")


def comment(pat, org, project, wid, html_text):
    url = "https://dev.azure.com/%s/%s/_apis/wit/workItems/%d/comments?api-version=7.0-preview.3" % (
        urllib.parse.quote(org), urllib.parse.quote(project), wid)
    return _req(pat, "POST", url, {"text": html_text})



def _passos_do_caso(xml):
    """Campo de passos do Test Case (XML) -> texto "1. ação → esperado"."""
    out = []
    for i, st in enumerate(re.findall(r"<step\b.*?</step>", xml or "", re.S), 1):
        ps = [text(html.unescape(x)) for x in re.findall(r"<parameterizedString[^>]*>(.*?)</parameterizedString>", st, re.S)]
        ps = [" ".join(x.split()) for x in ps if x.strip()]
        if ps:
            out.append("%d. %s" % (i, ps[0]) + (" → " + ps[1] if len(ps) > 1 else ""))
    return " ".join(out)


def casos_ligados(pat, org, project, ids):
    """Test Cases ligados ao item por "Tested By" -> [{tc, titulo, passos}]."""
    if not ids:
        return []
    base = "https://dev.azure.com/%s/%s/_apis/wit" % (urllib.parse.quote(org), urllib.parse.quote(project))
    r = _req(pat, "GET", "%s/workitems?ids=%s&fields=System.Title,Microsoft.VSTS.TCM.Steps,System.WorkItemType&api-version=7.1" % (base, ",".join(map(str, ids))))
    return [{"tc": w["id"], "titulo": w["fields"].get("System.Title", ""), "passos": _passos_do_caso(w["fields"].get("Microsoft.VSTS.TCM.Steps"))}
            for w in r.get("value", []) if w["fields"].get("System.WorkItemType") == "Test Case"]


def pontos_de_teste(pat, org, project, tcs):
    """Test Plan: para cada Test Case, o ponto (plano + suíte + ponto de teste). Usa o plano que cobre mais casos. Precisa do escopo Test Management."""
    base = "https://dev.azure.com/%s/%s/_apis/testplan" % (urllib.parse.quote(org), urllib.parse.quote(project))
    cand = {}
    for tc in tcs:
        for su in _req(pat, "GET", "%s/suites?testCaseId=%d&api-version=7.1" % (base, tc)).get("value", []):
            cand.setdefault(tc, []).append({"plano": su["plan"]["id"], "plano_nome": su["plan"].get("name", ""), "suite": su["id"], "suite_nome": su.get("name", "")})
    conta = {}
    for c in cand.values():
        for x in {y["plano"] for y in c}:
            conta[x] = conta.get(x, 0) + 1
    if not conta:
        return {}
    plano = max(conta, key=lambda k: (conta[k], k))
    out = {}
    for tc, c in cand.items():
        for x in (y for y in c if y["plano"] == plano):
            pts = _req(pat, "GET", "%s/Plans/%d/Suites/%d/TestPoint?testCaseId=%d&api-version=7.1" % (base, plano, x["suite"], tc)).get("value", [])
            if pts:
                out[tc] = dict(x, ponto=pts[0]["id"])
                break
    return out


def registrar_execucao(pat, org, project, nome, pontos, resultados):
    """Cria a execução (run) no Test Plan e grava, por Test Case: resultado (Passed/Failed), comentário e prints.
    pontos: {tc: ponto} · resultados: {tc: {"resultado": "Passed|Failed", "comentario": str, "prints": [(nome, bytes)]}}. Devolve o id da execução."""
    base = "https://dev.azure.com/%s/%s/_apis/test" % (urllib.parse.quote(org), urllib.parse.quote(project))
    plano = next(iter(pontos.values()))["plano"]
    run = _req(pat, "POST", base + "/runs?api-version=7.1", {"name": nome, "plan": {"id": str(plano)}, "automated": False,
                                                              "pointIds": [p["ponto"] for p in pontos.values()], "state": "InProgress"})
    rid = run["id"]
    res = _req(pat, "GET", "%s/Runs/%d/results?api-version=7.1" % (base, rid)).get("value", [])
    por_ponto = {str((r.get("testPoint") or {}).get("id")): r["id"] for r in res}
    por_caso = {str((r.get("testCase") or {}).get("id")): r["id"] for r in res}
    corpo = []
    for tc, r in resultados.items():
        rr = por_ponto.get(str(pontos[tc]["ponto"])) or por_caso.get(str(tc))
        if rr:
            corpo.append({"id": rr, "outcome": r["resultado"], "state": "Completed", "comment": r["comentario"][:1000]})
            r["_rid"] = rr
    if corpo:
        _req(pat, "PATCH", "%s/Runs/%d/results?api-version=7.1" % (base, rid), corpo)
    for r in resultados.values():
        for nome_arq, dados in r.get("prints", []) if r.get("_rid") else []:
            _req(pat, "POST", "%s/Runs/%d/Results/%d/attachments?api-version=7.1" % (base, rid, r["_rid"]),
                 {"stream": base64.b64encode(dados).decode(), "fileName": nome_arq, "comment": "Evidência do FTD automações QA", "attachmentType": "GeneralAttachment"})
    _req(pat, "PATCH", "%s/runs/%d?api-version=7.1" % (base, rid), {"state": "Completed"})
    return rid


def create_test_case(pat, org, project, titulo, passos, esperado, area, iteracao, origem_url):
    """Cria um Test Case (um passo: ação = como testar, esperado = o título) ligado ao item por "Tested By". Precisa ser colocado numa suíte do Test Plan para ter resultado."""
    esc = html.escape
    steps = ('<steps id="0" last="1"><step id="1" type="ValidateStep"><parameterizedString isformatted="true">%s</parameterizedString>'
             '<parameterizedString isformatted="true">%s</parameterizedString><description/></step></steps>') % (esc("<p>%s</p>" % esc(passos or titulo)), esc("<p>%s</p>" % esc(esperado or titulo)))
    url = "https://dev.azure.com/%s/%s/_apis/wit/workitems/$Test%%20Case?api-version=7.1" % (urllib.parse.quote(org), urllib.parse.quote(project))
    ops = [{"op": "add", "path": "/fields/System.Title", "value": titulo}, {"op": "add", "path": "/fields/Microsoft.VSTS.TCM.Steps", "value": steps}]
    for campo, valor in (("System.AreaPath", area), ("System.IterationPath", iteracao)):
        if valor:
            ops.append({"op": "add", "path": "/fields/" + campo, "value": valor})
    ops.append({"op": "add", "path": "/relations/-", "value": {"rel": "Microsoft.VSTS.Common.TestedBy-Reverse", "url": origem_url, "attributes": {"comment": "Criado pelo FTD automações QA"}}})
    return _req(pat, "POST", url, ops, "application/json-patch+json")

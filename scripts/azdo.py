#!/usr/bin/env python3
"""Cliente mínimo (somente leitura) do Azure DevOps para o review de PRs.

Uso:
  azdo.py prs                 lista PRs ativos em que você é revisor e ainda sem seu voto
  azdo.py pr <id>             detalhes do PR + PBIs vinculados (título, descrição, critérios)

Lê AZDO_PAT, AZDO_ORG, AZDO_PROJECT, AZDO_REPO de ~/.config/ftd-automacoes/.env.
"""
import base64
import html
from html.parser import HTMLParser
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import socket

_boa = {}  # host -> último endereço que respondeu


def _conectar(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, **_):
    """Como socket.create_connection, mas com 4 s por endereço e lembrando o que funcionou.
    O Azure resolve vários IPs e um deles às vezes não responde: o padrão esperava 30 s nele a cada requisição."""
    host, port = address
    try:
        todos = [(r[0], r[1], r[2], r[4]) for r in socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)]
    except socket.gaierror:
        raise
    if _boa.get(host) in [t[3] for t in todos]:
        todos.sort(key=lambda t: t[3] != _boa[host])
    erro = None
    for af, tp, proto, sa in todos:
        s = socket.socket(af, tp, proto)
        try:
            s.settimeout(4 if timeout is socket._GLOBAL_DEFAULT_TIMEOUT else min(timeout, 4))
            if source_address:
                s.bind(source_address)
            s.connect(sa)
            s.settimeout(None if timeout is socket._GLOBAL_DEFAULT_TIMEOUT else timeout)
            _boa[host] = sa
            return s
        except OSError as e:
            erro = erro or e
            s.close()
    raise erro or OSError("sem endereço para " + host)


socket.create_connection = _conectar

CONF = os.path.expanduser("~/.config/ftd-automacoes/.env")


def load_env():
    """Lê o arquivo de configuração (e AZDO_* do ambiente). Não derruba nada se faltar algo: a aba Configurações mostra o que falta."""
    env = {}
    if os.path.exists(CONF):
        for line in open(CONF, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    env.update({k: v for k, v in os.environ.items() if k.startswith("AZDO_")})
    return env


ENV = load_env()
BASE = ""
AUTH = ""


def reload():
    """Relê a configuração sem reiniciar (usado pela aba Configurações)."""
    global BASE, AUTH
    new = load_env()
    ENV.clear()
    ENV.update(new)
    BASE = f"https://dev.azure.com/{ENV.get('AZDO_ORG', '')}"
    AUTH = "Basic " + base64.b64encode(f":{ENV.get('AZDO_PAT', '')}".encode()).decode()


def minutes(key, default):
    """Minutos configurados em Configurações > Avisos (lidos do arquivo na hora: vale sem reiniciar). Mínimo 1."""
    try:
        return max(1.0, float(load_env().get(key) or default))
    except ValueError:
        return float(default)


def configured():
    return all(ENV.get(k) for k in ("AZDO_PAT", "AZDO_ORG", "AZDO_PROJECT", "AZDO_REPO"))


def work_project():
    return ENV.get("AZDO_WORK_PROJECT") or "FTD"


reload()


def get(url, params=None):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": AUTH})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def pr_link(pr_id):
    return f"{BASE}/{ENV['AZDO_PROJECT']}/_git/{ENV['AZDO_REPO']}/pullrequest/{pr_id}"


def approve(pr_id):
    """Voto 'Aprovado' (10) do usuário do token. Exige PAT com Code (Read & write)."""
    uid = me()
    req = urllib.request.Request(f"{repo_url()}/pullrequests/{pr_id}/reviewers/{uid}?api-version=7.1",
                                 data=json.dumps({"vote": 10}).encode(), method="PUT",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def request_changes(pr_id):
    """Voto 'Aguardando o autor' (-5), o 'solicitar alterações' do Azure. Exige PAT com Code (Read & write)."""
    uid = me()
    req = urllib.request.Request(f"{repo_url()}/pullrequests/{pr_id}/reviewers/{uid}?api-version=7.1",
                                 data=json.dumps({"vote": -5}).encode(), method="PUT",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def comment(pr_id, text):
    """Abre uma conversa (thread) no PR com o seu usuário. Exige PAT com Pull Request Threads (Read & write)."""
    req = urllib.request.Request(f"{repo_url()}/pullrequests/{pr_id}/threads?api-version=7.1",
                                 data=json.dumps({"comments": [{"parentCommentId": 0, "content": text, "commentType": 1}],
                                                  "status": 1}).encode(), method="POST",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def my_vote(pr_id):
    uid = me()
    pr = get(f"{repo_url()}/pullrequests/{pr_id}", {"api-version": "7.1"})
    mine = next((r for r in pr.get("reviewers", []) if r["id"] == uid), {})
    return pr["status"], mine.get("vote", 0), pr["lastMergeSourceCommit"]["commitId"]


def repo_url():
    return f"{BASE}/{ENV['AZDO_PROJECT']}/_apis/git/repositories/{ENV['AZDO_REPO']}"


def me():
    return get(f"{BASE}/_apis/connectionData", {"api-version": "7.1-preview"})["authenticatedUser"]["id"]


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def pending_prs():
    uid = me()
    data = get(f"{repo_url()}/pullrequests", {
        "searchCriteria.status": "active",
        "searchCriteria.reviewerId": uid,
        "api-version": "7.1",
    })
    out = []
    for pr in data["value"]:
        mine = next((r for r in pr.get("reviewers", []) if r["id"] == uid), {})
        if pr.get("isDraft") or mine.get("vote", 0) != 0 or pr["createdBy"]["id"] == uid:
            continue  # rascunho, já votei ou é PR meu
        out.append({
            "id": pr["pullRequestId"],
            "title": pr["title"],
            "author": pr["createdBy"]["displayName"],
            "authorIsMe": pr["createdBy"]["id"] == uid,
            "branch": pr["sourceRefName"].removeprefix("refs/heads/"),
            "target": pr["targetRefName"].removeprefix("refs/heads/"),
        })
    return out


def work_items(ids):
    """Tarefas/PBIs/bugs (por número) com descrição, critérios, passos e relações: o que o review precisa ler."""
    items = []
    for wid in sorted(ids):
        w = get(f"{BASE}/_apis/wit/workitems/{wid}", {"$expand": "all", "api-version": "7.1"})
        f = w["fields"]
        rel = {"parent": [], "children": [], "attachments": []}
        for r in w.get("relations") or []:
            tail = r["url"].rsplit("/", 1)[-1]
            if r["rel"] == "System.LinkTypes.Hierarchy-Reverse":
                rel["parent"].append(int(tail))
            elif r["rel"] == "System.LinkTypes.Hierarchy-Forward":
                rel["children"].append(int(tail))
            elif r["rel"] == "AttachedFile":
                rel["attachments"].append((r.get("attributes") or {}).get("name", tail))
        items.append({
            "relations": rel,
            "id": wid,
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "description": strip_html(f.get("System.Description")),
            "acceptance": strip_html(f.get("Microsoft.VSTS.Common.AcceptanceCriteria")),
            "repro": strip_html(f.get("Microsoft.VSTS.TCM.ReproSteps")),
        })
    return items


def pr_detail(pr_id):
    pr = get(f"{repo_url()}/pullrequests/{pr_id}", {"api-version": "7.1"})
    links = get(f"{repo_url()}/pullrequests/{pr_id}/workitems", {"api-version": "7.1"})["value"]
    ids = {int(w["id"]) for w in links}
    # também aceita links de PBI escritos na descrição (…/_workitems/edit/123)
    ids |= {int(m) for m in re.findall(r"_workitems/edit/(\d+)", pr.get("description") or "")}
    items = work_items(ids)
    threads = get(f"{repo_url()}/pullrequests/{pr_id}/threads", {"api-version": "7.1"})["value"]
    comments = [{"author": c["author"]["displayName"], "text": html.unescape(c["content"]),
                 "file": (t.get("threadContext") or {}).get("filePath")}
                for t in threads for c in t.get("comments", []) if c.get("commentType") != "system"]
    return {
        "source": pr["lastMergeSourceCommit"]["commitId"],
        "targetCommit": pr["lastMergeTargetCommit"]["commitId"],
        "comments": comments,
        "id": pr["pullRequestId"],
        "title": pr["title"],
        "description": pr.get("description"),
        "branch": pr["sourceRefName"].removeprefix("refs/heads/"),
        "target": pr["targetRefName"].removeprefix("refs/heads/"),
        "workItems": items,
    }


def pr_state(pr_id):
    """OPEN, MERGED ou DECLINED (mesmos nomes do Bitbucket)."""
    st = get(f"{repo_url()}/pullrequests/{pr_id}", {"api-version": "7.1"})["status"]
    return {"active": "OPEN", "completed": "MERGED", "abandoned": "DECLINED"}.get(st, st.upper())


def create_pr(title, source, dest, description, work_item_ids=()):
    """Abre um PR (branch já enviada ao Azure) vinculado aos itens de trabalho. Exige PAT com Code (Read & write). Devolve (id, link)."""
    body = {"sourceRefName": f"refs/heads/{source}", "targetRefName": f"refs/heads/{dest}", "title": title, "description": description[:3900],
            "workItemRefs": [{"id": str(i)} for i in work_item_ids]}
    req = urllib.request.Request(f"{repo_url()}/pullrequests?api-version=7.1", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        pr = json.load(r)
    return pr["pullRequestId"], pr_link(pr["pullRequestId"])


def assigned_open():
    """Itens (bug, tarefa, PBI) abertos e atribuídos a mim, em qualquer sprint: id e tipo."""
    q = ("SELECT [System.Id] FROM workitems WHERE [System.AssignedTo] = @Me "
         "AND [System.WorkItemType] IN ('Bug','Task','Product Backlog Item','Não Planejados') "
         "AND [System.State] NOT IN ('Closed','Done','Removed','Resolved','Concluído','Removido')")
    req = urllib.request.Request(f"{BASE}/_apis/wit/wiql?api-version=7.1", data=json.dumps({"query": q}).encode(), method="POST",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return [w["id"] for w in json.load(r)["workItems"]]


_cache = {}


def cached(key, ttl, fn):
    """Guarda o resultado por `ttl` segundos (as telas e o job chamam as mesmas consultas várias vezes por minuto)."""
    import time
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


def assigned_details():
    """Meus itens abertos (bug, tarefa, não planejado) em qualquer sprint, com prioridade e severidade (cache de 1 min)."""
    def go():
        ids = assigned_open()
        if not ids:
            return []
        out = []
        fields = "System.Title,System.WorkItemType,System.State,System.TeamProject,System.ChangedDate,Microsoft.VSTS.Common.Priority,Microsoft.VSTS.Common.Severity"
        for i in range(0, len(ids), 100):
            for w in get(f"{BASE}/_apis/wit/workitems", {"ids": ",".join(map(str, ids[i:i + 100])), "api-version": "7.1", "fields": fields})["value"]:
                f = w["fields"]
                if f.get("System.WorkItemType") == "Product Backlog Item":
                    continue  # o trabalho está nas tarefas
                out.append({"id": w["id"], "title": f.get("System.Title"), "type": f.get("System.WorkItemType"), "state": f.get("System.State"),
                            "priority": f.get("Microsoft.VSTS.Common.Priority"), "severity": f.get("Microsoft.VSTS.Common.Severity"),
                            "changed": f.get("System.ChangedDate"),
                            "link": f"{BASE}/{urllib.parse.quote(f.get('System.TeamProject') or '')}/_workitems/edit/{w['id']}"})
        return out
    return cached("assigned", 60, go)


def current_sprints():
    return cached("sprints", 3600, _current_sprints)


def _current_sprints():
    """Sprints em andamento hoje, nos times de que faço parte."""
    from datetime import date
    today = date.today().isoformat()
    out = {}
    for t in get(f"{BASE}/_apis/projects/{urllib.parse.quote(work_project())}/teams", {"api-version": "7.1", "$mine": "true"})["value"]:
        try:
            r = get(f"{BASE}/{urllib.parse.quote(work_project())}/{urllib.parse.quote(t['name'])}/_apis/work/teamsettings/iterations", {"$timeframe": "current", "api-version": "7.1"})
        except Exception:  # noqa: BLE001 - time sem sprints configuradas
            continue
        for i in r["value"]:
            a = i["attributes"]
            if (a.get("startDate") or "")[:10] <= today <= (a.get("finishDate") or "")[:10]:
                out[i["path"]] = {"name": i["name"], "path": i["path"], "start": a["startDate"][:10], "finish": a["finishDate"][:10]}
    return list(out.values())


ACOMPANHAR = os.path.expanduser("~/.config/ftd-automacoes/acompanhar.json")


def acompanhar(pbi=None, ate=None):
    """PBIs fora da sprint que você está fazendo: [{"pbi": 228218, "ate": "2026-12-31"}]. Suas tarefas filhas entram em
    Minhas tarefas, no Resumo e no Horômetro até a data. Com pbi/ate, inclui (ou atualiza) e devolve a lista."""
    try:
        lista = json.load(open(ACOMPANHAR, encoding="utf-8"))
    except (OSError, ValueError):
        lista = []
    if pbi:
        lista = [x for x in lista if x.get("pbi") != int(pbi)] + [{"pbi": int(pbi), "ate": ate}]
        os.makedirs(os.path.dirname(ACOMPANHAR), exist_ok=True)
        json.dump(lista, open(ACOMPANHAR, "w", encoding="utf-8"), indent=1)
        _cache.pop("board", None)
    return lista


def sprint_board():
    return cached("board", 45, _sprint_board)


def _sprint_board():
    """Meus itens da sprint atual (tarefas e bugs; PBIs só quando não têm tarefa minha). Exige Work Items (Read)."""
    sprints = current_sprints()
    hoje = time.strftime("%Y-%m-%d")
    extras = [x["pbi"] for x in acompanhar() if not x.get("ate") or x["ate"] >= hoje]
    conds = [f"[System.IterationPath] = '{sp['path']}'" for sp in sprints] + [f"[System.Parent] = {p}" for p in extras]
    if not conds:
        return {"sprints": [], "items": []}
    wiql = lambda q: [w["id"] for w in json.load(urllib.request.urlopen(urllib.request.Request(  # noqa: E731
        f"{BASE}/_apis/wit/wiql?api-version=7.1", data=json.dumps({"query": q}).encode(), method="POST",
        headers={"Authorization": AUTH, "Content-Type": "application/json"}), timeout=30))["workItems"]]
    ids = wiql("SELECT [System.Id] FROM workitems WHERE [System.AssignedTo] = @Me AND (" + " OR ".join(conds) + ")")
    fields = "System.Id,System.Title,System.WorkItemType,System.State,System.TeamProject,System.ChangedDate,System.Parent,System.IterationPath,Microsoft.VSTS.Common.Priority,Microsoft.VSTS.Scheduling.CompletedWork,Microsoft.VSTS.Scheduling.RemainingWork"
    items = get(f"{BASE}/_apis/wit/workitems", {"ids": ",".join(map(str, ids)), "api-version": "7.1", "fields": fields})["value"] if ids else []
    parents = {w["fields"].get("System.Parent") for w in items} - {None}
    ptitle = {}
    if parents:
        for w in get(f"{BASE}/_apis/wit/workitems", {"ids": ",".join(map(str, parents)), "api-version": "7.1", "fields": "System.Title,System.WorkItemType,System.State,System.TeamProject"})["value"]:
            f = w["fields"]
            ptitle[w["id"]] = {"title": f["System.Title"], "type": f.get("System.WorkItemType"), "state": f.get("System.State"),
                               "link": f"{BASE}/{urllib.parse.quote(f.get('System.TeamProject') or '')}/_workitems/edit/{w['id']}"}
    out = []
    for w in items:
        f = w["fields"]
        kind = f.get("System.WorkItemType")
        if kind == "Product Backlog Item" and any(o["fields"].get("System.Parent") == w["id"] for o in items):
            ptitle.setdefault(w["id"], {"title": f.get("System.Title"), "type": kind, "state": f.get("System.State"),
                                        "link": f"{BASE}/{urllib.parse.quote(f.get('System.TeamProject') or '')}/_workitems/edit/{w['id']}"})
            continue  # o PBI já aparece como linha das próprias tarefas
        p = f.get("System.Parent")
        out.append({"id": w["id"], "title": f.get("System.Title"), "type": kind, "state": f.get("System.State"),
                    "changed": f.get("System.ChangedDate"), "priority": f.get("Microsoft.VSTS.Common.Priority"),
                    "completed": f.get("Microsoft.VSTS.Scheduling.CompletedWork"), "remaining": f.get("Microsoft.VSTS.Scheduling.RemainingWork"),
                    "parent": {"id": p, **ptitle[p]} if p in ptitle else None,
                    "link": f"{BASE}/{urllib.parse.quote(f.get('System.TeamProject') or '')}/_workitems/edit/{w['id']}"})
    return {"sprints": sprints, "items": sorted(out, key=lambda t: t["id"])}


class _Clean(HTMLParser):
    """Deixa só formatação simples do HTML do Azure (sem script, estilo, imagens ou atributos além do link)."""
    OK = {"p", "br", "ul", "ol", "li", "b", "strong", "i", "em", "u", "h1", "h2", "h3", "h4", "table", "thead", "tbody", "tr", "td", "th", "a", "code", "pre", "blockquote", "div", "span"}
    SKIP = {"script", "style"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.OK and not self.skip:
            href = next((v for k, v in attrs if k == "href" and v and v.lower().startswith(("http://", "https://"))), None)
            self.out.append(f'<a href="{html.escape(href, quote=True)}" target="_blank" rel="noopener">' if tag == "a" and href else (f"<{tag}>" if tag != "a" else "<a>"))
        elif tag == "img" and not self.skip:
            self.out.append("<i>[imagem — abra no Azure]</i>")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.OK and not self.skip and tag != "br":
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data))


def clean_html(s):
    p = _Clean()
    p.feed(s or "")
    return "".join(p.out)


def _patch(wid, ops, validate=False):
    url = f"{BASE}/_apis/wit/workitems/{wid}?api-version=7.1" + ("&validateOnly=true" if validate else "")
    req = urllib.request.Request(url, data=json.dumps(ops).encode(), method="PATCH",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json-patch+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def can_write_items():
    """Testa a permissão de escrita em Work Items sem alterar nada (validateOnly)."""
    wid = next(iter(sprint_board()["items"]), {}).get("id")
    if not wid:
        return None
    try:
        _patch(wid, [{"op": "test", "path": "/fields/System.Id", "value": wid}], validate=True)
        return True
    except urllib.error.HTTPError as e:
        return False if e.code in (401, 403) else None


def move_item(wid, state, hours=None):
    """Muda o estado. Para 'Done' as horas gastas vão ANTES para Original Estimate e Remaining Work."""
    if state == "Done":
        if not hours or hours <= 0:
            raise ValueError("informe as horas gastas para finalizar a tarefa")
        _patch(wid, [{"op": "add", "path": "/fields/Microsoft.VSTS.Scheduling.OriginalEstimate", "value": hours},
                     {"op": "add", "path": "/fields/Microsoft.VSTS.Scheduling.RemainingWork", "value": hours}])
    return _patch(wid, [{"op": "add", "path": "/fields/System.State", "value": state}])


def add_comment(wid, text):
    w = get(f"{BASE}/_apis/wit/workitems/{wid}", {"fields": "System.TeamProject", "api-version": "7.1"})
    proj = urllib.parse.quote(w["fields"]["System.TeamProject"])
    req = urllib.request.Request(f"{BASE}/{proj}/_apis/wit/workItems/{wid}/comments?api-version=7.1-preview.4",
                                 data=json.dumps({"text": html.escape(text).replace("\n", "<br>")}).encode(), method="POST",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def add_comment_html(wid, html_text):
    """Comentário com HTML pronto (para @menção). Só use com texto já escapado."""
    w = get(f"{BASE}/_apis/wit/workitems/{wid}", {"fields": "System.TeamProject", "api-version": "7.1"})
    proj = urllib.parse.quote(w["fields"]["System.TeamProject"])
    req = urllib.request.Request(f"{BASE}/{proj}/_apis/wit/workItems/{wid}/comments?api-version=7.1-preview.4",
                                 data=json.dumps({"text": html_text}).encode(), method="POST",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def find_person(name):
    """Pessoa pelo nome, a partir dos itens atribuídos a ela: {displayName, uniqueName, id} (o PAT não lê o diretório de identidades)."""
    q = f"SELECT [System.Id] FROM workitems WHERE [System.AssignedTo] CONTAINS '{name.replace(chr(39), '')}' ORDER BY [System.ChangedDate] DESC"
    req = urllib.request.Request(f"{BASE}/{urllib.parse.quote(work_project())}/_apis/wit/wiql?api-version=7.1&$top=5", data=json.dumps({"query": q}).encode(),
                                 method="POST", headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        ids = [w["id"] for w in json.load(r)["workItems"]][:5]
    for i in ids:
        a = get(f"{BASE}/_apis/wit/workitems/{i}", {"fields": "System.AssignedTo", "api-version": "7.1"})["fields"].get("System.AssignedTo")
        if a and name.lower() in a["displayName"].lower():
            return {"displayName": a["displayName"], "uniqueName": a["uniqueName"], "id": a["id"]}
    raise RuntimeError(f"não encontrei '{name}' no Azure Boards (ela precisa ter ao menos um item atribuído)")


def create_child_task(parent, title):
    """Tarefa com o mesmo nome do item, no meu nome, mesma sprint/área e vinculada (filha) ao item. Reaproveita se já existir."""
    w = get(f"{BASE}/_apis/wit/workitems/{parent}", {"$expand": "relations", "api-version": "7.1"})
    f = w["fields"]
    kids = [int(r["url"].rsplit("/", 1)[-1]) for r in w.get("relations") or [] if r["rel"] == "System.LinkTypes.Hierarchy-Forward"]
    uid = me()
    for k in kids:
        c = get(f"{BASE}/_apis/wit/workitems/{k}", {"fields": "System.Title,System.WorkItemType,System.AssignedTo", "api-version": "7.1"})["fields"]
        if c.get("System.WorkItemType") == "Task" and c.get("System.Title") == title and (c.get("System.AssignedTo") or {}).get("id") == uid:
            return k
    user = get(f"{BASE}/_apis/connectionData", {"api-version": "7.1-preview"})["authenticatedUser"]
    mail = (user.get("properties", {}).get("Account") or {}).get("$value") or user["providerDisplayName"]
    ops = [{"op": "add", "path": "/fields/System.Title", "value": title},
           {"op": "add", "path": "/fields/System.AssignedTo", "value": mail},
           {"op": "add", "path": "/fields/System.AreaPath", "value": f["System.AreaPath"]},
           {"op": "add", "path": "/fields/System.IterationPath", "value": f["System.IterationPath"]},
           {"op": "add", "path": "/relations/-", "value": {"rel": "System.LinkTypes.Hierarchy-Reverse", "url": w["url"]}}]
    proj = urllib.parse.quote(f["System.TeamProject"])
    req = urllib.request.Request(f"{BASE}/{proj}/_apis/wit/workitems/$Task?api-version=7.1", data=json.dumps(ops).encode(), method="POST",
                                 headers={"Authorization": AUTH, "Content-Type": "application/json-patch+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["id"]


def set_state_assignee(wid, state=None, assignee=None, fields=None):
    ops = ([{"op": "add", "path": "/fields/System.State", "value": state}] if state else []) + \
          ([{"op": "add", "path": "/fields/System.AssignedTo", "value": assignee}] if assignee else []) + \
          [{"op": "add", "path": f"/fields/{k}", "value": v} for k, v in (fields or {}).items()]
    return _patch(wid, ops)


def log_hours(wid, hours, note=None):
    """Soma as horas ao 'Completed Work', abate do 'Remaining Work' e, se houver texto, comenta na tarefa."""
    f = get(f"{BASE}/_apis/wit/workitems/{wid}", {"fields": "Microsoft.VSTS.Scheduling.CompletedWork,Microsoft.VSTS.Scheduling.RemainingWork", "api-version": "7.1"})["fields"]
    done = float(f.get("Microsoft.VSTS.Scheduling.CompletedWork") or 0) + hours
    ops = [{"op": "add", "path": "/fields/Microsoft.VSTS.Scheduling.CompletedWork", "value": done}]
    if f.get("Microsoft.VSTS.Scheduling.RemainingWork") is not None:
        ops.append({"op": "add", "path": "/fields/Microsoft.VSTS.Scheduling.RemainingWork", "value": max(0.0, float(f["Microsoft.VSTS.Scheduling.RemainingWork"]) - hours)})
    _patch(wid, ops)
    if note:
        add_comment(wid, f"{note}\n(+{hours:g} h registradas)")
    return done


def item_detail(wid):
    """Tudo o que está no item: descrição, critérios, passos, horas, filhos, comentários e anexos."""
    w = get(f"{BASE}/_apis/wit/workitems/{wid}", {"$expand": "all", "api-version": "7.1"})
    f = w["fields"]
    proj = urllib.parse.quote(f.get("System.TeamProject") or "")
    rel = {"parent": None, "children": [], "attachments": []}
    ids = []
    for r in w.get("relations") or []:
        tail = r["url"].rsplit("/", 1)[-1]
        if r["rel"] == "System.LinkTypes.Hierarchy-Reverse":
            rel["parent"] = int(tail); ids.append(int(tail))
        elif r["rel"] == "System.LinkTypes.Hierarchy-Forward":
            rel["children"].append(int(tail)); ids.append(int(tail))
        elif r["rel"] == "AttachedFile":
            rel["attachments"].append((r.get("attributes") or {}).get("name", tail))
    near = {}
    if ids:
        for x in get(f"{BASE}/_apis/wit/workitems", {"ids": ",".join(map(str, ids)), "api-version": "7.1",
                     "fields": "System.Title,System.WorkItemType,System.State,System.AssignedTo"})["value"]:
            g = x["fields"]
            near[x["id"]] = {"id": x["id"], "title": g.get("System.Title"), "type": g.get("System.WorkItemType"), "state": g.get("System.State"),
                             "who": (g.get("System.AssignedTo") or {}).get("displayName"),
                             "link": f"{BASE}/{proj}/_workitems/edit/{x['id']}"}
    try:
        cs = get(f"{BASE}/{proj}/_apis/wit/workItems/{wid}/comments", {"api-version": "7.1-preview.4"}).get("comments", [])
    except Exception:  # noqa: BLE001
        cs = []
    g = lambda k: f.get(k)  # noqa: E731
    return {
        "id": wid, "title": g("System.Title"), "type": g("System.WorkItemType"), "state": g("System.State"),
        "who": (g("System.AssignedTo") or {}).get("displayName"), "iteration": g("System.IterationPath"), "area": g("System.AreaPath"),
        "tags": g("System.Tags"), "priority": g("Microsoft.VSTS.Common.Priority"), "severity": g("Microsoft.VSTS.Common.Severity"),
        "hours": {"estimate": g("Microsoft.VSTS.Scheduling.OriginalEstimate"), "remaining": g("Microsoft.VSTS.Scheduling.RemainingWork"),
                  "completed": g("Microsoft.VSTS.Scheduling.CompletedWork")},
        "description": clean_html(g("System.Description")), "acceptance": clean_html(g("Microsoft.VSTS.Common.AcceptanceCriteria")),
        "repro": clean_html(g("Microsoft.VSTS.TCM.ReproSteps")), "system": clean_html(g("Microsoft.VSTS.TCM.SystemInfo")),
        "parent": near.get(rel["parent"]), "children": [near[c] for c in rel["children"] if c in near], "attachments": rel["attachments"],
        "comments": [{"who": c["createdBy"]["displayName"], "when": c["createdDate"], "html": clean_html(c.get("text"))} for c in cs],
        "link": f"{BASE}/{proj}/_workitems/edit/{wid}",
    }


def day_activity(day):
    """O que mexi em cada tarefa da sprint no dia (AAAA-MM-DD): iniciei, continuei ou fechei, pelo histórico de estados."""
    from datetime import datetime
    prog = re.compile(r"progress|desenvolvimento", re.I)

    def local_day(iso):
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().date().isoformat()

    out = {"iniciei": [], "continuei": [], "fechei": []}
    for t in sprint_board()["items"]:
        if t["type"] == "Product Backlog Item":
            continue
        revs = cached(("revs", t["id"], t["changed"]), 600, lambda t=t: get(f"{BASE}/_apis/wit/workItems/{t['id']}/revisions", {"api-version": "7.1"})["value"])
        rows = sorted(((local_day(r["fields"]["System.ChangedDate"]), r["fields"].get("System.State")) for r in revs), key=lambda x: x[0])
        before = [st for d, st in rows if d < day]
        today = [st for d, st in rows if d == day]
        upto = before + today
        if not upto:
            continue
        prev, end = (before[-1] if before else None), upto[-1]
        worked = any(prog.search(st or "") for st in today)
        item = {"id": t["id"], "title": t["title"], "pbi": t["parent"]["id"] if t.get("parent") else None,
                "pai": t["parent"]["type"] if t.get("parent") else None}
        if end in ("Done", "Closed", "Resolved"):
            if prev not in ("Done", "Closed", "Resolved") and today:
                out["fechei"].append({**item, "inicieiTambem": worked and not (prev and prog.search(prev))})
        elif prog.search(end or "") or (worked and end == "On Hold"):  # trabalhou no dia e terminou em espera (PR aberto)
            (out["continuei"] if prev and prog.search(prev) else out["iniciei"]).append(item)
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "prs":
        print(json.dumps(pending_prs(), ensure_ascii=False, indent=2))
    elif cmd == "item" and len(sys.argv) > 2:
        print(json.dumps(item_detail(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd == "day" and len(sys.argv) > 2:
        print(json.dumps(day_activity(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd == "canwrite":
        print(can_write_items())
    elif cmd == "tasks":
        print(json.dumps(sprint_board(), ensure_ascii=False, indent=2))
    elif cmd == "pr" and len(sys.argv) > 2:
        print(json.dumps(pr_detail(sys.argv[2]), ensure_ascii=False, indent=2))
    else:
        sys.exit(__doc__)

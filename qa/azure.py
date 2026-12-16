"""Cliente mínimo do Azure DevOps para o FTD automações QA (só biblioteca padrão).

Cada usuário usa o próprio token (PAT): Work Items (Read & write)."""
import base64
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request

LINK = re.compile(r"https?://(?:dev\.azure\.com/([^/]+)|([^./]+)\.visualstudio\.com)/([^/]+)/(?:[^/]+/)*?_workitems/edit/(\d+)", re.I)


def parse_link(url):
    """Link da PBI -> (org, projeto, id)."""
    m = LINK.search(urllib.parse.unquote(url or ""))
    if not m:
        raise ValueError("Link de PBI não reconhecido. Use algo como https://dev.azure.com/org/projeto/_workitems/edit/123")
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


def pbi(pat, org, project, wid):
    base = "https://dev.azure.com/%s/%s/_apis/wit" % (urllib.parse.quote(org), urllib.parse.quote(project))
    it = _req(pat, "GET", "%s/workitems/%d?$expand=relations&api-version=7.1" % (base, wid))
    f = it.get("fields", {})
    comments = _req(pat, "GET", "%s/workItems/%d/comments?api-version=7.0-preview.3" % (base, wid)).get("comments", [])
    return {
        "id": wid, "tipo": f.get("System.WorkItemType", ""), "titulo": f.get("System.Title", ""),
        "estado": f.get("System.State", ""), "descricao": text(f.get("System.Description")),
        "criterios": text(f.get("Microsoft.VSTS.Common.AcceptanceCriteria")),
        "repro": text(f.get("Microsoft.VSTS.TCM.ReproSteps")),
        "comentarios": [text(c.get("text")) for c in comments[-8:]],
    }


def attach(pat, org, project, nome, dados):
    url = "https://dev.azure.com/%s/%s/_apis/wit/attachments?fileName=%s&api-version=7.1" % (
        urllib.parse.quote(org), urllib.parse.quote(project), urllib.parse.quote(nome))
    return _req(pat, "POST", url, dados, "application/octet-stream")["url"]


def comment(pat, org, project, wid, html_text):
    url = "https://dev.azure.com/%s/%s/_apis/wit/workItems/%d/comments?api-version=7.0-preview.3" % (
        urllib.parse.quote(org), urllib.parse.quote(project), wid)
    return _req(pat, "POST", url, {"text": html_text})


def board_items(pat, url):
    """Link de board, sprint (taskboard/backlog) ou query -> lista de PBIs e bugs.
    Aceita .../_boards/board/t/<time>/<board>, .../_sprints/..., .../_queries/query/<guid>."""
    u = urllib.parse.urlsplit(urllib.parse.unquote(url or ""))
    m = re.match(r"^/([^/]+)/([^/]+)/", u.path + "/") if u.netloc.endswith("dev.azure.com") else None
    if not m:
        raise ValueError("Link do board não reconhecido (use https://dev.azure.com/org/projeto/_boards/...).")
    org, proj = m.group(1), m.group(2)
    q = re.search(r"_queries/query/([0-9a-f-]{36})", u.path)
    base = "https://dev.azure.com/%s/%s" % (urllib.parse.quote(org), urllib.parse.quote(proj))
    if q:
        r = _req(pat, "GET", "%s/_apis/wit/wiql/%s?api-version=7.1" % (base, q.group(1)))
        ids = [w["id"] for w in r.get("workItems", [])]
    else:
        wiql = {"query": "SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND "
                "[System.WorkItemType] IN ('Product Backlog Item','Bug','User Story') AND [System.IterationPath] = @currentIteration "
                "AND [System.State] IN ('Waiting QA','Testing','Resolved','Committed','In Progress') ORDER BY [System.ChangedDate] DESC"}
        ids = [w["id"] for w in _req(pat, "POST", "%s/_apis/wit/wiql?api-version=7.1" % base, wiql).get("workItems", [])]
    out = []
    for i in range(0, min(len(ids), 100), 50):
        r = _req(pat, "GET", "%s/_apis/wit/workitems?ids=%s&fields=System.Title,System.State,System.WorkItemType&api-version=7.1" % (
            base, ",".join(map(str, ids[i:i + 50]))))
        for w in r.get("value", []):
            f = w["fields"]
            out.append({"id": w["id"], "titulo": f.get("System.Title", ""), "estado": f.get("System.State", ""),
                        "tipo": f.get("System.WorkItemType", ""), "url": "%s/_workitems/edit/%d" % (base, w["id"])})
    return out

#!/usr/bin/env python3
"""Cliente mínimo (somente leitura) do Azure DevOps para o review de PRs.

Uso:
  azdo.py prs                 lista PRs ativos em que você é revisor e ainda sem seu voto
  azdo.py pr <id>             detalhes do PR + PBIs vinculados (título, descrição, critérios)

Lê AZDO_PAT, AZDO_ORG, AZDO_PROJECT, AZDO_REPO de ~/.config/ftd-automacoes/.env.
"""
import base64
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

CONF = os.path.expanduser("~/.config/ftd-automacoes/.env")


def load_env():
    env = {}
    if os.path.exists(CONF):
        for line in open(CONF, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    env.update({k: v for k, v in os.environ.items() if k.startswith("AZDO_")})
    for k in ("AZDO_PAT", "AZDO_ORG", "AZDO_PROJECT", "AZDO_REPO"):
        if not env.get(k):
            sys.exit(f"faltando {k} em {CONF}")
    return env


ENV = load_env()
BASE = f"https://dev.azure.com/{ENV['AZDO_ORG']}"
AUTH = "Basic " + base64.b64encode(f":{ENV['AZDO_PAT']}".encode()).decode()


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


def pr_detail(pr_id):
    pr = get(f"{repo_url()}/pullrequests/{pr_id}", {"api-version": "7.1"})
    links = get(f"{repo_url()}/pullrequests/{pr_id}/workitems", {"api-version": "7.1"})["value"]
    ids = {int(w["id"]) for w in links}
    # também aceita links de PBI escritos na descrição (…/_workitems/edit/123)
    ids |= {int(m) for m in re.findall(r"_workitems/edit/(\d+)", pr.get("description") or "")}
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


def my_tasks():
    """Itens (bug, PBI, tarefa) atribuídos a mim e ainda abertos, mais recentes primeiro. Exige Work Items (Read)."""
    q = ("SELECT [System.Id] FROM workitems WHERE [System.AssignedTo] = @Me "
         "AND [System.State] NOT IN ('Closed','Done','Removed','Resolved','Concluído','Removido') "
         "ORDER BY [System.ChangedDate] DESC")
    req = urllib.request.Request(f"{BASE}/_apis/wit/wiql?api-version=7.1&$top=100", data=json.dumps({"query": q}).encode(),
                                 method="POST", headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        ids = [w["id"] for w in json.load(r)["workItems"]]
    out = []
    for i in range(0, len(ids), 100):
        data = get(f"{BASE}/_apis/wit/workitems", {"ids": ",".join(map(str, ids[i:i + 100])), "api-version": "7.1",
                   "fields": "System.Id,System.Title,System.WorkItemType,System.State,System.TeamProject,System.ChangedDate,Microsoft.VSTS.Common.Priority,Microsoft.VSTS.Common.Severity"})
        for w in data["value"]:
            f = w["fields"]
            out.append({"id": w["id"], "title": f.get("System.Title"), "type": f.get("System.WorkItemType"),
                        "state": f.get("System.State"), "project": f.get("System.TeamProject"),
                        "changed": f.get("System.ChangedDate"), "priority": f.get("Microsoft.VSTS.Common.Priority"),
                        "severity": f.get("Microsoft.VSTS.Common.Severity"),
                        "link": f"{BASE}/{urllib.parse.quote(f.get('System.TeamProject') or '')}/_workitems/edit/{w['id']}"})
    return sorted(out, key=lambda t: t["changed"] or "", reverse=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "prs":
        print(json.dumps(pending_prs(), ensure_ascii=False, indent=2))
    elif cmd == "tasks":
        print(json.dumps(my_tasks(), ensure_ascii=False, indent=2))
    elif cmd == "pr" and len(sys.argv) > 2:
        print(json.dumps(pr_detail(sys.argv[2]), ensure_ascii=False, indent=2))
    else:
        sys.exit(__doc__)

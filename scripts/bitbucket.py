#!/usr/bin/env python3
"""Cliente do Bitbucket Cloud para os PRs do Vulcano (workspace/repositório vêm da configuração).

Autenticação: e-mail da conta Atlassian + token de API (Configurações > Bitbucket).
Permissões do token: read:user:bitbucket, read:repository:bitbucket, read:pullrequest:bitbucket
e, para aprovar/comentar, write:pullrequest:bitbucket.

Uso:  bitbucket.py me | prs | pr <id>
"""
import base64
import json
import os
import re
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azdo  # noqa: E402  (também ajusta a conexão de rede e lê a configuração)

API = "https://api.bitbucket.org/2.0"


def conf(k):
    return azdo.ENV.get(k, "")


def configured():
    return all(conf(k) for k in ("BB_WORKSPACE", "BB_REPO", "BB_EMAIL", "BB_TOKEN"))


def _headers(extra=None):
    cred = base64.b64encode(f"{conf('BB_EMAIL')}:{conf('BB_TOKEN')}".encode()).decode()
    return {"Authorization": f"Basic {cred}", "Accept": "application/json", **(extra or {})}


def _req(method, url, params=None, body=None):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=_headers({"Content-Type": "application/json"} if data else None))
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def repo():
    return f"{API}/repositories/{urllib.parse.quote(conf('BB_WORKSPACE'))}/{urllib.parse.quote(conf('BB_REPO'))}"


def me():
    return _req("GET", f"{API}/user")


def pr_link(pr_id):
    return f"https://bitbucket.org/{conf('BB_WORKSPACE')}/{conf('BB_REPO')}/pull-requests/{pr_id}"


def pending_prs():
    """PRs abertos em que sou revisor, sem a minha aprovação, que não são meus nem rascunho."""
    uid = me()["account_id"]
    q = f'state="OPEN" AND reviewers.account_id="{uid}"'
    fields = "values.id,values.title,values.draft,values.author.account_id,values.author.display_name,values.source.branch.name,values.destination.branch.name,values.participants,next"
    out, url, params = [], f"{repo()}/pullrequests", {"q": q, "fields": fields, "pagelen": 50}
    while url:
        d = _req("GET", url, params)
        for pr in d.get("values", []):
            mine = next((p for p in pr.get("participants", []) if (p.get("user") or {}).get("account_id") == uid), {})
            if pr.get("draft") or mine.get("approved") or (pr.get("author") or {}).get("account_id") == uid:
                continue
            out.append({"id": pr["id"], "title": pr["title"], "author": pr["author"]["display_name"],
                        "branch": pr["source"]["branch"]["name"], "target": pr["destination"]["branch"]["name"]})
        url, params = d.get("next"), None
    return out


def pr_detail(pr_id):
    pr = _req("GET", f"{repo()}/pullrequests/{pr_id}")
    comments = _req("GET", f"{repo()}/pullrequests/{pr_id}/comments", {"pagelen": 100}).get("values", [])
    text = " ".join([pr.get("title") or "", pr.get("description") or "", pr["source"]["branch"]["name"]])
    ids = {int(m) for m in re.findall(r"_workitems/edit/(\d+)", text)}
    ids |= {int(m) for m in re.findall(r"(?:pbi|task|bug|feature|workitem)s?[/\-_ #:]*(\d{4,7})\b", text, re.I)}
    pbis = []
    for i in sorted(ids):  # só vale número que existe no Azure Boards (ex.: ticket SMAX não é)
        try:
            pbis += azdo.work_items([i])
        except Exception:  # noqa: BLE001
            pass
    full = lambda h: _req("GET", f"{repo()}/commit/{h}", {"fields": "hash"})["hash"]  # noqa: E731  (a API do PR devolve só 12 caracteres)
    return {"id": pr["id"], "title": pr["title"], "description": pr.get("description"), "state": pr["state"],
            "branch": pr["source"]["branch"]["name"], "target": pr["destination"]["branch"]["name"],
            "source": full(pr["source"]["commit"]["hash"]), "targetCommit": full(pr["destination"]["commit"]["hash"]),
            "workItems": pbis, "comments": [{"author": c["user"]["display_name"], "text": c["content"]["raw"],
                                         "file": (c.get("inline") or {}).get("path")} for c in comments if not c.get("deleted")]}


def my_vote(pr_id):
    """(status, voto, commit) no mesmo formato do Azure: status active/completed/abandoned; voto 10 = aprovado."""
    uid = me()["account_id"]
    pr = _req("GET", f"{repo()}/pullrequests/{pr_id}", {"fields": "state,participants,source.commit.hash"})
    mine = next((p for p in pr.get("participants", []) if (p.get("user") or {}).get("account_id") == uid), {})
    full = _req("GET", f"{repo()}/commit/{pr['source']['commit']['hash']}", {"fields": "hash"})["hash"]
    return {"OPEN": "active", "MERGED": "completed", "DECLINED": "abandoned", "SUPERSEDED": "abandoned"}.get(pr["state"], pr["state"].lower()), \
        10 if mine.get("approved") else 0, full


def approve(pr_id):
    return _req("POST", f"{repo()}/pullrequests/{pr_id}/approve")


def comment(pr_id, text):
    return _req("POST", f"{repo()}/pullrequests/{pr_id}/comments", body={"content": {"raw": text}})


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "me":
        print(json.dumps(me(), ensure_ascii=False, indent=2))
    elif cmd == "prs":
        print(json.dumps(pending_prs(), ensure_ascii=False, indent=2))
    elif cmd == "pr" and len(sys.argv) > 2:
        print(json.dumps(pr_detail(sys.argv[2]), ensure_ascii=False, indent=2))
    else:
        sys.exit(__doc__)

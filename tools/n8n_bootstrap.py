"""Первичная настройка локального n8n: учётная запись владельца и активация рабочего процесса.

Запуск после `docker compose up -d`:  python tools/n8n_bootstrap.py
Учётные данные владельца берутся из .env (N8N_OWNER_EMAIL / N8N_OWNER_PASSWORD).
"""
import http.cookiejar
import json
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:5678"
WORKFLOW_ID = "nidsStreamFlow01"
env = dict(line.split("=", 1) for line in (Path(__file__).resolve().parent.parent / ".env").read_text(encoding="utf-8").splitlines()
           if "=" in line and not line.startswith("#"))
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, headers={"Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with opener.open(req) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read().decode()[:300]}


owner = {"email": env["N8N_OWNER_EMAIL"], "password": env["N8N_OWNER_PASSWORD"]}
res = call("POST", "/rest/owner/setup", owner | {"firstName": "NIDS", "lastName": "Admin"})
print("Владелец:", "создан" if "error" not in res else f"уже настроен ({res['error']})")
res = call("POST", "/rest/login", {"emailOrLdapLoginId": owner["email"], "password": owner["password"]})
print("Вход:", "ok" if "error" not in res else res)

wf = call("GET", f"/rest/workflows/{WORKFLOW_ID}").get("data", {})
is_active = lambda w: bool(w.get("active") or w.get("activeVersionId"))   # в n8n 1.12x - activeVersionId
print("Рабочий процесс:", wf.get("name"), "| активен:", is_active(wf))
if wf and not is_active(wf):
    # Импорт из CLI не создаёт запись в истории версий, без неё активация падает -
    # поэтому сначала сохраняем рабочий процесс (как кнопка Save в редакторе)
    saved = call("PATCH", f"/rest/workflows/{WORKFLOW_ID}",
                 {k: wf[k] for k in ("name", "nodes", "connections", "settings", "versionId")})
    wf = saved.get("data", wf)
    print("Сохранение:", "ok" if "error" not in saved else saved)
    res = call("POST", f"/rest/workflows/{WORKFLOW_ID}/activate", {"versionId": wf["versionId"]})
    if "error" in res:  # в более ранних версиях n8n активация - через PATCH
        res = call("PATCH", f"/rest/workflows/{WORKFLOW_ID}", {"active": True, "versionId": wf["versionId"]})
    print("Активация:", "ok" if "error" not in res else res)
print("Итог: активен =", is_active(call("GET", f"/rest/workflows/{WORKFLOW_ID}").get("data", {})))

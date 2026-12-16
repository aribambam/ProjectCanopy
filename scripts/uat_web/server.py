import hmac
import importlib.util
import json
import os
import sys
from datetime import datetime
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

sys.path.insert(0, "src")
from canopy.reports.api import ASK_KEY_FILE, app as canopy_app  # noqa: E402

KEY = os.environ["UAT_KEY"]
CODE = os.environ["UAT_CODE"]
REPO = Path(os.environ["UAT_REPO"])
HERE = Path(__file__).resolve().parent
ANSWERS = Path("data/notes/uat_answers.json")
PROPS = {"ic-card-01.jpg": REPO / "docs" / "uat" / "ic-cards" / "01-clear.jpg",
         "phone-sheet-01.xlsx": REPO / "docs" / "uat" / "phone-sheets" / "01-smartphone-active.xlsx"}
COOKIE = "canopy_uat"

_spec = importlib.util.spec_from_file_location("uat_content", REPO / "notebooks" / "uat_content.py")
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)
NO_CACHE = {"Cache-Control": "no-cache"}


def content(_req):
    r2 = CODE in getattr(C, "ROUND2", ())   # round 2 testers (T3 on) get the reworded Monitor task and statement
    on = {**C.ONLINE, **({n: {**C.ONLINE[n], **v} for n, v in C.ROUND2_TASKS.items()} if r2 else {})}
    use = [C.ROUND2_USE.get(i, u) for i, u in enumerate(C.USE)] if r2 else C.USE
    tasks = [dict(n=t["n"], t=t["t"], role=t["role"], core=t["core"],
                  text=on[t["n"]]["online"].replace("{code}", CODE),
                  answer=on[t["n"]].get("answer"),
                  props=[dict(file=f, label=l) for f, l in on[t["n"]].get("props", [])]) for t in C.TASKS]
    ai_live = bool(os.environ.get("ANTHROPIC_API_KEY")) or ASK_KEY_FILE.exists()
    if not ai_live:
        tasks = [t for t in tasks if t["n"] != "9"]
    return JSONResponse(dict(code=CODE, tasks=tasks, ui=C.UI, use=use, func=C.FUNC, comments=C.COMMENTS,
                             outcomes=C.OUTCOMES), headers=NO_CACHE)


async def answers(req: Request):
    if req.method == "PUT":
        body = await req.body()
        if len(body) > 200_000:
            return JSONResponse({"error": "too large"}, status_code=413)
        try:
            data = json.loads(body)
        except ValueError:
            return JSONResponse({"error": "not JSON"}, status_code=400)
        if not isinstance(data, dict):
            return JSONResponse({"error": "expected an object"}, status_code=400)
        data["tester"], data["saved_at"] = CODE, datetime.now().isoformat(timespec="seconds")
        ANSWERS.parent.mkdir(parents=True, exist_ok=True)
        tmp = ANSWERS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
        tmp.replace(ANSWERS)
        return JSONResponse({"saved_at": data["saved_at"]})
    data = json.loads(ANSWERS.read_text()) if ANSWERS.exists() else {}
    return JSONResponse(data, headers=NO_CACHE)


def prop(req: Request):
    f = PROPS.get(req.path_params["name"])
    if not f or not f.exists():
        return Response("Not found", status_code=404)
    return FileResponse(f, filename=req.path_params["name"])


def panel(_req):
    return FileResponse(HERE / "panel.html", headers=NO_CACHE)


# In front of the dashboard's own routes (its last route serves every other path as a file).
for r in reversed([Route("/uat", panel), Route("/uat/", panel), Route("/uat/content.json", content),
                   Route("/uat/api/answers", answers, methods=["GET", "PUT"]), Route("/uat/props/{name}", prop)]):
    canopy_app.router.routes.insert(0, r)

LOCKED = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
          "<title>Project Canopy UAT</title><body style='font:16px/1.5 system-ui;max-width:32em;margin:15vh auto;"
          "padding:0 16px;color:#18181F;background:#F4F4F6'><h1 style='font-weight:500'>Project Canopy</h1>"
          "<p>This page needs the link you were sent. Please open that link again.</p>").encode()


class KeyGate:
    """Let a request through only with the key, from the link (?k=) or the cookie the link leaves."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        query = parse_qsl(scope.get("query_string", b"").decode(), keep_blank_values=True)
        given = dict(query).get("k")
        if given is not None and hmac.compare_digest(given, KEY):
            rest = urlencode([(k, v) for k, v in query if k != "k"])
            secure = "; Secure" if headers.get("x-forwarded-proto") == "https" else ""
            await send({"type": "http.response.start", "status": 303, "headers": [
                (b"location", (scope["path"] + ("?" + rest if rest else "")).encode()),
                (b"set-cookie", f"{COOKIE}={KEY}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax{secure}".encode()),
                (b"cache-control", b"no-store")]})
            return await send({"type": "http.response.body", "body": b""})
        jar = SimpleCookie()
        try:
            jar.load(headers.get("cookie", ""))
        except Exception:
            pass
        have = jar[COOKIE].value if COOKIE in jar else ""
        if have and hmac.compare_digest(have, KEY):
            return await self.app(scope, receive, send)
        await send({"type": "http.response.start", "status": 403,
                    "headers": [(b"content-type", b"text/html; charset=utf-8"), (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": LOCKED})


app = KeyGate(canopy_app)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["UAT_PORT"]), proxy_headers=True,
                forwarded_allow_ips="127.0.0.1")

"""存在必要性 · 入口

双击桌面文件夹里的「启动 存在必要性.bat」即可：会在本机 127.0.0.1 开一个本地页面并自动打开浏览器。
不联网，不上传任何图片；所有计算都在这台电脑上完成。

命令行批处理：
    python app\\main.py --input D:\\照片\\捷运 --output D:\\结果
"""
import argparse
import csv
import json
import os
import socket
import sys
import threading
import time
from uuid import uuid4
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP)
sys.path.insert(0, APP)

from necessity.engine import Engine, VERSION, STREET_PERSON_CONF  # noqa: E402

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".jfif"}
OUT_DIR = os.path.join(ROOT, "输出")
IN_DIR = os.path.join(ROOT, "输入")
LOG = os.path.join(ROOT, "运行日志.txt")

_engine = None
_lock = threading.RLock()
_batch_lock = threading.Lock()
_batch = {"running": False, "done": 0, "total": 0, "current": "", "errors": [], "results": []}


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")


def engine():
    global _engine
    with _lock:
        if _engine is None:
            _engine = Engine(ROOT)
        return _engine


SUMMARY_FIELDS = ["file", "time", "person_count", "max_person_conf", "scene", "scene_p",
                  "mean_N_FO", "mean_N_GPT", "occupations"]


def append_summary(r, out_dir):
    path = os.path.join(out_dir, "汇总.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"file": r["file"], "time": r["time"], "person_count": r["person_count"],
                    "max_person_conf": r["max_person_conf"], "scene": r["scene"]["zh"],
                    "scene_p": r["scene"]["p"], "mean_N_FO": r.get("mean_N_FO", ""),
                    "mean_N_GPT": r.get("mean_N_GPT", ""),
                    "occupations": "; ".join(q["occupation_zh"] for q in r["people"])})


def run_one(path, out_dir=OUT_DIR, *, summary_dir=None):
    with _lock:
        r = engine().process(path, out_dir)
        append_summary(r, summary_dir or out_dir)
        return r


def run_batch(folder, out_dir, keep_results=True):
    with _batch_lock:
        _batch.update(running=True, done=0, total=0, current="", errors=[], results=[])
    try:
        files = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                 if os.path.splitext(f)[1].lower() in IMG_EXT]
        _batch["total"] = len(files)
        for path in files:
            _batch["current"] = os.path.basename(path)
            try:
                result = run_one(path, out_dir)
                if keep_results:
                    with _batch_lock:
                        _batch["results"].append(_brief(result))
            except Exception as error:
                _batch["errors"].append(f"{os.path.basename(path)}: {error}")
                log(traceback.format_exc())
            _batch["done"] += 1
    except OSError as error:
        _batch["errors"].append(str(error))
        log(traceback.format_exc())
    finally:
        _batch["running"] = False


def _brief(r):
    rel = os.path.relpath(r["hud_path"], ROOT).replace("\\", "/")
    return {**{k: v for k, v in r.items() if k != "hud_path"}, "hud_url": "/file/" + urllib.parse.quote(rel)}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(APP, "web", "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/info":
            e = engine()
            return self._send(200, {"version": VERSION, "out_dir": OUT_DIR, "conf": e.conf,
                                    "street": bool(e.person_floor), "show_objects": e.show_objects, "fo_mean": e.fo_mean,
                                    "el_mean": e.el_mean, "n_fo": len(e.fo), "n_el": len(e.el),
                                    "classes": [{"id": c["id"], "zh": c["zh"], "work": c["work"]} for c in e.classes]})
        if u.path == "/api/status":
            try:
                cursor = max(0, int(urllib.parse.parse_qs(u.query).get("after", [0])[0]))
            except ValueError:
                return self._send(400, {"error": "invalid cursor"})
            with _batch_lock:
                state = dict(_batch, results=_batch["results"][cursor:], errors=_batch["errors"][:])
            return self._send(200, state)
        if u.path.startswith("/file/"):
            rel = urllib.parse.unquote(u.path[len("/file/"):])
            p = os.path.realpath(os.path.join(ROOT, rel))
            base = os.path.realpath(OUT_DIR) + os.sep
            if (not os.path.normcase(p).startswith(os.path.normcase(base))
                    or not p.lower().endswith(".jpg") or not os.path.isfile(p)):
                return self._send(404, {"error": "not found"})
            with open(p, "rb") as f:
                return self._send(200, f.read(), "image/jpeg")
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n < 0:
                raise ValueError
        except ValueError:
            return self._send(400, {"error": "invalid content length"})
        body = b""
        if u.path != "/api/analyze" and n:
            body = self.rfile.read(n)
        try:
            if u.path == "/api/analyze":
                name = urllib.parse.unquote(self.headers.get("X-Filename", "upload.jpg"))
                name = os.path.basename(name) or "upload.jpg"
                os.makedirs(IN_DIR, exist_ok=True)
                with _lock:
                    output = OUT_DIR
                    upload_dir = IN_DIR
                    stem = os.path.splitext(name)[0]
                    if (os.path.exists(os.path.join(IN_DIR, name))
                            or os.path.exists(os.path.join(OUT_DIR, stem + "_必要性.jpg"))):
                        suffix = uuid4().hex
                        upload_dir = os.path.join(IN_DIR, suffix)
                        output = os.path.join(OUT_DIR, suffix)
                    os.makedirs(upload_dir, exist_ok=True)
                    path = os.path.join(upload_dir, name)
                    with open(path, "wb") as file:
                        remaining = n
                        while remaining:
                            chunk = self.rfile.read(min(remaining, 1024 * 1024))
                            if not chunk:
                                raise ValueError("图片上传中断")
                            file.write(chunk)
                            remaining -= len(chunk)
                    result = run_one(path, output, summary_dir=OUT_DIR)
                return self._send(200, _brief(result))
            if u.path == "/api/batch":
                req = json.loads(body or b"{}")
                folder = req.get("folder", "").strip().strip('"')
                if not os.path.isdir(folder):
                    return self._send(400, {"error": f"找不到文件夹：{folder}"})
                with _batch_lock:
                    if _batch["running"]:
                        return self._send(409, {"error": "已有批处理在运行"})
                    _batch.update(running=True, done=0, total=0, results=[], errors=[], current="")
                out = os.path.join(OUT_DIR, os.path.basename(os.path.normpath(folder)) + "_" + time.strftime("%Y%m%d-%H%M%S"))
                threading.Thread(target=run_batch, args=(folder, out), daemon=True).start()
                return self._send(200, {"ok": True, "out_dir": out})
            if u.path == "/api/settings":
                req = json.loads(body or b"{}")
                e = engine()
                with _lock:
                    if "conf" in req:
                        value = float(req["conf"])
                        if not 0.05 <= value <= 1:
                            return self._send(400, {"error": "阈值须为 0.05–1"})
                        e.conf = value
                    if "street" in req:
                        e.person_floor = STREET_PERSON_CONF if req["street"] else 0
                    if "show_objects" in req:
                        e.show_objects = bool(req["show_objects"])
                return self._send(200, {"conf": e.conf, "show_objects": e.show_objects})
            if u.path == "/api/open_output":
                os.makedirs(OUT_DIR, exist_ok=True)
                if hasattr(os, "startfile"):
                    os.startfile(OUT_DIR)  # noqa: S606
                return self._send(200, {"ok": True})
            if u.path == "/api/quit":
                self._send(200, {"ok": True})
                threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
                return None
        except Exception as e:  # noqa: BLE001
            log(traceback.format_exc())
            return self._send(500, {"error": str(e)})
        return self._send(404, {"error": "not found"})


def free_port(start=8765):
    for p in range(start, start + 50):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return 0


def main():
    ap = argparse.ArgumentParser(description="存在必要性")
    ap.add_argument("--input", help="批处理：图片文件夹")
    ap.add_argument("--output", help="批处理：输出文件夹（默认为软件目录下的 输出）")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--street", action="store_true", help="街景行人精确模式")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    engine().conf = a.conf
    engine().person_floor = STREET_PERSON_CONF if a.street else 0
    if a.input:
        out = a.output or os.path.join(OUT_DIR, os.path.basename(os.path.normpath(a.input)))
        run_batch(a.input, out, keep_results=False)
        print(f"Done {_batch['done']}/{_batch['total']} -> {out}")
        for e in _batch["errors"]:
            print("Error:", e)
        return int(bool(_batch["errors"]))
    port = free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{srv.server_port}/"
    log(f"启动 {url}")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    print("Necessity is running at", url)
    print("Close this window to quit.")
    srv.serve_forever()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        log(traceback.format_exc())
        raise

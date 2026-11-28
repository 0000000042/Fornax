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
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP)
sys.path.insert(0, APP)

from necessity.engine import Engine, VERSION  # noqa: E402

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".jfif"}
OUT_DIR = os.path.join(ROOT, "输出")
IN_DIR = os.path.join(ROOT, "输入")
LOG = os.path.join(ROOT, "运行日志.txt")

_engine = None
_lock = threading.Lock()
_batch = {"running": False, "done": 0, "total": 0, "current": "", "errors": [], "results": []}


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")


def engine():
    global _engine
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


def run_one(path, out_dir=OUT_DIR):
    with _lock:
        r = engine().process(path, out_dir)
    append_summary(r, out_dir)
    return r


def run_batch(folder, out_dir):
    files = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
             if os.path.splitext(f)[1].lower() in IMG_EXT]
    _batch.update(running=True, done=0, total=len(files), current="", errors=[], results=[])
    for p in files:
        _batch["current"] = os.path.basename(p)
        try:
            r = run_one(p, out_dir)
            _batch["results"].append(_brief(r))
        except Exception as e:  # noqa: BLE001
            _batch["errors"].append(f"{os.path.basename(p)}: {e}")
            log(traceback.format_exc())
        _batch["done"] += 1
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
            return self._send(200, {"version": VERSION, "out_dir": OUT_DIR, "fo_mean": e.fo_mean,
                                    "el_mean": e.el_mean, "n_fo": len(e.fo), "n_el": len(e.el),
                                    "classes": [{"id": c["id"], "zh": c["zh"], "work": c["work"]} for c in e.classes]})
        if u.path == "/api/status":
            return self._send(200, _batch)
        if u.path.startswith("/file/"):
            rel = urllib.parse.unquote(u.path[len("/file/"):])
            p = os.path.normpath(os.path.join(ROOT, rel))
            if not p.startswith(os.path.normpath(ROOT)) or not os.path.isfile(p):
                return self._send(404, {"error": "not found"})
            with open(p, "rb") as f:
                return self._send(200, f.read(), "image/jpeg")
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n) if n else b""
        try:
            if u.path == "/api/analyze":
                name = urllib.parse.unquote(self.headers.get("X-Filename", "upload.jpg"))
                name = os.path.basename(name) or "upload.jpg"
                os.makedirs(IN_DIR, exist_ok=True)
                p = os.path.join(IN_DIR, name)
                with open(p, "wb") as f:
                    f.write(body)
                return self._send(200, _brief(run_one(p)))
            if u.path == "/api/batch":
                req = json.loads(body or b"{}")
                folder = req.get("folder", "").strip().strip('"')
                if not os.path.isdir(folder):
                    return self._send(400, {"error": f"找不到文件夹：{folder}"})
                if _batch["running"]:
                    return self._send(409, {"error": "已有批处理在运行"})
                out = os.path.join(OUT_DIR, os.path.basename(os.path.normpath(folder)) + "_" + time.strftime("%Y%m%d-%H%M%S"))
                threading.Thread(target=run_batch, args=(folder, out), daemon=True).start()
                return self._send(200, {"ok": True, "out_dir": out})
            if u.path == "/api/settings":
                req = json.loads(body or b"{}")
                e = engine()
                if "conf" in req:
                    e.conf = float(req["conf"])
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
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if a.input:
        out = a.output or os.path.join(OUT_DIR, os.path.basename(os.path.normpath(a.input)))
        engine().conf = a.conf
        run_batch(a.input, out)
        print(f"Done {_batch['done']}/{_batch['total']} -> {out}")
        for e in _batch["errors"]:
            print("Error:", e)
        return
    port = free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    log(f"启动 {url}")
    threading.Thread(target=engine, daemon=True).start()
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    print("Necessity is running at", url)
    print("Close this window to quit.")
    srv.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        log(traceback.format_exc())
        raise

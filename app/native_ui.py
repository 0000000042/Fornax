"""Native Windows interface for the offline Fornax image analysis engine."""

import json
import os
import queue
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from necessity.engine import Engine, STREET_PERSON_CONF
from necessity.results import IMG_EXT, process_one


PAPER = "#ece9d8"
PANEL = "#f8f7ef"
BLUE = "#194ab0"
INK = "#153879"
CRT = "#091712"
PHOSPHOR = "#85e0ac"
MUTED = "#456657"


class Workstation:
    def __init__(self, window, root_dir, output_dir=None, conf=0.25, street=False):
        self.window = window
        self.root_dir = Path(root_dir)
        self.output = Path(output_dir or self.root_dir / "输出")
        self.last_folder = None
        self.engine = None
        self.messages = queue.Queue(maxsize=8)
        self.stop_event = threading.Event()
        self.busy = False
        self.closing = False
        self.preview = None
        self.photo = None
        self.preview_timer = None
        self.status = tk.StringVar(value="就绪")
        self.output_text = tk.StringVar(value=str(self.output))
        self.conf = tk.DoubleVar(value=conf)
        self.objects = tk.BooleanVar(value=True)
        self.street = tk.BooleanVar(value=street)
        self.scene = tk.StringVar(value="尚无分析结果")
        self.details = tk.StringVar(value="")
        self.input_controls = []
        self.history_paths = {}

        window.title("Fornax · 存在必要性")
        icon = self.root_dir / "app" / "Fornax.ico"
        if icon.is_file():
            window.iconbitmap(str(icon))
        window.configure(bg=PAPER)
        width = min(1120, max(620, window.winfo_screenwidth() - 48))
        height = min(720, max(420, window.winfo_screenheight() - 110))
        window.geometry(f"{width}x{height}")
        window.minsize(min(790, width), min(490, height))
        window.option_add("*Font", ("Microsoft YaHei UI", 9))
        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure("TButton", background=PANEL, padding=(7, 4))
        style.map("TButton", background=[("pressed", "#d9e3fa"), ("active", "#e7efff")])
        style.configure("Treeview", fieldbackground="white", rowheight=23)
        style.configure("TNotebook", background=PAPER)
        style.configure("TNotebook.Tab", padding=(12, 4))
        style.configure("Horizontal.TProgressbar", background="#56a344", troughcolor="white")

        head = tk.Frame(window, bg=BLUE)
        head.pack(fill="x")
        tk.Label(head, text="Fornax", bg=BLUE, fg="white",
                 font=("Tahoma", 15, "bold")).pack(side="left", padx=(16, 8), pady=6)
        tk.Label(head, text="存在必要性", bg=BLUE, fg="#e1edff",
                 font=("Microsoft YaHei UI", 11)).pack(side="left")
        tk.Label(head, text="YOLO11n  ·  CLIP ViT-B/32  /  CPU", bg=BLUE,
                 fg="#d3e6ff", font=("Consolas", 10)).pack(side="right", padx=16)

        foot = tk.Frame(window, bg=PAPER, bd=1, relief="sunken")
        foot.pack(side="bottom", fill="x", padx=4, pady=3)
        self.progress = ttk.Progressbar(foot, length=142, mode="determinate")
        self.progress.pack(side="right", padx=4, pady=3)
        tk.Label(foot, textvariable=self.status, bg=PAPER, anchor="w").pack(
            side="left", fill="x", expand=True, padx=6)

        body = tk.Frame(window, bg=PAPER)
        body.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        side = tk.Frame(body, bg=PAPER, width=235)
        side.pack(side="left", fill="y", padx=(0, 8))
        side.pack_propagate(False)
        self._sidebar(side)

        tabs = ttk.Notebook(body)
        tabs.pack(fill="both", expand=True)
        self.tabs = tabs
        self.monitor = tk.Frame(tabs, bg=PAPER)
        tabs.add(self.monitor, text="影像与判读")
        self._monitor_layout()
        log = tk.Frame(tabs, bg=PAPER)
        tabs.add(log, text="处理记录")
        self.history = self._table(log, [("file", "图片", 200), ("state", "状态", 65),
                                         ("detail", "结果", 360)])
        self.history.column("state", stretch=False)
        self.history.bind("<Double-1>", self._recall)
        self.history.bind("<Return>", self._recall)
        window.bind("<Control-o>", lambda _: self.choose_images())
        window.bind("<Control-O>", lambda _: self.choose_folder())
        window.protocol("WM_DELETE_WINDOW", self.close)

    def _section(self, parent, title):
        frame = tk.Frame(parent, bg=PANEL, bd=1, relief="solid")
        frame.pack(fill="x", pady=(0, 7))
        tk.Label(frame, text=title, bg="#d6e3fc", fg=INK, anchor="w",
                 font=("Microsoft YaHei UI", 9, "bold"), padx=7).pack(fill="x")
        inner = tk.Frame(frame, bg=PANEL, padx=7, pady=5)
        inner.pack(fill="x")
        return inner

    def _sidebar(self, parent):
        source = self._section(parent, "图片分析")
        for label, fn in (("选择图片…", self.choose_images), ("分析整个文件夹…", self.choose_folder)):
            button = ttk.Button(source, text=label, command=fn)
            button.pack(fill="x", pady=2)
            self.input_controls.append(button)

        settings = self._section(parent, "检测设置")
        tk.Label(settings, text="置信度阈值", bg=PANEL, anchor="w").pack(fill="x")
        scale = tk.Scale(settings, from_=0.05, to=1.0, resolution=0.01,
                         orient="horizontal", variable=self.conf, bg=PANEL, highlightthickness=0)
        scale.pack(fill="x")
        self.input_controls.append(scale)
        for label, variable in (("显示其他物体", self.objects), ("街景行人精确模式", self.street)):
            check = tk.Checkbutton(settings, text=label, variable=variable, bg=PANEL,
                                   activebackground=PANEL, anchor="w")
            check.pack(fill="x")
            self.input_controls.append(check)

        target = self._section(parent, "输出位置")
        tk.Entry(target, textvariable=self.output_text, state="readonly",
                 readonlybackground="white", relief="sunken", bd=1).pack(fill="x", pady=(0, 4))
        buttons = tk.Frame(target, bg=PANEL)
        buttons.pack(fill="x")
        change = ttk.Button(buttons, text="更改…", width=7, command=self.choose_output)
        change.pack(side="left")
        self.input_controls.append(change)
        ttk.Button(buttons, text="打开目录", width=9, command=self.open_output).pack(side="right")

        self.stop_button = ttk.Button(parent, text="完成当前图片后停止", command=self.stop, state="disabled")
        self.stop_button.pack(fill="x")
        tk.Label(parent, text="作品中的职业推断来自图像。FO 与 GPT 分别引用两套职业统计。",
                 wraplength=216, justify="left", anchor="nw", fg="#55564d", bg=PAPER).pack(
                     fill="x", pady=(8, 0))

    def _monitor_layout(self):
        monitor = self.monitor
        monitor.columnconfigure(0, weight=1)
        monitor.rowconfigure(0, weight=4)
        monitor.rowconfigure(2, weight=1)
        self.canvas = tk.Canvas(monitor, bg=CRT, bd=0, highlightthickness=1,
                                highlightbackground=MUTED, width=200, height=160)
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
        self.canvas.bind("<Configure>", self._request_preview)
        captions = tk.Frame(monitor, bg="#143726", padx=8, pady=4)
        captions.grid(row=1, column=0, sticky="ew", padx=5)
        tk.Label(captions, textvariable=self.scene, bg="#143726", fg=PHOSPHOR,
                 anchor="w").pack(fill="x")
        tk.Label(captions, textvariable=self.details, bg="#143726", fg="white",
                 anchor="w").pack(fill="x")
        table_area = tk.Frame(monitor, bg=PAPER)
        table_area.grid(row=2, column=0, sticky="nsew", padx=5, pady=5)
        self.people = self._table(table_area, [
            ("number", "人物", 46), ("conf", "检测", 65), ("work", "职业推断", 185),
            ("prob", "职业得分", 65), ("fo", "N_FO", 60), ("gpt", "N_GPT", 60)])

    @staticmethod
    def _table(parent, columns):
        names = [name for name, _, _ in columns]
        tree = ttk.Treeview(parent, columns=names, show="headings", selectmode="browse", height=4)
        for name, heading, width in columns:
            tree.heading(name, text=heading, anchor="w")
            tree.column(name, minwidth=40, width=width, anchor="w")
        scroll = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        scroll.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill="both", expand=True)
        return tree

    def choose_images(self):
        if self.busy:
            return
        names = filedialog.askopenfilenames(parent=self.window, title="选择待分析图片",
                    filetypes=[("图片", " ".join("*" + e for e in sorted(IMG_EXT))), ("所有文件", "*.*")])
        if names:
            self.start([Path(name) for name in names])

    def choose_folder(self):
        if self.busy:
            return
        directory = filedialog.askdirectory(parent=self.window, title="选择图片文件夹", mustexist=True)
        if directory:
            self.start(Path(directory))

    def choose_output(self):
        directory = filedialog.askdirectory(parent=self.window, title="选择输出位置")
        if directory:
            self.output = Path(directory)
            self.last_folder = None
            self.output_text.set(directory)

    def open_output(self):
        directory = self.last_folder or self.output
        try:
            directory.mkdir(parents=True, exist_ok=True)
            os.startfile(directory)
        except OSError as error:
            messagebox.showerror("打开目录失败", str(error), parent=self.window)

    def start(self, inputs):
        if self.busy:
            return
        self.busy = True
        self.stop_event.clear()
        self.status.set("准备分析…")
        self.progress.configure(value=0)
        for control in self.input_controls:
            control.configure(state="disabled")
        self.stop_button.configure(state="normal")
        settings = self.conf.get(), self.objects.get(), self.street.get()
        threading.Thread(target=self._process, args=(inputs, self.output, settings), daemon=False).start()
        self.window.after(40, self._poll)

    def _process(self, inputs, output, settings):
        completed = failed = 0
        try:
            if isinstance(inputs, Path):
                inputs = sorted(p for p in inputs.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT)
            if not inputs:
                self.messages.put(("notice", "该文件夹中没有支持的图片"))
                return
            output.mkdir(parents=True, exist_ok=True)
            folder = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S_"), dir=output))
            self.messages.put(("batch", folder, len(inputs)))
            if self.engine is None:
                self.engine = Engine(self.root_dir)
            self.engine.conf, self.engine.show_objects, street = settings
            self.engine.person_floor = STREET_PERSON_CONF if street else 0
            for index, path in enumerate(inputs, 1):
                if self.stop_event.is_set():
                    break
                self.messages.put(("current", f"分析 {index}/{len(inputs)}   {path.name}"))
                try:
                    result = process_one(self.engine, path, folder)
                    completed += 1
                    self.messages.put(("result", result))
                except Exception as error:
                    failed += 1
                    self.messages.put(("error", path.name, str(error)))
            state = "已停止" if self.stop_event.is_set() else "处理完成"
            self.messages.put(("notice", f"{state}   成功 {completed} 张，失败 {failed} 张"))
        except Exception as error:
            self.messages.put(("error", "任务", str(error)))
            self.messages.put(("notice", f"无法完成任务   {error}"))
        finally:
            self.messages.put(("done",))

    def _poll(self):
        while True:
            try:
                event, *args = self.messages.get_nowait()
            except queue.Empty:
                break
            if event == "batch":
                self.last_folder, count = args
                self.progress.configure(maximum=count)
            elif event in ("current", "notice"):
                self.status.set(args[0])
            elif event == "result":
                result = args[0]
                hud = Path(result["hud_path"])
                self._history(result["file"], "完成", result["scene"]["zh"], hud)
                self._display(result)
                self.progress.configure(value=self.progress["value"] + 1)
            elif event == "error":
                self._history(args[0], "失败", args[1], None)
                self.tabs.select(1)
                self.progress.configure(value=self.progress["value"] + 1)
            elif event == "done":
                self.busy = False
                if self.closing:
                    self.window.destroy()
                    return
                for control in self.input_controls:
                    control.configure(state="normal")
                self.stop_button.configure(state="disabled")
                return
        self.window.after(60, self._poll)

    def _history(self, file, state, detail, hud):
        row = self.history.insert("", 0, values=(file, state, detail))
        self.history_paths[row] = hud
        entries = self.history.get_children()
        if len(entries) > 250:
            self.history_paths.pop(entries[-1], None)
            self.history.delete(entries[-1])

    def _recall(self, _event):
        choice = self.history.selection()
        if not choice:
            return
        hud = self.history_paths[choice[0]]
        if hud is None:
            messagebox.showerror("处理失败", self.history.set(choice[0], "detail"), parent=self.window)
            return
        try:
            result = json.loads(hud.with_suffix(".json").read_text(encoding="utf-8"))
            result["hud_path"] = str(hud)
            self._display(result)
            self.tabs.select(self.monitor)
        except (OSError, ValueError, KeyError) as error:
            messagebox.showerror("读取结果失败", str(error), parent=self.window)

    def _display(self, result):
        try:
            with Image.open(result["hud_path"]) as image:
                image.draft("RGB", (1024, 640))
                image.thumbnail((1024, 640))
                self.preview = image.copy()
        except OSError:
            self.preview = None
        self._request_preview()
        scene = result["scene"]
        self.scene.set(f"{result['file']}    ｜    {scene['zh']}  {scene['p']:.0%}")
        stats = f"人物 {result['person_count']}    最高检测置信度 {result['max_person_conf']:.2f}"
        if result["people"]:
            stats += f"    ｜    平均 N_FO {result['mean_N_FO']:.2f}    N_GPT {result['mean_N_GPT']:.2f}"
        self.details.set(stats)
        self.people.delete(*self.people.get_children())
        for i, person in enumerate(result["people"], 1):
            self.people.insert("", "end", values=(i, f"{person['person_conf']:.2f}",
                person["occupation_zh"], f"{person['occupation_p']:.2f}",
                f"{person['N_FO']:.2f}", f"{person['N_GPT']:.2f}"))

    def _request_preview(self, _event=None):
        if self.preview_timer:
            self.window.after_cancel(self.preview_timer)
        self.preview_timer = self.window.after(50, self._draw_preview)

    def _draw_preview(self):
        self.preview_timer = None
        canvas = self.canvas
        w, h = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
        canvas.delete("all")
        if self.preview is None:
            # Framing marks keep the waiting viewport legible on a dark display.
            for x, y, dx, dy in [(12, 12, 1, 1), (w-12, 12, -1, 1),
                                 (12, h-12, 1, -1), (w-12, h-12, -1, -1)]:
                canvas.create_line(x+dx*18, y, x, y, x, y+dy*18, fill=MUTED)
            canvas.create_text(w/2, h/2, text="等待输入影像", fill=PHOSPHOR,
                               font=("Microsoft YaHei UI", 13))
            self.photo = None
            return
        image = self.preview.copy()
        image.thumbnail((w, h), Image.Resampling.BILINEAR)
        self.photo = ImageTk.PhotoImage(image, master=self.window)
        canvas.create_image(w/2, h/2, image=self.photo)

    def stop(self):
        self.stop_event.set()
        self.stop_button.configure(state="disabled")
        self.status.set("等待当前图片写入完成…")

    def close(self):
        if self.busy:
            self.closing = True
            self.stop()
        else:
            self.window.destroy()


def run(root_dir, *, output_dir=None, conf=0.25, street=False):
    window = tk.Tk()
    Workstation(window, root_dir, output_dir, conf, street)
    window.mainloop()
    return 0

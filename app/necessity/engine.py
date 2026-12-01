"""存在必要性引擎。

推理链（每一步都是统计猜测，全部写入 JSON 日志）：
    1. YOLO11n 检测画面中的 person 及其他 COCO 物体
    2. CLIP ViT-B/32 对整张画面做场景判定
    3. CLIP 对每个 person 裁剪图做职业判定，与场景概率按 7:3 合成
    4. 按职业编码查两套数据库，得到“存在必要性”：
         N_FO  = 1 − Frey & Osborne (2013) 的计算机化概率
         N_GPT = 1 − Eloundou et al. (2023) 中 GPT-4 评定的 β 暴露度
       非劳动场景（通勤、逛街等）无法指派职业，改用全部职业的算术平均值
"""
import csv
import datetime as _dt
from functools import lru_cache
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

import dfy_runtime
from .occupations import as_dicts

COCO = ["person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
        "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog",
        "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella",
        "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball", "kite",
        "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket", "bottle",
        "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
        "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch", "potted plant",
        "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone",
        "microwave", "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors",
        "teddy bear", "hair drier", "toothbrush"]

CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
VERSION = "1.1.0"
# 街景行人精确模式的 person 下限：YOLO11n + 本引擎的 Pillow letterbox，在 Penn-Fudan 上用 tools/fit_detection.py
# 拟合（FudanPed 拟合、PennPed 留出评估）。Cetus / Sextans 用 YOLO11s 和 OpenCV 式缩放，校准值是 0.81，两者不通用。
# 2026-12 用 dfy_runtime 复核：0.75，留出 F1 0.832 → 0.931（误检 105 → 8）。通用 coco128 拟合出 0.20 但留出 F1
# 反而略降（0.640 → 0.637），所以普通模式保持 0.25。
STREET_PERSON_CONF = 0.75

RED = (230, 40, 40)
GREY = (170, 170, 170)


@lru_cache(maxsize=32)
def _font(size):
    for p in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
              "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


class Engine:
    def __init__(self, root, conf=0.25, iou=0.45, show_objects=True):
        self.root = root
        self.conf = conf
        self.iou = iou
        self.show_objects = show_objects
        self.person_floor = 0.0
        self.model_dir = os.environ.get("FORNAX_MODEL_DIR") or os.path.join(root, "models")
        self.yolo = None
        self.clip = None
        data = os.path.join(root, "app", "data")
        self.text = np.load(os.path.join(data, "text_embeds.npy"))
        ids = json.load(open(os.path.join(data, "text_classes.json"), encoding="utf-8"))
        occ = {o["id"]: o for o in as_dicts()}
        self.classes = [occ[i] for i in ids]
        self._load_scores(data)

    def _session(self, filename):
        # CPU on every machine: the int8 CLIP has no fast DirectML kernels and YOLO11n is already ~0.1 s on an
        # L480. Threads follow the performance cores (dfy_runtime); 8 crops per call is the measured optimum.
        return dfy_runtime.Model(os.path.join(self.model_dir, filename), allow_gpu=False, cpu_batch=8)

    # ------------------------------------------------------------------ 数据库
    def _load_scores(self, data):
        fo = {}
        with open(os.path.join(data, "frey_osborne_2013.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                fo[r["soc2010"]] = (float(r["probability"]), r["occupation"])
        el = {}
        with open(os.path.join(data, "eloundou_2023_occ_level.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                el[r["O*NET-SOC Code"]] = (float(r["dv_rating_beta"]), float(r["human_rating_beta"]), r["Title"])
        self.fo, self.el = fo, el
        self.fo_mean = float(np.mean([v[0] for v in fo.values()]))
        self.el_mean = float(np.mean([v[0] for v in el.values()]))

    def scores_for(self, c):
        if not c["work"]:
            return {
                "fo_occupation": "全部 702 个职业平均", "fo_p": round(self.fo_mean, 4),
                "N_FO": round(1 - self.fo_mean, 4),
                "el_occupation": f"全部 {len(self.el)} 个职业平均", "el_beta_gpt4": round(self.el_mean, 4),
                "N_GPT": round(1 - self.el_mean, 4), "assigned": False,
            }
        p, fo_name = self.fo[c["fo_soc"]]
        b, bh, el_name = self.el[c["el_onet"]]
        return {"fo_soc": c["fo_soc"], "fo_occupation": fo_name, "fo_p": p, "N_FO": round(1 - p, 4),
                "el_onet": c["el_onet"], "el_occupation": el_name, "el_beta_gpt4": round(b, 4),
                "el_beta_human": round(bh, 4), "N_GPT": round(1 - b, 4), "assigned": True}

    # ------------------------------------------------------------------ YOLO
    def detect(self, img):
        w0, h0 = img.size
        s = 640 / max(w0, h0)
        nw, nh = max(1, round(w0 * s)), max(1, round(h0 * s))
        canvas = Image.new("RGB", (640, 640), (114, 114, 114))
        px, py = (640 - nw) // 2, (640 - nh) // 2
        canvas.paste(img.resize((nw, nh), Image.BILINEAR), (px, py))
        x = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
        if self.yolo is None:
            self.yolo = self._session("yolo11n.onnx")
        out = self.yolo.run(None, {self.yolo.get_inputs()[0].name: x})[0][0].T  # (8400, 84)
        cls_scores = out[:, 4:]
        cls = cls_scores.argmax(1)
        conf = cls_scores.max(1)
        keep = (conf >= self.conf) & ((cls != 0) | (conf >= self.person_floor))
        boxes, conf, cls = out[keep, :4], conf[keep], cls[keep]
        xyxy = np.stack([boxes[:, 0] - boxes[:, 2] / 2, boxes[:, 1] - boxes[:, 3] / 2,
                         boxes[:, 0] + boxes[:, 2] / 2, boxes[:, 1] + boxes[:, 3] / 2], 1)
        xyxy[:, [0, 2]] = (xyxy[:, [0, 2]] - px) / s
        xyxy[:, [1, 3]] = (xyxy[:, [1, 3]] - py) / s
        xyxy[:, [0, 2]] = xyxy[:, [0, 2]].clip(0, w0)
        xyxy[:, [1, 3]] = xyxy[:, [1, 3]].clip(0, h0)
        dets = []
        for c in np.unique(cls):
            idx = np.where(cls == c)[0]
            for i in _nms(xyxy[idx], conf[idx], self.iou):
                j = idx[i]
                dets.append({"cls": COCO[int(c)], "conf": float(conf[j]), "box": [float(v) for v in xyxy[j]]})
        dets.sort(key=lambda d: -d["conf"])
        return dets

    # ------------------------------------------------------------------ CLIP
    def _clip_prep(self, img):
        w, h = img.size
        s = 224 / min(w, h)
        # Request only the central region required by CLIP, including the
        # half-pixel offset from its rounded resize and integer center crop.
        nw, nh = max(224, round(w * s)), max(224, round(h * s))
        left, top = (nw - 224) // 2, (nh - 224) // 2
        box = (left * w / nw, top * h / nh, (left + 224) * w / nw, (top + 224) * h / nh)
        if max(nw, nh) > 2048:
            im = img.resize((224, 224), Image.Resampling.BICUBIC, box=box)
        else:
            resized = img.resize((nw, nh), Image.Resampling.BICUBIC)
            im = resized.crop((left, top, left + 224, top + 224))
        a = np.asarray(im, dtype=np.float32) / 255.0
        return ((a - CLIP_MEAN) / CLIP_STD).transpose(2, 0, 1)

    def classify(self, imgs):
        if self.clip is None:
            self.clip = self._session("clip_vitb32_visual_int8.onnx")
        output = self.clip.get_outputs()[0].name
        e = self.clip.run_batched(output, "pixel_values", [self._clip_prep(i) for i in imgs])
        e = e / np.linalg.norm(e, axis=1, keepdims=True)
        logits = 100.0 * e @ self.text.T
        logits -= logits.max(1, keepdims=True)
        p = np.exp(logits)
        return p / p.sum(1, keepdims=True)

    # ------------------------------------------------------------------ 主流程
    def analyze(self, path):
        with Image.open(path) as source:
            img = ImageOps.exif_transpose(source)
            if img.mode != "RGB":
                img = img.convert("RGB")
        w, h = img.size
        dets = self.detect(img)
        persons = [d for d in dets if d["cls"] == "person"]
        objects = [d for d in dets if d["cls"] != "person"]

        scene_p = self.classify([img])[0]
        scene_i = int(scene_p.argmax())
        scene = self.classes[scene_i]

        people = []
        if persons:
            work_mask = np.array([0.0 if c["id"] == "empty" else 1.0 for c in self.classes])
            crops = []
            for d in persons:
                x0, y0, x1, y1 = d["box"]
                bw, bh = x1 - x0, y1 - y0
                cx0, cy0 = max(0, x0 - 0.25 * bw), max(0, y0 - 0.15 * bh)
                cx1, cy1 = min(w, x1 + 0.25 * bw), min(h, y1 + 0.15 * bh)
                crops.append(img.crop((int(cx0), int(cy0), max(int(cx0) + 2, int(cx1)), max(int(cy0) + 2, int(cy1)))))
            for d, cp in zip(persons, self.classify(crops)):            # 8 crops per CPU call
                p = 0.7 * cp + 0.3 * scene_p
                p = p * work_mask
                p = p / p.sum()
                i = int(p.argmax())
                c = self.classes[i]
                top3 = [{"id": self.classes[k]["id"], "zh": self.classes[k]["zh"], "p": round(float(p[k]), 4)}
                        for k in np.argsort(-p)[:3]]
                people.append({"person_conf": round(d["conf"], 4), "box": [round(v, 1) for v in d["box"]],
                               "occupation": c["id"], "occupation_zh": c["zh"],
                               "occupation_p": round(float(p[i]), 4), "top3": top3, **self.scores_for(c)})

        result = {
            "file": os.path.basename(path), "size": [w, h],
            "time": _dt.datetime.now().isoformat(timespec="seconds"),
            "engine": {"version": VERSION, "detector": "YOLO11n (COCO, ONNX)",
                       "classifier": "CLIP ViT-B/32 openai (ONNX int8)",
                       "conf_threshold": self.conf, "person_threshold": max(self.person_floor, self.conf), "iou_threshold": self.iou},
            "max_person_conf": round(max([d["conf"] for d in persons], default=0.0), 4),
            "person_count": len(persons),
            "scene": {"id": scene["id"], "zh": scene["zh"], "p": round(float(scene_p[scene_i]), 4),
                      "top3": [{"id": self.classes[k]["id"], "zh": self.classes[k]["zh"],
                                "p": round(float(scene_p[k]), 4)} for k in np.argsort(-scene_p)[:3]]},
            "people": people,
            "objects": [{"cls": d["cls"], "conf": round(d["conf"], 4), "box": [round(v, 1) for v in d["box"]]}
                        for d in objects[:30]],
        }
        if people:
            result["mean_N_FO"] = round(float(np.mean([q["N_FO"] for q in people])), 4)
            result["mean_N_GPT"] = round(float(np.mean([q["N_GPT"] for q in people])), 4)
        return img, result

    # ------------------------------------------------------------------ HUD
    def render(self, img, r, *, inplace=False):
        im = img if inplace else img.copy()
        W, H = im.size
        k = max(W, H) / 1600.0
        dr = ImageDraw.Draw(im)
        f_s, f_m, f_l = _font(max(12, int(17 * k))), _font(max(14, int(21 * k))), _font(max(18, int(30 * k)))
        lw = max(2, int(3 * k))

        if self.show_objects:
            for o in r["objects"]:
                x0, y0, x1, y1 = o["box"]
                dr.rectangle([x0, y0, x1, y1], outline=GREY, width=max(1, lw - 1))
                _label(dr, (x0, y0), f"{o['cls']}: {o['conf']:.2f}", f_s, GREY, (0, 0, 0))

        for q in r["people"]:
            x0, y0, x1, y1 = q["box"]
            dr.rectangle([x0, y0, x1, y1], outline=RED, width=lw)
            lines = [f"person: {q['person_conf']:.2f}",
                     f"职业推断: {q['occupation_zh']} ({q['occupation_p']:.2f})",
                     f"存在必要性  FO {q['N_FO']:.2f} | GPT {q['N_GPT']:.2f}"]
            if not q["assigned"]:
                lines.append("非劳动状态 · 以全部职业平均计")
            _label_block(dr, (x0, y0), lines, f_s, RED, (255, 255, 255))

        pad = int(18 * k)
        head = ["PROJECT // 存在必要性  v" + VERSION,
                f"FILE   {r['file']}",
                f"PERSON {r['person_count']}   MAX CONF {r['max_person_conf']:.2f}",
                f"SCENE  {r['scene']['zh']} ({r['scene']['p']:.2f})"]
        if r["people"]:
            head.append(f"MEAN NECESSITY   FO {r['mean_N_FO']:.2f}   GPT {r['mean_N_GPT']:.2f}")
        else:
            head.append("person: 0.00   存在必要性: 不适用")
        head.append(r["time"])
        _label_block(dr, (pad, pad), head, f_m, (0, 0, 0), (255, 255, 255), alpha_box=True, top=True)

        foot = "N_FO = 1 − Frey & Osborne (2013) 计算机化概率   ·   N_GPT = 1 − Eloundou et al. (2023) GPT-4 评定 β 暴露度"
        tw = dr.textlength(foot, font=f_s)
        dr.rectangle([0, H - int(34 * k), W, H], fill=(0, 0, 0))
        dr.text(((W - tw) / 2, H - int(28 * k)), foot, font=f_s, fill=(220, 220, 220))
        if not r["people"]:
            msg = "person: 0.00"
            tw = dr.textlength(msg, font=f_l)
            dr.text(((W - tw) / 2, H / 2), msg, font=f_l, fill=RED)
        return im

    def process(self, path, out_dir):
        img, r = self.analyze(path)
        hud = self.render(img, r, inplace=True)
        stem = os.path.splitext(os.path.basename(path))[0]
        os.makedirs(out_dir, exist_ok=True)
        jp = os.path.join(out_dir, stem + "_必要性.jpg")
        hud.save(jp, quality=92)
        with open(os.path.join(out_dir, stem + "_必要性.json"), "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2)
        r["hud_path"] = jp
        return r


def _nms(b, s, thr):
    order = s.argsort()[::-1]
    keep = []
    area = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    while order.size:
        i = order[0]
        keep.append(i)
        xx0 = np.maximum(b[i, 0], b[order[1:], 0]); yy0 = np.maximum(b[i, 1], b[order[1:], 1])
        xx1 = np.minimum(b[i, 2], b[order[1:], 2]); yy1 = np.minimum(b[i, 3], b[order[1:], 3])
        inter = np.clip(xx1 - xx0, 0, None) * np.clip(yy1 - yy0, 0, None)
        iou = inter / (area[i] + area[order[1:]] - inter + 1e-9)
        order = order[1:][iou < thr]
    return keep


def _label(dr, xy, text, font, bg, fg):
    x, y = xy
    tw = dr.textlength(text, font=font)
    th = font.size + 6 if hasattr(font, "size") else 14
    y = max(0, y - th)
    x = max(0, min(x, dr.im.size[0] - tw - 8))
    dr.rectangle([x, y, x + tw + 8, y + th], fill=bg)
    dr.text((x + 4, y + 2), text, font=font, fill=fg)


def _label_block(dr, xy, lines, font, bg, fg, alpha_box=False, top=False):
    x, y = xy
    W = dr.im.size[0]
    lh = (font.size if hasattr(font, "size") else 12) + 8
    tw = max(dr.textlength(t, font=font) for t in lines)
    hgt = lh * len(lines) + 6
    if not top:
        y = max(0, y - hgt)
    x = max(0, min(x, W - tw - 14))
    dr.rectangle([x, y, x + tw + 14, y + hgt], fill=bg)
    for i, t in enumerate(lines):
        dr.text((x + 7, y + 4 + i * lh), t, font=font, fill=fg)

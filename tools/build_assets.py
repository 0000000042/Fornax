"""在开发机上运行一次：导出 ONNX 模型、预计算 CLIP 文本向量。
运行环境：Linux / Windows 均可，依赖见 tools/requirements-export.txt（torch、open_clip_torch、ultralytics、onnx、
onnxslim、onnxruntime），建议装在单独的虚拟环境里：

    python -m pip install -r tools/requirements-export.txt
    python tools/build_assets.py

产物：
    models/yolo11n.onnx
    models/clip_vitb32_visual_int8.onnx
    app/data/text_embeds.npy, app/data/text_classes.json
"""
import json
import os
import sys

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
from necessity.occupations import as_dicts  # noqa: E402

MODELS = os.path.join(ROOT, "models")
DATA = os.path.join(ROOT, "app", "data")
os.makedirs(MODELS, exist_ok=True)


def export_yolo():
    from ultralytics import YOLO
    m = YOLO("yolo11n.pt")
    path = m.export(format="onnx", imgsz=640, opset=17, simplify=True, dynamic=False)
    os.replace(path, os.path.join(MODELS, "yolo11n.onnx"))


def export_clip_and_text():
    import open_clip
    from onnxruntime.quantization import QuantType, quantize_dynamic

    model, _, _ = open_clip.create_model_and_transforms("ViT-B-32", pretrained="openai")
    model.eval()
    tok = open_clip.get_tokenizer("ViT-B-32")

    class Visual(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, x):
            f = self.m.encode_image(x)
            return f / f.norm(dim=-1, keepdim=True)

    fp32 = os.path.join(MODELS, "clip_vitb32_visual_fp32.onnx")
    torch.onnx.export(Visual(model), torch.randn(1, 3, 224, 224), fp32,
                      input_names=["pixel_values"], output_names=["image_embeds"],
                      dynamic_axes={"pixel_values": {0: "n"}, "image_embeds": {0: "n"}},
                      opset_version=17, dynamo=False)
    quantize_dynamic(fp32, os.path.join(MODELS, "clip_vitb32_visual_int8.onnx"),
                     weight_type=QuantType.QUInt8)
    os.remove(fp32)

    classes = as_dicts()
    embeds = []
    with torch.no_grad():
        for c in classes:
            t = model.encode_text(tok([f"a photo of {p}" for p in c["prompts"]]))
            t = t / t.norm(dim=-1, keepdim=True)
            m = t.mean(0)
            embeds.append((m / m.norm()).numpy())
    np.save(os.path.join(DATA, "text_embeds.npy"), np.stack(embeds).astype(np.float32))
    with open(os.path.join(DATA, "text_classes.json"), "w", encoding="utf-8") as f:
        json.dump([c["id"] for c in classes], f, ensure_ascii=False)


if __name__ == "__main__":
    export_yolo()
    export_clip_and_text()
    print("done")

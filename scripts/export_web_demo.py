"""Export the frozen model for the browser demo (static Hugging Face Space).

Hugging Face now charges for Gradio Spaces, so the public demo is a static page
that runs the model in the visitor's browser with onnxruntime-web. This script:

1. loads the selected checkpoint (results/selection.json);
2. wraps it so the ONNX graph returns class logits *and* one class-activation
   map per class;
3. exports app/web/model.onnx and app/web/meta.json, copies the example images;
4. checks that ONNX Runtime reproduces the PyTorch probabilities and the
   gradient-based Grad-CAM used by app/app.py.

Why the CAM is exact: torchvision's EfficientNet-B0 head is
``features -> global average pool -> dropout -> linear``, so (in eval mode) for
class c the gradient of the logit with respect to feature map A_k at any
location is W[c, k] / (H * W). Grad-CAM's channel weight is the spatial mean of
that gradient, i.e. W[c, k] / (H * W), so Grad-CAM = ReLU(sum_k W[c, k] A_k)
up to a positive constant, which is removed by min-max normalisation. The
export therefore computes CAMs in the forward pass; no gradients are needed in
the browser.

Run:  .venv/bin/python scripts/export_web_demo.py

AI-assistance disclosure: drafted with an AI coding assistant (Claude) and
reviewed by the team; see README "AI assistance".
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch import nn

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "app" / "web"
sys.path.insert(0, str(ROOT / "app"))


class WebModel(nn.Module):
    """Returns (logits, cams) where cams[c] = sum_k W[c, k] * A_k."""

    def __init__(self, model: nn.Module):
        super().__init__()
        if not isinstance(model.classifier[-1], nn.Linear) or len(model.classifier) != 2:
            raise ValueError("Exact CAM needs a pooled features -> dropout -> linear head (EfficientNet-B0).")
        self.features = model.features
        self.linear = model.classifier[-1]

    def forward(self, pixels: torch.Tensor):
        maps = self.features(pixels)                     # (1, K, 7, 7)
        logits = self.linear(maps.mean(dim=(2, 3)))      # same as avgpool + flatten + linear (eval)
        cams = torch.einsum("ck,bkhw->bchw", self.linear.weight, maps)
        return logits, cams


def main() -> None:
    import app as demo  # noqa: E402  (loads the frozen model exactly as the Gradio app does)

    WEB.mkdir(parents=True, exist_ok=True)
    wrapper = WebModel(demo.MODEL).eval()
    size = demo.SIZE
    dummy = torch.zeros(1, 3, size, size)
    target = WEB / "model.onnx"
    torch.onnx.export(wrapper, (dummy,), target, input_names=["pixels"], output_names=["logits", "cams"],
                      opset_version=18, dynamo=True, external_data=False)

    selection = json.loads((ROOT / "results/selection.json").read_text())
    meta = {
        "experiment": demo.CHECKPOINT["experiment"]["id"],
        "model": demo.CHECKPOINT["config"]["model"],
        "classes": demo.CLASSES,
        "names": [demo.NAMES.get(c, c) for c in demo.CLASSES],
        "image_size": size,
        "mean": demo.CHECKPOINT["mean"],
        "std": demo.CHECKPOINT["std"],
        "low_confidence": demo.LOW_CONFIDENCE,
        "checkpoint_sha256": selection["checkpoint_sha256"],
        "onnx_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    }
    (WEB / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")

    examples = WEB / "examples"
    examples.mkdir(exist_ok=True)
    for path in sorted((ROOT / "app/examples").glob("*")):
        shutil.copy2(path, examples / path.name)
    (WEB / "examples.json").write_text(json.dumps(sorted(p.name for p in examples.glob("*.jpg")), indent=2) + "\n")

    verify(target, demo)
    print(f"wrote {target.relative_to(ROOT)} ({target.stat().st_size / 1e6:.1f} MB), meta.json, examples/")


def verify(target: Path, demo) -> None:
    """ONNX Runtime must match PyTorch probabilities and the app's Grad-CAM."""
    import onnxruntime as ort

    session = ort.InferenceSession(str(target), providers=["CPUExecutionProvider"])
    for path in sorted((ROOT / "app/examples").glob("*.jpg")):
        pixels = demo.preprocess(Image.open(path))
        tensor = ((torch.from_numpy(pixels).permute(2, 0, 1).float() / 255 - demo.MEAN) / demo.STD).unsqueeze(0)
        logits, cams = session.run(None, {"pixels": tensor.numpy()})
        probs = np.exp(logits[0] - logits[0].max())
        probs /= probs.sum()
        top = int(probs.argmax())
        cam = np.maximum(cams[0, top], 0)
        cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)

        reference = torch.softmax(demo.MODEL(tensor), dim=1)[0].detach().numpy()
        demo.MODEL.zero_grad(set_to_none=True)
        tensor.requires_grad_(True)
        out = demo.MODEL(tensor)
        out[0, top].backward()
        weights = demo._store["gradients"].mean(dim=(2, 3), keepdim=True)
        grad_cam = torch.relu((weights * demo._store["activations"]).sum(dim=1))[0].detach().numpy()
        grad_cam = (grad_cam - grad_cam.min()) / (grad_cam.max() - grad_cam.min() + 1e-8)

        prob_gap = float(np.abs(probs - reference).max())
        cam_gap = float(np.abs(cam - grad_cam).max())
        print(f"{path.name:40s} top={demo.CLASSES[top]:24s} max|dp|={prob_gap:.2e} max|dcam|={cam_gap:.2e}")
        if prob_gap > 1e-4 or cam_gap > 1e-3:
            raise SystemExit("ONNX export does not match the PyTorch model")


if __name__ == "__main__":
    main()

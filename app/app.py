"""PlantGuard demo: leaf-disease screening with Grad-CAM (Gradio).

Run locally from the repository root::

    python app/app.py                      # uses app/model.pt, else models/<selected>/best.pt

The same file runs unchanged on Hugging Face Spaces (see app/README.md).
The app is self-contained (torch, torchvision, gradio, Pillow, matplotlib) so
the Space does not need the rest of the repository.
"""

from __future__ import annotations

import json
from pathlib import Path

import gradio as gr
import numpy as np
import torch
from matplotlib import colormaps
from PIL import Image, ImageOps
from torch import nn
from torch.nn import functional as F
from torchvision import models

HERE = Path(__file__).resolve().parent
LOW_CONFIDENCE = 0.60
NAMES = {
    "Apple___Apple_scab": "Apple - apple scab",
    "Grape___Black_rot": "Grape - black rot",
    "Potato___Early_blight": "Potato - early blight",
    "Potato___Late_blight": "Potato - late blight",
    "Tomato___Early_blight": "Tomato - early blight",
    "Tomato___Late_blight": "Tomato - late blight",
}
DISCLAIMER = (
    "**Screening aid only - not an agricultural diagnosis.** The model knows six diseases and "
    "**has no 'healthy' class**: every photo, even a healthy leaf or a non-plant image, is forced "
    "into one of the six. Confirm any result with a qualified expert before acting on it."
)


def find_checkpoint() -> Path:
    """Prefer app/model.pt (deployment); else the frozen selected model in the repo."""
    if (HERE / "model.pt").exists():
        return HERE / "model.pt"
    selection = HERE.parent / "results/selection.json"
    if selection.exists():
        return HERE.parent / json.loads(selection.read_text())["checkpoint"]
    raise FileNotFoundError("No model found: copy a checkpoint to app/model.pt")


def load_model(path: Path) -> tuple[nn.Module, dict]:
    checkpoint = torch.load(path, map_location="cpu", weights_only=False)
    name = checkpoint["config"]["model"]
    model = getattr(models, name)(weights=None)
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(checkpoint["classes"]))
    model.load_state_dict(checkpoint["state_dict"])
    return model.eval(), checkpoint


MODEL, CHECKPOINT = load_model(find_checkpoint())
CLASSES = CHECKPOINT["classes"]
MEAN = torch.tensor(CHECKPOINT["mean"]).view(3, 1, 1)
STD = torch.tensor(CHECKPOINT["std"]).view(3, 1, 1)
SIZE = CHECKPOINT["image_size"]

# Grad-CAM hooks on the last convolutional block.
_store: dict[str, torch.Tensor] = {}


def _forward_hook(module, inputs, output):
    _store["activations"] = output
    output.register_hook(lambda gradient: _store.__setitem__("gradients", gradient))


MODEL.features[-1].register_forward_hook(_forward_hook)


def preprocess(image: Image.Image) -> np.ndarray:
    """Same recipe as training: EXIF-orient, RGB, aspect-preserving pad to 224."""
    image = ImageOps.exif_transpose(image).convert("RGB")
    padded = ImageOps.pad(image, (SIZE, SIZE), method=Image.Resampling.LANCZOS, color=(0, 0, 0))
    return np.array(padded, dtype=np.uint8)


def predict(image: Image.Image):
    if image is None:
        return {}, None, "Upload a leaf photo to start."
    pixels = preprocess(image)
    tensor = ((torch.from_numpy(pixels).permute(2, 0, 1).float() / 255 - MEAN) / STD).unsqueeze(0)
    tensor.requires_grad_(True)
    MODEL.zero_grad(set_to_none=True)
    logits = MODEL(tensor)
    probabilities = torch.softmax(logits, dim=1)[0].detach().numpy()
    top = int(probabilities.argmax())
    logits[0, top].backward()
    weights = _store["gradients"].mean(dim=(2, 3), keepdim=True)
    cam = F.relu((weights * _store["activations"]).sum(dim=1, keepdim=True))
    cam = F.interpolate(cam, size=(SIZE, SIZE), mode="bilinear", align_corners=False)[0, 0].detach().numpy()
    cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)
    heat = colormaps["jet"](cam)[..., :3] * 255
    blended = Image.fromarray((0.55 * pixels + 0.45 * heat).clip(0, 255).astype(np.uint8))

    ranked = {NAMES.get(name, name): float(p) for name, p in zip(CLASSES, probabilities)}
    confidence = float(probabilities[top])
    if confidence < LOW_CONFIDENCE:
        note = (f"**Low confidence ({confidence:.0%}).** The photo may show a disease outside the six "
                "supported classes, a healthy leaf, or poor lighting/framing. Treat this as inconclusive.")
    else:
        note = f"Most likely **{NAMES.get(CLASSES[top], CLASSES[top])}** ({confidence:.0%})."
    note += ("\n\nHeat map: red areas influenced the prediction most. If red sits on the background "
             "rather than the lesions, be sceptical of the result.")
    return ranked, blended, note


examples = sorted(str(path) for path in (HERE / "examples").glob("*.jpg")) if (HERE / "examples").exists() else None

with gr.Blocks(title="PlantGuard leaf-disease screening") as demo:
    gr.Markdown("# PlantGuard: leaf-disease screening\n"
                f"{CHECKPOINT['experiment']['id']} - {CHECKPOINT['config']['model']} fine-tuned on "
                "PlantVillage + PlantDoc. Supported: " + ", ".join(NAMES.get(c, c) for c in CLASSES) + ".")
    gr.Markdown(DISCLAIMER)
    with gr.Row():
        with gr.Column():
            photo = gr.Image(type="pil", label="Leaf photo")
            button = gr.Button("Screen leaf", variant="primary")
        with gr.Column():
            label = gr.Label(num_top_classes=3, label="Top predictions")
            heatmap = gr.Image(label="Grad-CAM (model attention)")
            message = gr.Markdown()
    button.click(predict, inputs=photo, outputs=[label, heatmap, message])
    if examples:
        gr.Examples(examples, inputs=photo)
    gr.Markdown("AAI-521 Team 6 course project. Model trained on PlantVillage (CC BY-SA 3.0) and "
                "PlantDoc (CC BY 4.0) images.")

if __name__ == "__main__":
    demo.launch()

"""Grad-CAM heat maps for EfficientNet-B0 and MobileNetV3-Small.

Grad-CAM (Selvaraju et al., 2017) weights the feature maps A^k of the last
convolutional block by the spatially averaged gradient of the class score y^c:

    alpha_k^c = (1 / Z) * sum_{i,j} d y^c / d A^k_{ij}
    L^c       = ReLU( sum_k alpha_k^c * A^k )

The map is up-sampled to the input size and scaled to [0, 1]. Heat maps are a
qualitative review aid: they show which regions influenced the score, not
proof of the model's reasoning or a diagnosis.
"""

from __future__ import annotations

import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.nn import functional as F

from .modeling import make_transform


class GradCAM:
    def __init__(self, model: nn.Module, layer: nn.Module | None = None) -> None:
        self.model = model.eval()
        self.layer = layer if layer is not None else model.features[-1]  # last conv block
        self.activations = self.gradients = None
        self.layer.register_forward_hook(self._save_activation)

    def _save_activation(self, module, inputs, output) -> None:
        self.activations = output
        output.register_hook(self._save_gradient)

    def _save_gradient(self, gradient) -> None:
        self.gradients = gradient

    def __call__(self, image: np.ndarray, class_index: int | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Return (heat map HxW in [0,1], class probabilities) for one RGB uint8 image."""
        device = next(self.model.parameters()).device
        tensor = make_transform(False)(torch.from_numpy(np.array(image)).permute(2, 0, 1)).unsqueeze(0).to(device)
        tensor.requires_grad_(True)
        self.model.zero_grad(set_to_none=True)
        logits = self.model(tensor)
        probabilities = torch.softmax(logits, dim=1)[0].detach().cpu().numpy()
        target = int(probabilities.argmax()) if class_index is None else class_index
        logits[0, target].backward()
        weights = self.gradients.mean(dim=(2, 3), keepdim=True)
        cam = F.relu((weights * self.activations).sum(dim=1, keepdim=True))
        cam = F.interpolate(cam, size=image.shape[:2], mode="bilinear", align_corners=False)[0, 0]
        cam = cam.detach().cpu().numpy()
        cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)
        return cam, probabilities


def overlay(image: np.ndarray, cam: np.ndarray, alpha: float = 0.45) -> Image.Image:
    """Blend a jet-coloured heat map over the RGB image."""
    from matplotlib import colormaps
    heat = (colormaps["jet"](cam)[..., :3] * 255).astype(np.uint8)
    blended = (1 - alpha) * image.astype(np.float32) + alpha * heat.astype(np.float32)
    return Image.fromarray(blended.clip(0, 255).astype(np.uint8))


def padding_attention(image: np.ndarray, cam: np.ndarray) -> float:
    """Share of heat-map mass on the black letterbox padding (a background proxy)."""
    padding = image.max(axis=2) == 0
    return float(cam[padding].sum() / (cam.sum() + 1e-8))

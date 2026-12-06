---
title: PlantGuard Leaf Disease Screening
emoji: 🌿
colorFrom: green
colorTo: yellow
sdk: static
app_file: index.html
pinned: false
license: cc-by-sa-4.0
short_description: Six-class leaf-disease screening with Grad-CAM (AAI-521)
---

# PlantGuard: leaf-disease screening demo

This is the demo for the AAI-521 Team 6 final project, built by Vivek Shivaram, Smriti Shikha and Vivek Singh. The model runs entirely in your browser (ONNX Runtime Web), so photos are never uploaded. Upload a leaf photo to get:

- the three most likely diseases, with probabilities
- a Grad-CAM heat map showing which image regions drove the prediction (computed exactly from the final layer's class weights, which equals Grad-CAM for this network)

**Supported classes:**
- apple scab
- grape black rot
- potato early blight
- potato late blight
- tomato early blight
- tomato late blight

**Limitations:**
- There is **no healthy class**, so every image is assigned one of the six diseases.
- Predictions below 60% confidence are reported as inconclusive.

**This is a screening aid, not an agricultural diagnosis.**

The model is an ImageNet-pretrained CNN, fine-tuned on PlantVillage (Hughes & Salathé, 2015; CC BY-SA 3.0) and PlantDoc (Singh et al., 2020; CC BY 4.0) images. The example images are PlantVillage test images (CC BY-SA 3.0). PlantDoc web photos are not used as examples because some carry stock-photo watermarks. Code, training details and evaluation are in the project repository: https://github.com/vivekshivaram/plantguard-multisource-ai

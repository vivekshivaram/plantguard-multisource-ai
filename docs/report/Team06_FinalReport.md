```{=latex}
\begin{titlepage}
\thispagestyle{fancy}
\centering
\vspace*{1.6in}
{\bfseries From Laboratory to Field: Cross-Source Transfer Learning for Six-Class Leaf-Disease Recognition\par}
\vspace{0.5in}
Team 6: Vivek Shivaram, Smriti Shikha, and Vivek Singh\par
Shiley-Marcos School of Engineering, University of San Diego\par
AAI-521: Applied Computer Vision for AI\par
Rajesh Soni\par
December 8, 2026\par
\vfill
\end{titlepage}
\setcounter{page}{2}
\begin{center}\textbf{From Laboratory to Field: Cross-Source Transfer Learning for Six-Class Leaf-Disease Recognition}\end{center}
```

# Introduction

Plant diseases and pests destroy an estimated 17–30% of the world's five main food crops (Savary et al., 2019). A phone app that recognises a disease from a photo of a leaf could help farmers act early.

Deep learning models already reach over 99% accuracy on the popular PlantVillage dataset (Mohanty et al., 2016). That number is misleading: PlantVillage photos show one leaf on a plain background, while field photos show soil, hands, many leaves and blur, and models trained on lab photos often fail on them (Wei et al., 2024).

**Problem and question.** We want a model that names the disease in a leaf photo correctly *even when the photo comes from a different source than the training photos*. The computer-vision part is learning what the disease itself looks like (the colour, shape and texture of the spots) rather than the background.

Our main question: does adding real-world photos from the PlantDoc dataset (Singh et al., 2020) to the lab photos make the model better on new web photos from a third dataset, PlantWild (Wei et al., 2024)? We also test random image changes during training ("augmentation") and a smaller, phone-friendly model. We use the six diseases found in all three datasets: apple scab, grape black rot, and early and late blight of potato and tomato.

# Data, Exploratory Analysis and Pre-Processing

**Data sources.**

- **PlantVillage** (Hughes & Salathé, 2015): lab photos, 256 × 256 pixels. It comes with its own train/test split and a file that tells which photos show the same leaf.
- **PlantDoc:** real-world photos collected from the web, with busy backgrounds.
- **PlantWild:** web photos checked by experts. A teammate picked 50 photos per disease at random (seed 42) before any model was trained.

We downloaded only the six diseases (6,719 PlantVillage and 578 PlantDoc photos; 105 MB instead of 4.3 GB) and checked every file's checksum. We followed each dataset's licence; PlantWild photos were used only for testing and are not republished.

**What we learned from exploring the data** (Notebook 01):

1. **The sources look very different.** Every PlantVillage photo is the same size, with one leaf in the centre. PlantDoc photos range from 115 to 5,760 pixels wide (typically 682 × 540) and show busy scenes.
2. **The sources are unbalanced.** PlantVillage has 5–20 times more photos per disease than PlantDoc.
3. **Some photos are copies, and some copies disagree.** We found duplicate photos using file fingerprints (hashes) and a "visual fingerprint" (perceptual hash) that also catches near-copies. In 32 duplicate groups (175 photos), the copies carry different disease labels, so some labels must be wrong.

The model learns its own features from the pixels; simple measured features (size, shape, blur, brightness, fingerprint) were used only to explore and split the data.

**Preparing the images.** Each photo is turned upright using its camera tag, converted to colour (RGB) and resized to 224 × 224 pixels. To avoid stretching the leaf, we keep the original shape and fill the empty space with black bars (Figure 3, Appendix B). Pixel values are scaled as in ImageNet, the data the models were first trained on. We did not remove dark, blurry or small photos (149 were flagged in the download), because real users will take such photos too. For augmentation, training photos are randomly cropped, flipped, rotated (up to 10°), recoloured and blurred, to imitate field conditions.

**Splitting without cheating.** If one copy of a photo (or another photo of the same leaf) is in training and another in testing, test scores look better than they really are. So we grouped related photos and kept each group on one side of the split:

- photos of the same PlantVillage leaf form a group; 990 photos with an unclear leaf ID were removed
- exact and near copies are grouped together, across both datasets
- groups whose copies disagree on the label (175 photos), and training copies of test photos (37), were removed

The datasets' own test photos became our test set. The rest went to training (85%) and validation (15%), and into three cross-validation folds, keeping the mix of sources and diseases even. Automatic checks confirmed that no photo, leaf or near-copy appears on both sides of any split (Appendix C). The final split is:

- **Training:** 4,257 photos (3,841 PlantVillage, 416 PlantDoc).
- **Validation:** 763 photos.
- **Test:** 1,075 photos (1,027 PlantVillage, 48 PlantDoc).
- **Outside test:** 268 PlantWild photos. We set aside 32 photos that matched photos in the other datasets.

# Modeling Methods

**Transfer learning.** About 4,000 photos is too few to train a deep network from scratch, so we start from networks already trained on 1.28 million everyday photos (ImageNet; Deng et al., 2009) and adapt them to leaves. We replace the last layer with a new 6-way output (one per disease) and train in two steps using PyTorch (Paszke et al., 2019):

1. **Warm-up:** 2 epochs (passes over the data) training only the new layer, at learning rate $10^{-3}$, so its random start cannot damage what the network already knows.
2. **Fine-tuning:** up to 8 more epochs training all layers, at a 10-times-smaller learning rate that slowly decreases.

We use the AdamW optimiser (Loshchilov & Hutter, 2019) with 32 photos per batch. We keep the epoch that scores best on the validation photos, and stop early if 3 epochs in a row bring no improvement.

**Models.**

- **EfficientNet-B0** (Tan & Le, 2019): 4.0 million parameters, built for high accuracy per size.
- **MobileNetV3-Small** (Howard et al., 2019): 1.5 million parameters, built to run fast on phones.

**Loss function.** To stop the model from favouring diseases with more photos, we weight the standard cross-entropy loss so that rare diseases count more:

$$\mathcal{L} = -\frac{1}{N}\sum_{i=1}^{N} w_{y_i}\,\log \frac{e^{z_{i,y_i}}}{\sum_{k} e^{z_{i,k}}}, \qquad w_k = \frac{N}{K\,n_k},$$

where $z_i$ are the model's scores for photo $i$, $K = 6$ diseases, and $n_k$ is the number of training photos of disease $k$. With these weights, every disease counts equally in total.

**Experiments.** Table 1 lists the experiments. Each changes one thing, and all are tested on the same photos.

Table: Experiments.

| ID | Training data | Model (size) | Augmentation | Training time | Question |
|---|---|---|---|---|---|
| E1 | PlantVillage | EfficientNet-B0 (4.0 M) | No | 19 min | Lab photos only (baseline) |
| E2 | PlantVillage + PlantDoc | EfficientNet-B0 (4.0 M) | No | 38 min$^a$ | Do real-world photos help? |
| E3 | PlantVillage + PlantDoc | EfficientNet-B0 (4.0 M) | Yes | 19 min | Does augmentation help more? |
| E4 | PlantVillage + PlantDoc | MobileNetV3-Small (1.5 M) | Yes | 5 min | What does a small model lose? |

*Note.* Trained on an Apple M1 laptop. $^a$Slowed by other programs using memory.

**Explaining predictions with Grad-CAM.** Grad-CAM (Selvaraju et al., 2017) draws a heat map of the image areas that pushed the model towards its answer. It weights each feature map $A^k$ of the last layer by how much it raises the disease score, $\alpha_k^c = \frac{1}{Z}\sum_{i,j}\partial y^c/\partial A^k_{ij}$, and shows $\mathrm{ReLU}(\sum_k \alpha_k^c A^k)$. For EfficientNet-B0 this equals the simpler class activation map, $\mathrm{ReLU}(\sum_k W_{ck}A^k)$ (Zhou et al., 2016). So our web demo can draw heat maps cheaply.

# Validation and Performance Metrics

We check the models in three ways:

1. **Three-fold cross-validation** on the 5,020 training and validation photos. The photos are split into three parts; each model is trained on two parts and tested on the third, three times. We chose the final model using only these scores, with a rule fixed *before* training: the highest average score wins, and near-ties (within 0.005) go to the higher PlantDoc score. The chosen model file was then locked and its fingerprint recorded (Appendix C).
2. **Test set:** the datasets' own test photos.
3. **Outside test:** the 268 PlantWild photos, scored only *once*, with the locked model. The other models were scored afterwards, only for comparison.

**Metrics.** For each disease, *precision* is the share of the model's guesses of that disease that are right, and *recall* is the share of photos of that disease that the model finds. *F1* combines the two. Our main measure is **macro F1**, the average F1 over the six diseases, so every disease counts equally however many photos it has. We also report accuracy. Scores are reported for each source separately, so the 1,027 lab photos cannot hide poor results on the 48 PlantDoc photos.

Because small test sets give uncertain scores, we report 95% confidence intervals from the bootstrap (Efron & Tibshirani, 1993): we re-draw the test photos at random 2,000 times, score each model on the same draws, and see how much the scores move.

# Results

Table 2 and Figure 1 show the results. Following our fixed rule, **E2 was chosen**: its cross-validation score (0.949) beat the next best by 0.031.

Table: Macro F1 scores. CV is the average ± spread over the three folds; brackets show the 95% confidence interval. PlantWild is E2's single official outside test; the other models were scored after E2 was locked, for comparison only.

| | Cross-validation | Test: PlantVillage | Test: PlantDoc | PlantWild |
|---|---|---|---|---|
| E1 | 0.918 ± 0.005 | 0.989 | 0.202 [0.12, 0.28] | 0.154 [0.12, 0.19] |
| **E2** | **0.949 ± 0.001** | 0.987 | 0.509 [0.36, 0.64] | **0.482 [0.41, 0.54]** |
| E3 | 0.898 ± 0.008 | 0.961 | 0.567 [0.41, 0.68] | 0.475 [0.41, 0.53] |
| E4 | 0.887 ± 0.007 | 0.961 | 0.588 [0.43, 0.72] | 0.419 [0.36, 0.48] |

![Macro F1 for each experiment on each evaluation set. Error bars on the cross-validation bars show the spread across folds.](../../results/figures/macro_f1_comparison.png){width=68%}

**Real-world training photos make the biggest difference.** The lab-only model (E1) scores 0.99 on lab photos but only 0.20 on PlantDoc and 0.15 on PlantWild. That is no better than random guessing, which would score about 0.17. Adding just 416 PlantDoc photos (E2):

- raises the PlantDoc score by 0.31 (95% CI 0.17 to 0.44)
- raises the PlantWild score by 0.33 (0.26 to 0.39)
- leaves the lab score unchanged (−0.002; −0.008 to 0.003)

**Augmentation (E3) and the small model (E4) did not beat E2.**

- In cross-validation they score 0.05–0.06 lower, and on the lab test photos 0.025 lower.
- On the 48 PlantDoc test photos they score higher, but the confidence intervals of the differences include zero (E3: −0.22 to 0.12; E4: −0.27 to 0.11), so this may be chance.
- On PlantWild, E3 ties with E2 and E4 is 0.063 lower.

So the small model gives up about 0.06 in score but is 2.6 times smaller and trains about 4 times faster.

# Discussion and Error Analysis

**Where the model goes wrong.** On the test set, the most common mistake is calling potato late blight "tomato late blight" (10 of 193 photos). The same organism, *Phytophthora infestans*, causes both, so the spots look alike and only the leaf shape tells the crops apart.

On PlantWild (Figure 5, Appendix B), the model finds 85% of apple scab photos, but it answers apple scab 93 times for only 48 apple scab photos (52 wrong), mostly for grape black rot and tomato late blight. Our training data offers a likely reason:

- apple scab has the fewest training photos (496), so it gets the largest loss weight (1.43, against 0.80 for grape)
- apple scab has the largest share of web photos among its training photos (14%, against 5–11% for the others)

The model may have learned "this looks like a web photo, so it is probably apple scab", a shortcut rather than a real disease sign.

**What the heat maps show.** We reviewed Grad-CAM heat maps for 16 test photos (Figure 2; all 16 in Figure 6):

- **Correct answers** focus on the disease spots.
- **Confident mistakes** usually also look at the spots: the model sees the disease but picks the wrong crop.
- **Unsure answers** on the 2 unsure PlantDoc photos put 36% of their attention on the black padding on average, against 5% for the 3 correct ones. One correct but unsure answer looked mostly at mulch on the ground.

The sample is small, but it suggests low confidence is a warning sign, which is why the demo calls answers below 60% "inconclusive".

![Grad-CAM heat maps for E2 on test photos (red = areas that most influenced the answer).](../../results/figures/gradcam_strip.png){width=92%}

**Why augmentation did not help.** Augmented training learns more slowly, and E3 was still improving in its last epoch, so our short 10-epoch laptop schedule was probably not enough.

**Limitations.**

- **Small test sets** (48 PlantDoc photos; 39–49 PlantWild photos per disease) make scores uncertain, and we did not re-check PlantWild's labels.
- **Short training:** each model was trained once, with one random seed. The reported fold spread uses the population formula (about 1.22 times smaller than the sample formula).
- **No healthy class:** the model always picks one of the six diseases.

**Ethics.**

- **Wrong answers can cause harm,** such as unneeded spraying or a missed outbreak, so the demo says it is a screening aid, not a diagnosis.
- **Privacy:** the demo runs in the user's browser, so photos never leave their device.
- **Licences:** we publish no PlantWild images, and the demo's examples come only from PlantVillage because some PlantDoc photos carry stock-photo watermarks.

# Conclusion

High accuracy on lab photos does not carry over to real-world photos: our lab-only model scored 0.99 on lab photos but no better than chance on new web photos. Adding a few hundred real-world photos to training tripled the score on those web photos (0.15 to 0.48) with no loss on lab photos. With our limited training time, augmentation and a smaller model did not add further gains.

A score of 0.48 is not good enough for farmers to rely on without help. Next steps:

- collect more and more varied field photos, including our own phone photos
- add a "healthy" class and a way to answer "unsure" for unfamiliar photos
- train longer, with several random seeds
- teach the model to ignore the background, for example by first cutting out the leaf

Live demo: <https://vivekingh-plantguard-leaf-disease.static.hf.space>. Code: <https://github.com/vivekshivaram/plantguard-multisource-ai>.

\newpage

```{=latex}
\begingroup\singlespacing
```

# References {.unnumbered}

```{=latex}
\setlength{\parindent}{-0.5in}\setlength{\leftskip}{0.5in}\setlength{\parskip}{0pt}
```

Anthropic. (2026). *Claude* (Opus 5.5) [Large language model]. <https://www.anthropic.com/claude>

Deng, J., Dong, W., Socher, R., Li, L.-J., Li, K., & Fei-Fei, L. (2009). ImageNet: A large-scale hierarchical image database. In *2009 IEEE Conference on Computer Vision and Pattern Recognition* (pp. 248–255). IEEE. <https://doi.org/10.1109/CVPR.2009.5206848>

Efron, B., & Tibshirani, R. J. (1993). *An introduction to the bootstrap*. Chapman & Hall/CRC.

Howard, A., Sandler, M., Chu, G., Chen, L.-C., Chen, B., Tan, M., Wang, W., Zhu, Y., Pang, R., Vasudevan, V., Le, Q. V., & Adam, H. (2019). Searching for MobileNetV3. In *Proceedings of the IEEE/CVF International Conference on Computer Vision* (pp. 1314–1324). <https://doi.org/10.1109/ICCV.2019.00140>

Hughes, D. P., & Salathé, M. (2015). *An open access repository of images on plant health to enable the development of mobile disease diagnostics* (arXiv:1511.08060). arXiv. <https://doi.org/10.48550/arXiv.1511.08060>

Loshchilov, I., & Hutter, F. (2019). Decoupled weight decay regularization. In *Proceedings of the 7th International Conference on Learning Representations*. <https://openreview.net/forum?id=Bkg6RiCqY7>

Mohanty, S. P., Hughes, D. P., & Salathé, M. (2016). Using deep learning for image-based plant disease detection. *Frontiers in Plant Science, 7*, Article 1419. <https://doi.org/10.3389/fpls.2016.01419>

Paszke, A., Gross, S., Massa, F., Lerer, A., Bradbury, J., Chanan, G., Killeen, T., Lin, Z., Gimelshein, N., Antiga, L., Desmaison, A., Köpf, A., Yang, E., DeVito, Z., Raison, M., Tejani, A., Chilamkurthy, S., Steiner, B., Fang, L., . . . Chintala, S. (2019). PyTorch: An imperative style, high-performance deep learning library. In *Advances in Neural Information Processing Systems 32* (pp. 8024–8035).

Savary, S., Willocquet, L., Pethybridge, S. J., Esker, P., McRoberts, N., & Nelson, A. (2019). The global burden of pathogens and pests on major food crops. *Nature Ecology & Evolution, 3*(3), 430–439. <https://doi.org/10.1038/s41559-018-0793-y>

Selvaraju, R. R., Cogswell, M., Das, A., Vedantam, R., Parikh, D., & Batra, D. (2017). Grad-CAM: Visual explanations from deep networks via gradient-based localization. In *Proceedings of the IEEE International Conference on Computer Vision* (pp. 618–626). <https://doi.org/10.1109/ICCV.2017.74>

Singh, D., Jain, N., Jain, P., Kayal, P., Kumawat, S., & Batra, N. (2020). PlantDoc: A dataset for visual plant disease detection. In *Proceedings of the 7th ACM IKDD CoDS and 25th COMAD* (pp. 249–253). Association for Computing Machinery. <https://doi.org/10.1145/3371158.3371196>

Tan, M., & Le, Q. V. (2019). EfficientNet: Rethinking model scaling for convolutional neural networks. In *Proceedings of the 36th International Conference on Machine Learning* (pp. 6105–6114). PMLR.

Wei, T., Chen, Z., Huang, Z., & Yu, X. (2024). *Benchmarking in-the-wild multimodal plant disease recognition and a versatile baseline* (arXiv:2408.03120). arXiv. <https://doi.org/10.48550/arXiv.2408.03120>

Zhou, B., Khosla, A., Lapedriza, A., Oliva, A., & Torralba, A. (2016). Learning deep features for discriminative localization. In *Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition* (pp. 2921–2929). <https://doi.org/10.1109/CVPR.2016.319>
```{=latex}
\par\endgroup
```

\newpage

# Appendix A: Code, Notebooks and Demo {.unnumbered}

- **Repository:** <https://github.com/vivekshivaram/plantguard-multisource-ai>. The README's "AAI-521 Final Project" section gives one command per pipeline step. All commands run in a Python 3.11 virtual environment.
- **Notebooks**, executed with outputs:
  - `notebooks/01_data_eda.ipynb`: sources, sizes, class balance, quality flags and duplicates.
  - `02_training_and_cv.ipynb`: training curves, CV table and the selection rule.
  - `03_evaluation.ipynb`: public test, PlantWild, per-class F1 and Grad-CAM.
- **Configuration and results:**
  - `configs/final_experiments.json` holds all hyper-parameters and the pre-registered selection rule.
  - Every number in this report is read from `results/`: `comparison.csv`, `evaluation/*.csv`, `evaluation/bootstrap_ci.csv` and `selection.json`.
- **Demo:** <https://vivekingh-plantguard-leaf-disease.static.hf.space> (Space page: <https://huggingface.co/spaces/vivekingh/plantguard-leaf-disease>).
  - Hugging Face no longer hosts Gradio apps for free, so the public demo is a static page. The frozen E2 model, exported to ONNX, runs in the browser.
  - A local Gradio version is in `app/app.py`.
  - `scripts/export_web_demo.py` checks that the browser model reproduces the PyTorch probabilities and Grad-CAM maps to within $2\times10^{-5}$.

# Appendix B: Additional Figures {.unnumbered}

![Pre-processing: an original PlantDoc photograph, the aspect-preserving 224 × 224 padded input, and three random training augmentations.](../../results/figures/preprocessing_example.png){width=95%}

![Validation macro F1 per epoch (final runs). E1 is validated on PlantVillage only, so its curve is not directly comparable with E2–E4.](../../results/figures/training_curves.png){width=68%}

![E2 confusion matrix on the 268 PlantWild images (counts and row percentages; aggregate results only, no images).](../../results/figures/confusion_plantwild_E2.png){width=55%}

![Grad-CAM gallery for E2: correct, incorrect and uncertain public-test cases from each source. Reviewer notes are in `results/evaluation/gradcam_review.csv`.](../../results/figures/gradcam_gallery.png){width=88%}

![E2 confusion matrix on the public test set (both sources).](../../results/figures/confusion_public_test_E2.png){width=55%}

# Appendix C: Verification, Freeze Record and Gate Reviews {.unnumbered}

- **Metrics:** our metric implementation matched scikit-learn's accuracy, macro F1, balanced accuracy and confusion matrix on 200 randomised cases.
- **Leakage:** zero leakage violations (`results/data/split_summary.json`).
- **Freeze record:**
  - Selected checkpoint `models/E2/best.pt`, SHA-256 `d76a5b6e…f24d4`, frozen 2026-12-06 04:01 (+05:30).
  - `selection.json` SHA-256 `6d60d62e…8b474`.
  - Public-test evaluation began 8.5 hours later.
  - The PlantWild run record (`results/evaluation/plantwild/E5_run_record.json`) re-verifies the checkpoint hash and the manifest hash (`3f4d9664…e835`), and records 268 images.
- **Gate reviews:** three gates (data and training configuration; results and freeze; external release) were checked by an automated review agent, authorised by Vivek Singh, in place of human sign-off. The reports are in `docs/gate_reviews/` and all three ended in PASS. They are automated checks, not human approvals.

# Appendix D: Team Contributions {.unnumbered}

- **Vivek Shivaram (team lead, data engineering):**
  - data-source and licence review
  - pinned download and manifest pipeline
  - image-quality and duplicate analysis
  - the PlantWild sample and its overlap quarantine
- **Smriti Shikha (model training):**
  - transfer-learning training setup
  - training the four experiments (E1–E4)
  - cross-validation and model selection
  - training curves and results
- **Vivek Singh (evaluation and delivery):**
  - six-class subset and leakage-safe split
  - evaluation, bootstrap analysis, Grad-CAM and error analysis
  - Gradio and browser demos with deployment
  - notebooks 01–03 and this report

# Appendix E: Use of AI Tools {.unnumbered}

Anthropic's Claude (Opus 5.5, via Claude Code; Anthropic, 2026) was used as a coding and writing assistant:

- drafting the Python code for the subset pipeline, training, evaluation, Grad-CAM and demos
- generating the notebooks and the figures
- drafting this report and the presentation slides
- acting as the automated gate reviewer (Appendix C)

The team chose the research question, data scope, experiments and selection rule, and reviewed the code, results and text. Every reported number comes from runs recorded in the repository. Generated code carries a disclosure note in its module docstring.

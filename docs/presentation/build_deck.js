// Requires Node with pptxgenjs (npm install pptxgenjs; or set NODE_PATH to its node_modules). From the repo root:
//   node docs/presentation/build_deck.js . docs/presentation/deck_text.json docs/presentation/Team06_Presentation-Slides.pptx
// Builds Team06_Presentation-Slides.pptx from results/ (numbers) and deck_text.json (narrative).
// Usage: node build_deck.js <repo_root> <deck_text.json> <output.pptx>
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const [ROOT, TEXT_PATH, OUT] = process.argv.slice(2);
const T = JSON.parse(fs.readFileSync(TEXT_PATH, "utf8"));
const R = (p) => path.join(ROOT, p);
const csv = (p) => {
  const [head, ...lines] = fs.readFileSync(R(p), "utf8").trim().split(/\r?\n/);
  const keys = head.split(",");
  return lines.map((l) => {
    const values = l.match(/("([^"]|"")*"|[^,]*)(,|$)/g).map((v) => v.replace(/,$/, "").replace(/^"|"$/g, ""));
    return Object.fromEntries(keys.map((k, i) => [k, values[i]]));
  });
};

// Palette: forest/moss for the agricultural topic; experiments keep the report-figure colours.
const INK = "1F2A1F", MUTED = "5B6B5B", FOREST = "2C5F2D", MOSS = "97BC62", LEAF_TINT = "EEF4E6", WHITE = "FFFFFF";
const EXP = { E1: "257DE0", E2: "F47230", E3: "00B894", E4: "F2A600" };
const HEAD = "Cambria", BODY = "Calibri";

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.author = "AAI-521 Team 6";
pres.title = "PlantGuard: multi-source plant-disease classification";
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };

pres.defineSlideMaster({
  title: "CONTENT", background: { color: WHITE },
  objects: [{ text: { text: "AAI-521 Team 6  |  PlantGuard", options: { x: 0.5, y: 5.25, w: 5, h: 0.25, fontSize: 9, color: MUTED, fontFace: BODY } } }],
  slideNumber: { x: 9.1, y: 5.25, w: 0.4, h: 0.25, fontSize: 9, color: MUTED, fontFace: BODY },
});
pres.defineSlideMaster({ title: "DARK", background: { color: FOREST } });

const title = (slide, text, sub) => {
  slide.addText(text, { x: 0.5, y: 0.3, w: 9, h: 0.6, fontFace: HEAD, fontSize: 28, bold: true, color: INK, margin: 0, isTextBox: true });
  if (sub) slide.addText(sub, { x: 0.5, y: 0.88, w: 9, h: 0.35, fontFace: BODY, fontSize: 14, color: MUTED, margin: 0, isTextBox: true });
};
const bullets = (slide, items, box, size = 14) => slide.addText(
  items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 6 } })),
  { ...box, fontFace: BODY, fontSize: size, color: INK, valign: "top", margin: 0.05, isTextBox: true });
const stat = (slide, x, y, w, value, label, color = FOREST) => {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 1.35, fill: { color: LEAF_TINT }, line: { color: LEAF_TINT }, rectRadius: 0.08 });
  slide.addText(value, { x, y: y + 0.12, w, h: 0.7, fontFace: HEAD, fontSize: 32, bold: true, color, align: "center", margin: 0, isTextBox: true });
  slide.addText(label, { x: x + 0.1, y: y + 0.82, w: w - 0.2, h: 0.48, fontFace: BODY, fontSize: 11, color: MUTED, align: "center", valign: "top", margin: 0, isTextBox: true });
};
const image = (slide, file, x, y, w, h) => slide.addImage({ path: R(file), x, y, w, h, sizing: { type: "contain", w, h } });
const notes = (slide, key) => slide.addNotes(T.notes[key]);

const comparison = csv("results/comparison.csv");
const f = (v) => Number(v).toFixed(2);
const chartBase = {
  catAxisLabelColor: MUTED, valAxisLabelColor: MUTED, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, valGridLine: { color: "E3E8E3", size: 0.75 }, catGridLine: { style: "none" },
  dataLabelFontFace: "+mn-lt", dataLabelFontSize: 9, dataLabelColor: INK, legendFontFace: "+mn-lt", legendFontSize: 11, legendColor: INK,
};

// 1. Cover
let s = pres.addSlide({ masterName: "DARK" });
s.addText("PlantGuard", { x: 0.6, y: 1.2, w: 8.8, h: 0.9, fontFace: HEAD, fontSize: 44, bold: true, color: WHITE, margin: 0, isTextBox: true });
s.addText("Does real-world training data help a plant-disease classifier work on photos from somewhere else?",
  { x: 0.6, y: 2.1, w: 8.4, h: 0.9, fontFace: BODY, fontSize: 18, color: "DCEBC9", margin: 0, isTextBox: true });
s.addText("AAI-521 Applied Computer Vision  |  Final Team Project  |  Team 6", { x: 0.6, y: 3.45, w: 8.8, h: 0.35, fontFace: BODY, fontSize: 14, bold: true, color: MOSS, margin: 0, isTextBox: true });
s.addText("Vivek Shivaram  ·  Smriti Shikha  ·  Vivek Singh", { x: 0.6, y: 3.85, w: 8.8, h: 0.4, fontFace: BODY, fontSize: 16, color: WHITE, margin: 0, isTextBox: true });
s.addText("University of San Diego  |  December 2026", { x: 0.6, y: 4.3, w: 8.8, h: 0.3, fontFace: BODY, fontSize: 12, color: "DCEBC9", margin: 0, isTextBox: true });
notes(s, "cover");

// 2. Problem
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Lab results do not carry over to the field", "Both photos show tomato late blight");
image(s, "app/examples/tomato_late_blight.jpg", 0.5, 1.45, 2.6, 2.6);
image(s, "data/raw/subset/plantdoc/images/test/Tomato leaf late blight/110822-206-Tomato-blight.jpg", 3.3, 1.45, 2.6, 2.6);
s.addText("PlantVillage: lab photo, one leaf, plain background", { x: 0.5, y: 4.1, w: 2.6, h: 0.5, fontSize: 11, color: MUTED, fontFace: BODY, margin: 0, isTextBox: true });
s.addText("PlantDoc: real-world photo, busy background", { x: 3.3, y: 4.1, w: 2.6, h: 0.5, fontSize: 11, color: MUTED, fontFace: BODY, margin: 0, isTextBox: true });
bullets(s, T.problem, { x: 6.2, y: 1.45, w: 3.3, h: 3.2 });
notes(s, "problem");

// 3. Question and data sources
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Three sources, six shared diseases", "Each dataset has one job");
const roles = [
  ["PlantVillage", "Lab photos", [["Training", "3,841"], ["Validation", "690"], ["Test", "1,027"], ["Total", "5,558"]]],
  ["PlantDoc", "Real-world web photos", [["Training (E2-E4)", "416"], ["Validation", "73"], ["Test", "48"], ["Total", "537"]]],
  ["PlantWild", "New web photos", [["Outside test only", "268"], ["used once, after the", ""], ["model was locked", ""]]],
];
roles.forEach(([name, kind, rows], i) => {
  const x = 0.5 + i * 3.1;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.4, w: 2.8, h: 2.35, fill: { color: i === 2 ? "FFF3D6" : LEAF_TINT }, line: { color: i === 2 ? "FFF3D6" : LEAF_TINT }, rectRadius: 0.08 });
  s.addText(name, { x: x + 0.2, y: 1.52, w: 2.4, h: 0.42, fontFace: HEAD, fontSize: 20, bold: true, color: FOREST, margin: 0, isTextBox: true });
  s.addText(kind, { x: x + 0.2, y: 1.95, w: 2.4, h: 0.3, fontSize: 13, color: INK, fontFace: BODY, margin: 0, isTextBox: true });
  rows.forEach(([label, n], r) => {
    const y = 2.37 + r * 0.32, total = label === "Total", note = n === "";
    if (total) s.addShape(pres.shapes.LINE, { x: x + 0.2, y: y - 0.02, w: 2.4, h: 0, line: { color: "B9C8B3", width: 0.75 } });
    s.addText(label, { x: x + 0.2, y, w: 1.75, h: 0.3, fontSize: note ? 11 : 13, bold: total, italic: note, color: note ? MUTED : INK, fontFace: BODY, margin: 0, isTextBox: true });
    if (!note) s.addText(n, { x: x + 1.85, y, w: 0.75, h: 0.3, fontSize: 13, bold: total || i === 2, color: INK, fontFace: BODY, align: "right", margin: 0, isTextBox: true });
  });
});
s.addText("Apple scab  ·  Grape black rot  ·  Potato early blight  ·  Potato late blight  ·  Tomato early blight  ·  Tomato late blight",
  { x: 0.5, y: 3.92, w: 9, h: 0.35, fontSize: 13, color: INK, fontFace: BODY, align: "center", margin: 0, isTextBox: true });
s.addText(T.question, { x: 0.5, y: 4.35, w: 9, h: 0.6, fontSize: 14, italic: true, color: FOREST, fontFace: BODY, align: "center", margin: 0, isTextBox: true });
notes(s, "sources");

// 4. Data quality and leakage-safe split
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Splitting the data fairly", "Copies of a photo must never be in both training and test");
stat(s, 0.5, 1.45, 2.1, "990", "photos removed: unclear which leaf they show");
stat(s, 2.8, 1.45, 2.1, "175", "photos removed: copies with different labels", "B85042");
stat(s, 5.1, 1.45, 2.1, "37", "photos removed: training copies of test photos");
stat(s, 7.4, 1.45, 2.1, "0", "copies left across training and test (checked twice)");
bullets(s, T.split, { x: 0.5, y: 3.05, w: 9, h: 2.0 }, 13);
notes(s, "split");

// 5. Pre-processing and augmentation
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Preparing the images", "PlantDoc photos range from 115 to 5,760 pixels wide");
image(s, "results/figures/preprocessing_example.png", 0.5, 1.3, 9.0, 1.95);
bullets(s, T.preprocess, { x: 0.5, y: 3.35, w: 9.0, h: 1.8 }, 13);
notes(s, "preprocess");

// 6. Modelling
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Four experiments, one change at a time", "Start from a network trained on 1.28 million everyday photos, then adapt it");
const rows = [["", "Training data", "Model", "Augment", "Question"]].concat(T.experiments.map((e) => [e.id, e.data, e.model, e.aug, e.q]));
s.addTable(rows.map((r, i) => r.map((cell, j) => ({ text: cell, options: {
  bold: i === 0 || j === 0, color: i === 0 ? WHITE : (j === 0 ? EXP[cell] || INK : INK), fill: { color: i === 0 ? FOREST : (i % 2 ? WHITE : "F4F7F1") },
  fontSize: 12, fontFace: BODY } }))), { x: 0.5, y: 1.4, w: 9, colW: [0.5, 2.2, 1.8, 0.9, 3.6], border: { type: "solid", color: "DDE5D6", pt: 0.75 }, rowH: 0.36 });
bullets(s, T.training, { x: 0.5, y: 3.4, w: 9, h: 1.6 }, 13);
notes(s, "modelling");

// 7. Validation design
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Testing fairly", "We picked the model before looking at any test score");
const steps = [["1", "Cross-validation", "train on 2 parts, test on the 3rd, three times"], ["2", "Lock the winner", "rule fixed in advance: best average score"],
  ["3", "Test set", "the datasets' own test photos"], ["4", "PlantWild, once", "268 new web photos, after locking"]];
steps.forEach(([n, head, body], i) => {
  const x = 0.5 + i * 2.3;
  s.addShape(pres.shapes.OVAL, { x: x + 0.75, y: 1.45, w: 0.6, h: 0.6, fill: { color: FOREST }, line: { color: FOREST } });
  s.addText(n, { x: x + 0.75, y: 1.45, w: 0.6, h: 0.6, fontSize: 18, bold: true, color: WHITE, align: "center", valign: "middle", fontFace: HEAD, margin: 0, isTextBox: true });
  s.addText(head, { x, y: 2.15, w: 2.1, h: 0.4, fontSize: 15, bold: true, color: INK, align: "center", fontFace: BODY, margin: 0, isTextBox: true });
  s.addText(body, { x, y: 2.55, w: 2.1, h: 0.7, fontSize: 12, color: MUTED, align: "center", valign: "top", fontFace: BODY, margin: 0, isTextBox: true });
});
bullets(s, T.metrics, { x: 0.5, y: 3.45, w: 9, h: 1.6 }, 13);
notes(s, "validation");

// 8. Results chart (native grouped bars)
s = pres.addSlide({ masterName: "CONTENT" });
title(s, T.results_title, "Macro F1: average score over the six diseases (1.0 = perfect)");
const groups = ["CV (both sources)", "Test: PlantVillage", "Test: PlantDoc", "PlantWild (web)"];
const series = comparison.map((r) => ({ name: r.experiment, labels: groups,
  values: [Number(r.cv_macro_f1.split(" ")[0]), Number(r.test_plantvillage_macro_f1), Number(r.test_plantdoc_macro_f1), Number(r.plantwild_macro_f1)] }));
s.addChart(pres.charts.BAR, series, { ...chartBase, x: 0.4, y: 1.3, w: 6.4, h: 3.8, barDir: "col", barGapWidthPct: 60,
  chartColors: comparison.map((r) => EXP[r.experiment]), showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00",
  valAxisMinVal: 0, valAxisMaxVal: 1, valAxisLabelFormatCode: "0.0", showLegend: true, legendPos: "b" });
bullets(s, T.results_points, { x: 7.0, y: 1.4, w: 2.6, h: 3.6 }, 13);
notes(s, "results");

// 9. Real-world headline
s = pres.addSlide({ masterName: "CONTENT" });
title(s, T.wild_title, "268 new web photos, tested once after the model was locked");
T.wild_stats.forEach((st, i) => stat(s, 0.5 + i * 3.05, 1.5, 2.85, st.value, st.label, st.color || FOREST));
bullets(s, T.wild_points, { x: 0.5, y: 3.1, w: 9, h: 2.0 }, 14);
notes(s, "wild");

// 9b. Data recap (numbers per disease) before the error analysis
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "The numbers behind the results", "Photos per disease in each set.  PV = PlantVillage (lab photos), PD = PlantDoc (real-world photos)");
{
  const split = JSON.parse(fs.readFileSync(R("results/data/split_summary.json"), "utf8")).counts;
  const wild = JSON.parse(fs.readFileSync(R("results/evaluation/plantwild/E5_run_record.json"), "utf8")).class_counts;
  const n = (set, src, cls) => split[`${set}|${src}|${cls}`] || 0;
  const NAMES = { Apple___Apple_scab: "Apple scab", Grape___Black_rot: "Grape black rot", Potato___Early_blight: "Potato early blight",
    Potato___Late_blight: "Potato late blight", Tomato___Early_blight: "Tomato early blight", Tomato___Late_blight: "Tomato late blight" };
  const fmt = (v) => v.toLocaleString("en-US");
  const classes = Object.keys(NAMES);
  const train = classes.map((c) => n("train", "plantvillage", c) + n("train", "plantdoc", c));
  const trainTotal = train.reduce((a, b) => a + b, 0);
  const head = ["Disease", "Training\n(PV + PD)", "% of\ntraining", "Real-world %\n(PD ÷ training)", "Validation\n(PV + PD)", "Test\n(PV + PD)", "Outside test\n(PlantWild)"];
  const body = classes.map((c, i) => {
    const pd = n("train", "plantdoc", c);
    return [NAMES[c], fmt(train[i]), (100 * train[i] / trainTotal).toFixed(1) + "%", (100 * pd / train[i]).toFixed(0) + "%",
      fmt(n("validation", "plantvillage", c) + n("validation", "plantdoc", c)),
      fmt(n("test_public", "plantvillage", c) + n("test_public", "plantdoc", c)), fmt(wild[c] || 0)];
  });
  const sum = (set) => classes.reduce((a, c) => a + n(set, "plantvillage", c) + n(set, "plantdoc", c), 0);
  const pdTotal = classes.reduce((a, c) => a + n("train", "plantdoc", c), 0);
  const total = ["Total", fmt(trainTotal), "100%", (100 * pdTotal / trainTotal).toFixed(0) + "%", fmt(sum("validation")),
    fmt(sum("test_public")), fmt(Object.values(wild).reduce((a, b) => a + b, 0))];
  const rows = [head, ...body, total].map((r, i) => r.map((cell, j) => ({ text: cell, options: {
    bold: i === 0 || i === body.length + 1 || (i === 1 && (j === 1 || j === 3)),
    color: i === 0 ? WHITE : INK, fill: { color: i === 0 ? FOREST : (i === body.length + 1 ? "E3ECDD" : (i % 2 ? WHITE : "F4F7F1")) },
    align: j === 0 ? "left" : "right", fontSize: 12, fontFace: BODY } })));
  s.addTable(rows, { x: 0.5, y: 1.3, w: 9, colW: [1.9, 1.05, 0.95, 1.5, 1.15, 1.05, 1.4], rowH: [0.5, 0.28, 0.28, 0.28, 0.28, 0.28, 0.28, 0.28],
    border: { type: "solid", color: "DDE5D6", pt: 0.75 } });
}
bullets(s, T.recap_points, { x: 0.5, y: 4.02, w: 9, h: 1.15 }, 12);
notes(s, "recap");

// 10. Error analysis
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Where the model goes wrong", T.error_subtitle);
image(s, T.confusion_figure, 0.4, 1.3, 4.6, 3.9);
bullets(s, T.error_points, { x: 5.2, y: 1.4, w: 4.3, h: 3.6 }, 13);
notes(s, "errors");

// 11. Grad-CAM
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Grad-CAM: where is the model looking?", "Top: the photo the model sees. Bottom: where it looked (red = most influence)");
image(s, "results/figures/gradcam_pairs.png", 0.3, 1.25, 6.55, 3.85);
bullets(s, T.gradcam_points, { x: 7.0, y: 1.3, w: 2.65, h: 3.8 }, 12);
notes(s, "gradcam");

// 12. Demo
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Live demo: PlantGuard web app", "Free on Hugging Face; the model runs inside your browser");
image(s, "results/figures/demo_screenshot.png", 0.5, 1.3, 5.6, 3.3);
bullets(s, T.demo_points, { x: 6.3, y: 1.35, w: 3.2, h: 3.25 }, 13);
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: 4.7, w: 9.0, h: 0.42, fill: { color: LEAF_TINT }, line: { color: LEAF_TINT }, rectRadius: 0.08 });
s.addText([
  { text: "Try it live:  ", options: { bold: true, color: INK } },
  { text: T.demo_url, options: { color: FOREST, underline: { style: "sng" }, hyperlink: { url: T.demo_url, tooltip: "Open the live demo" } } },
], { x: 0.65, y: 4.7, w: 8.7, h: 0.42, fontSize: 14, fontFace: BODY, valign: "middle", align: "center", margin: 0, isTextBox: true });
notes(s, "demo");

// 13. Limitations and next steps
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Limits and next steps", "What our results do not show yet");
[["Limits", T.limitations, 0.5], ["Next steps", T.next_steps, 5.15]].forEach(([head, items, x]) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.4, w: 4.35, h: 2.75, fill: { color: LEAF_TINT }, line: { color: LEAF_TINT }, rectRadius: 0.08 });
  s.addText(head, { x: x + 0.25, y: 1.55, w: 3.9, h: 0.45, fontFace: HEAD, fontSize: 20, bold: true, color: FOREST, margin: 0, isTextBox: true });
  bullets(s, items, { x: x + 0.2, y: 2.15, w: 3.95, h: 1.9 }, 16);
});
notes(s, "limitations");

// 14. Takeaways (STAR), the closing message after the limitations
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Summary", "Situation, task, action, result");
["Situation", "Task", "Action", "Result"].forEach((k, i) => {
  const y = 1.35 + i * 0.95;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y, w: 1.6, h: 0.8, fill: { color: FOREST }, line: { color: FOREST }, rectRadius: 0.08 });
  s.addText(k, { x: 0.5, y, w: 1.6, h: 0.8, fontSize: 15, bold: true, color: WHITE, align: "center", valign: "middle", fontFace: HEAD, margin: 0, isTextBox: true });
  s.addText(T.star[k], { x: 2.3, y, w: 7.2, h: 0.8, fontSize: 13, color: INK, valign: "middle", fontFace: BODY, margin: 0, isTextBox: true });
});
notes(s, "takeaways");

// 15. Teamwork
s = pres.addSlide({ masterName: "CONTENT" });
title(s, "Teamwork and contributions", "Who did what");
T.team.forEach((m, i) => {
  const x = 0.5 + i * 3.05;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.4, w: 2.85, h: 3.6, fill: { color: LEAF_TINT }, line: { color: LEAF_TINT }, rectRadius: 0.08 });
  s.addText(m.name, { x: x + 0.2, y: 1.55, w: 2.45, h: 0.4, fontFace: HEAD, fontSize: 18, bold: true, color: FOREST, margin: 0, isTextBox: true });
  s.addText(m.role, { x: x + 0.2, y: 1.95, w: 2.45, h: 0.35, fontSize: 12, italic: true, color: MUTED, fontFace: BODY, margin: 0, isTextBox: true });
  bullets(s, m.items, { x: x + 0.15, y: 2.35, w: 2.55, h: 2.55 }, 12);
});
s.addText(T.ai_note, { x: 0.5, y: 5.02, w: 9, h: 0.22, fontSize: 9, color: MUTED, fontFace: BODY, margin: 0, isTextBox: true });
notes(s, "team");

// 16. References and thanks
s = pres.addSlide({ masterName: "DARK" });
s.addText("Thank you", { x: 0.6, y: 0.5, w: 8.8, h: 0.7, fontFace: HEAD, fontSize: 36, bold: true, color: WHITE, margin: 0, isTextBox: true });
s.addText(T.links, { x: 0.6, y: 1.25, w: 8.8, h: 0.6, fontSize: 13, color: MOSS, fontFace: BODY, margin: 0, isTextBox: true });
s.addText(T.references.map((r, i) => ({ text: r, options: { breakLine: i < T.references.length - 1, paraSpaceAfter: 3 } })),
  { x: 0.6, y: 2.0, w: 8.8, h: 3.3, fontSize: 9.5, color: "DCEBC9", fontFace: BODY, valign: "top", margin: 0, isTextBox: true });
notes(s, "thanks");

pres.writeFile({ fileName: OUT }).then(() => console.log("wrote", OUT));

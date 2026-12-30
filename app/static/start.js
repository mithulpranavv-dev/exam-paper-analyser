const STEPS = ["Subject", "Syllabus", "Question papers", "Notes", "Exam date"];
const wizard = { on: false, step: 0, name: "", slug: "", detail: null, ready: [], sample: false };
const slugOf = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
const wizardPath = () => `/api/subjects/${wizard.slug}`;
const isReady = (detail) => detail.topics.length > 0 && detail.questions.length > 0;

const siteRender = render;
render = () => {
  if (wizard.on) return drawWizard();
  siteRender();
};

function openWizard() {
  Object.assign(wizard, { on: true, step: 0, name: "", slug: "", detail: null });
  document.body.classList.add("onboarding");
  document.getElementById("synthetic").hidden = true;
  say("");
  drawWizard();
  window.scrollTo(0, 0);
}

async function closeWizard(subject) {
  wizard.on = false;
  document.body.classList.remove("onboarding");
  current = "today";
  await loadSubjects(subject);
  window.scrollTo(0, 0);
}

function goTo(step) {
  wizard.step = noAi && step === 3 ? (wizard.step < 3 ? 4 : 2) : step;
  say("");
  drawWizard();
  window.scrollTo(0, 0);
}

async function reload() {
  wizard.detail = await api(wizardPath());
  drawWizard();
}

async function busy(button, message, work) {
  button.disabled = true;
  say(message);
  try {
    await work();
  } catch (error) {
    say(error.message, true);
  }
  button.disabled = false;
}

const picker_ = (multiple) => el("input", { type: "file", multiple, accept: ".pdf,.txt,image/*" });

async function sendFiles(path, files, extra) {
  const form = new FormData();
  for (const file of files) form.append("files", file);
  for (const [key, value] of Object.entries(extra || {})) form.append(key, value);
  return api(path, "POST", form);
}

function stepButtons(back, next, label, allowed = true) {
  return el("div", { class: "buttons stepbuttons" },
    back === null ? null : el("button", { class: "quiet", onclick: () => goTo(back) }, "Back"),
    next ? el("button", { onclick: next, disabled: !allowed }, label) : null);
}

const stepViews = [
  () => {
    const name = el("input", { placeholder: "Operating Systems", maxlength: 60, value: wizard.name });
    const next = async () => {
      const slugged = slugOf(name.value);
      if (!slugged) return say("Type your subject name.", true);
      try {
        const { subjects } = await api("/api/subjects");
        const found = subjects.find((s) => s.slug === slugged);
        if (found?.synthetic) return say("That name is used by the sample. Choose another.", true);
        if (!found) await api("/api/subjects", "POST", { name: name.value });
        Object.assign(wizard, { name: name.value, slug: slugged });
        wizard.detail = await api(wizardPath());
        goTo(1);
      } catch (error) { say(error.message, true); }
    };
    name.addEventListener("keydown", (event) => event.key === "Enter" && next());
    return [el("h2", {}, "Which subject is your exam?"), el("label", {}, "Subject name", name), stepButtons(null, next, "Next"),
      el("div", { class: "buttons" },
        wizard.sample ? el("button", { class: "quiet", onclick: () => closeWizard("sample-synthetic-os").catch((error) => say(error.message, true)) }, "Just looking? Try sample data") : null,
        wizard.ready.length ? el("button", { class: "quiet", onclick: () => closeWizard(wizard.ready[0]).catch((error) => say(error.message, true)) }, "Back to my subjects") : null)];
  },

  () => {
    const file = picker_(true);
    const text = el("textarea", { rows: 8, placeholder: "Unit 1: Title\nFirst topic; second topic" });
    text.value = wizard.detail.syllabus_text;
    const count = wizard.detail.topics.length;
    file.addEventListener("change", () => busy(file, "Reading the syllabus.", async () => {
      await sendFiles(`${wizardPath()}/upload`, file.files, { kind: "syllabus" });
      await reload();
      if (wizard.detail.topics.length) say(`Found ${wizard.detail.topics.length} topics. Check them, then press Next.`);
      else say("No units found. Type them in the box below.", true);
    }));
    const next = async () => {
      try {
        if (text.value.trim() !== wizard.detail.syllabus_text.trim()) {
          await api(`${wizardPath()}/syllabus`, "PUT", { text: text.value });
          wizard.detail = await api(wizardPath());
        }
        if (!wizard.detail.topics.length) return say("Upload your syllabus or type it first.", true);
        goTo(2);
      } catch (error) { say(error.message, true); }
    };
    return [el("h2", {}, "Add your syllabus"), el("p", {}, "Upload a PDF or clear photos."), el("label", {}, "Syllabus file", file),
      el("label", {}, count ? `Topics found: ${count}. Fix any mistakes here.` : "Or type it here", text), stepButtons(0, next, "Next")];
  },

  () => {
    const files = picker_(true);
    const rows = el("div", {});
    let picked = [];
    const upload = el("button", { hidden: true, onclick: (event) => {
      if (picked.some((p) => !p.year.value)) return say("Give each file its exam year.", true);
      const groups = {};
      picked.forEach((p) => (groups[p.year.value] ||= []).push(p.file));
      busy(event.target, "Reading your papers. Photos can take a few minutes.", async () => {
        for (const [year, list] of Object.entries(groups)) {
          await sendFiles(`${wizardPath()}/upload`, list.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })), { kind: "paper", year });
        }
        await reload();
        say(wizard.detail.questions.length ? "Papers read." : "No questions found. Try a clearer file.", !wizard.detail.questions.length);
      });
    } }, "Read these papers");
    files.addEventListener("change", () => {
      picked = [...files.files].map((file) => ({ file, year: el("input", { type: "number", min: 1990, max: 2100, placeholder: "Year", value: file.name.match(/(?:19|20)\d{2}/)?.[0] }) }));
      rows.replaceChildren(...picked.map((p) => el("div", { class: "filerow" }, el("span", {}, p.file.name), p.year)));
      upload.hidden = !picked.length;
    });
    const { questions, years, problems } = wizard.detail;
    const flagged = questions.filter((q) => q.flags.length).length;
    return [el("h2", {}, "Add old question papers"), el("p", {}, "Choose all years together. 3 or more years is better."), el("label", {}, "Paper files", files), rows, upload,
      questions.length ? el("p", { class: "found" }, `Read ${questions.length} questions from ${years.join(", ")}. ${flagged ? `${flagged} to check later in Check reads.` : ""}`) : null,
      problems.length ? el("ul", {}, problems.map((p) => el("li", { class: "wrong" }, p))) : null,
      stepButtons(1, () => (questions.length ? goTo(3) : say("Add at least one paper first.", true)), "Next")];
  },

  () => {
    const files = picker_(true);
    const added = el("p", { class: "found" }, "");
    api(`${wizardPath()}/notes`).then((result) => { added.textContent = result.files.length ? `Added: ${result.files.join(", ")}` : ""; }).catch(() => {});
    files.addEventListener("change", () => busy(files, "Reading your notes.", async () => {
      const result = await sendFiles(`${wizardPath()}/notes`, files.files);
      added.textContent = `Added: ${result.files.join(", ")}`;
      say(result.problems.length ? `Could not read: ${result.problems.join(", ")}` : "Notes added.", result.problems.length > 0);
    }));
    return [el("h2", {}, "Add your notes"), el("p", {}, "Optional. Answers are built from your notes."), el("label", {}, "Notes files", files), added, stepButtons(2, () => goTo(4), "Next")];
  },

  () => {
    const date = el("input", { type: "date", min: dayString(1) });
    const next = async () => {
      if (!date.value || date.value <= dayString()) return say("Pick a future exam date.", true);
      slug = wizard.slug;
      remember("examDate", date.value);
      await publishDate(wizard.slug, date.value);
      closeWizard(wizard.slug).catch((error) => say(error.message, true));
    };
    return [el("h2", {}, "When is your exam?"), el("label", {}, "Exam date", date), stepButtons(3, next, "Start studying")];
  },
];

function drawWizard() {
  view.replaceChildren(
    el("p", { class: "kicker" }, `Step ${noAi && wizard.step > 3 ? wizard.step : wizard.step + 1} of ${STEPS.length - (noAi ? 1 : 0)}: ${STEPS[wizard.step]}`),
    el("ol", { class: "steps", "aria-hidden": "true" }, STEPS.map((label, i) => noAi && i === 3 ? null : el("li", { class: i < wizard.step ? "past" : i === wizard.step ? "now" : "" }, label))),
    card("yellow wizard", stepViews[wizard.step]()));
}

document.getElementById("new-subject").replaceWith(el("button", { id: "new-subject", class: "quiet", type: "button", onclick: openWizard }, "+ New subject"));

async function boot() {
  let wanted = "";
  try { wanted = localStorage.getItem("subject"); } catch {}
  try {
    await loadSubjects();
    if (share) return;
    if (hosted && await restoreCopies()) await loadSubjects(wanted);
    const { subjects } = await api("/api/subjects");
    wizard.sample = subjects.some((s) => s.slug === "sample-synthetic-os");
    wizard.ready = [];
    for (const s of subjects.filter((x) => !x.synthetic)) {
      let kept = "";
      try { kept = JSON.parse(localStorage.getItem(`${s.slug}:examDate`)) || ""; } catch {}
      if (kept && !s.exam_date) await publishDate(s.slug, kept);
      if (isReady(await api(`/api/subjects/${s.slug}`))) wizard.ready.push(s.slug);
    }
    if (!wizard.ready.length) openWizard();
    else if (!wizard.ready.includes(slug) && !data?.synthetic) await loadSubjects(wizard.ready[0]);
  } catch (error) {
    say(error.message, true);
  } finally {
    document.body.classList.remove("booting");
  }
}

boot();

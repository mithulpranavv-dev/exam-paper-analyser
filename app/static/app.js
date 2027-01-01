const view = document.getElementById("view");
const picker = document.getElementById("subject");
const tabs = [
  ["today", "Today"], ["heatmap", "Heatmap"], ["topics", "Topics"], ["search", "Search"], ["insights", "Insights"], ["quiz", "Quiz"],
  ["check", "Check reads"], ["backtest", "Backtest"], ["add", "Add papers"], ["feedback", "Feedback"],
];
let data = null;
let share = false;
let hosted = false;
let noAi = false;
let provider = "";
let current = "today";
let slug = "";

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (value !== false && value !== null && value !== undefined) node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

const memory = {};
const scope = (key) => `${slug}:${key}`;
function recall(key, fallback) {
  try {
    const raw = localStorage.getItem(scope(key));
    return raw === null ? fallback : JSON.parse(raw);
  } catch {
    return memory[scope(key)] ?? fallback;
  }
}
function remember(key, value) {
  memory[scope(key)] = value;
  try { localStorage.setItem(scope(key), JSON.stringify(value)); } catch {}
}

function say(message, bad) {
  const box = document.getElementById("notice");
  box.textContent = message;
  box.className = bad ? "bad" : "";
  box.hidden = !message;
}

async function api(path, method = "GET", body) {
  const options = { method, headers: {} };
  if (body instanceof FormData) options.body = body;
  else if (body) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const json = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof json.detail === "string" ? json.detail : response.status === 422 ? "Please check what you entered" : `The server could not do that (error ${response.status}). Wait a minute, then try again.`);
  if (hosted && method !== "GET") await keepCopy(path, method);
  return json;
}

const base = () => `/api/subjects/${slug}`;
const examDate = () => recall("examDate", null) ?? data?.exam_date ?? "";
async function publishDate(name, value) {
  if (share) return;
  try {
    await api(`/api/subjects/${name}/exam-date`, "PUT", { date: value || null });
    if (data?.slug === name) data.exam_date = value || null;
  } catch (error) {
    say(error.message, true);
  }
}
const topicById = () => Object.fromEntries((data?.topics || []).map((t) => [t.id, t]));
const ranked = () => data?.ranking?.topics || [];
const percent = (x) => `${Math.round(x * 100)}%`;

async function loadSubjects(preferred) {
  const result = await api("/api/subjects");
  share = result.share;
  hosted = result.public;
  noAi = hosted && !result.ai;
  provider = result.provider;
  if (hosted && result.ai) signInBar(result.signed);
  const real = result.subjects.filter((s) => !s.synthetic);
  const visible = share && real.length ? real : result.subjects;
  picker.replaceChildren(...visible.map((s) => el("option", { value: s.slug }, s.slug)));
  const names = visible.map((s) => s.slug);
  let saved = "";
  try { saved = localStorage.getItem("subject"); } catch {}
  slug = [preferred, saved, names[0]].find((n) => names.includes(n)) || "";
  picker.value = slug;
  try { localStorage.setItem("subject", slug); } catch {}
  if (!slug) current = share ? "feedback" : "add";
  if (hosted) privacyNote();
  await refresh();
}

async function refresh() {
  data = slug ? await api(base()) : null;
  document.getElementById("synthetic").hidden = !data?.synthetic;
  document.getElementById("new-subject").hidden = share;
  render();
}

function render() {
  const nav = document.getElementById("tabs");
  nav.replaceChildren(...tabs.filter(([id]) => !(share && (id === "add" || id === "check"))).map(([id, label]) => {
    const count = id === "check" && data ? data.questions.filter((q) => q.flags.length).length : 0;
    return el("button", { "aria-current": id === current ? "page" : null, onclick: () => { current = id; say(""); render(); window.scrollTo(0, 0); } },
      label, count ? el("b", {}, String(count)) : null);
  }));
  const position = tabs.findIndex(([id]) => id === current);
  document.getElementById("kicker").textContent = `${String(position + 1).padStart(2, "0")} — ${tabs[position][1]}`;
  view.replaceChildren();
  if (!slug && !["add", "feedback"].includes(current)) {
    view.append(card("yellow", el("h2", {}, "No subject yet"), el("p", {}, "Open Add papers and create your first subject.")));
    return;
  }
  if (data?.problems.length && !share) view.append(card("pink", el("h2", {}, "Problems while reading"), el("ul", {}, data.problems.map((p) => el("li", {}, p)))));
  views[current]();
}

const card = (colour, ...children) => el("section", { class: `card ${colour}` }, ...children);

function pastQuestions(topic) {
  if (!topic.questions.length) return el("p", { class: "small" }, "No past questions for this topic in these papers.");
  return el("details", {},
    el("summary", {}, `${topic.questions.length} past question${topic.questions.length > 1 ? "s" : ""}`),
    el("ul", {}, topic.questions.map(questionItem)));
}

function choice(all, options) {
  return el("select", {}, el("option", { value: "" }, all), options.map(([value, label]) => el("option", { value }, String(label))));
}

function meter(label, share, value) {
  const fill = el("i", {});
  fill.style.width = `${Math.round(share * 100)}%`;
  return el("div", { class: "meter" }, el("div", {}, el("span", {}, label), el("b", {}, value)), el("div", { class: "track" }, fill));
}

function progressCard() {
  const done = new Set(recall("done", []));
  const count = ranked().filter((t) => done.has(t.id)).length;
  const units = [...new Set(ranked().map((t) => t.unit))].sort((a, b) => a - b);
  return card("white", el("h3", {}, "Your progress"), meter("All topics", count / ranked().length, `${count} of ${ranked().length}`),
    units.map((u) => {
      const members = ranked().filter((t) => t.unit === u);
      const part = members.filter((t) => done.has(t.id)).length;
      return meter(`Unit ${u}`, part / members.length, `${part} of ${members.length}`);
    }),
    count ? el("button", { class: "quiet", onclick: () => confirm("Clear your done marks?") && (remember("done", []), render()) }, "Reset progress") : null);
}

const timer = { length: 25 * 60, left: 25 * 60, end: 0, handle: 0 };
const clock = () => `${String(Math.floor(timer.left / 60)).padStart(2, "0")}:${String(timer.left % 60).padStart(2, "0")}`;

function tick() {
  timer.left = Math.max(0, Math.round((timer.end - Date.now()) / 1000));
  const face = document.getElementById("clock");
  if (face) face.textContent = clock();
  if (!timer.left) {
    clearInterval(timer.handle);
    timer.handle = 0;
    timer.left = timer.length;
    say("Focus session finished. Take a short break.");
    if (current === "today") render();
  }
}

function timerCard() {
  const run = () => {
    if (timer.handle) {
      clearInterval(timer.handle);
      timer.handle = 0;
    } else {
      timer.end = Date.now() + timer.left * 1000;
      timer.handle = setInterval(tick, 500);
    }
    render();
  };
  return card("mint", el("h3", {}, "Focus timer"), el("div", { id: "clock" }, clock()),
    el("div", { class: "buttons" }, el("button", { onclick: run }, timer.handle ? "Pause" : "Start"),
      [15, 25, 50].map((minutes) => el("button", { class: "quiet", onclick: () => { clearInterval(timer.handle); timer.handle = 0; timer.length = timer.left = minutes * 60; render(); } }, `${minutes} min`))));
}

function download(name, type, content) {
  const link = el("a", { href: URL.createObjectURL(new Blob([content], { type })), download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function saveCsv() {
  const lookup = topicById();
  const cell = (value) => {
    const text = String(value ?? "");
    return `"${(/^[=+\-@]/.test(text) ? `'${text}` : text).replaceAll('"', '""')}"`;
  };
  const rows = [["year", "marks", "unit", "topic", "question"], ...data.questions.map((q) => [q.year, q.marks, q.unit, lookup[q.topic]?.name, q.text])];
  download(`${slug}-questions.csv`, "text/csv", rows.map((r) => r.map(cell).join(",")).join("\r\n"));
}

function saveCalendar(plan, lookup) {
  const clean = (text) => text.replace(/([\\;,])/g, "\\$1");
  const stamp = new Date().toISOString().replace(/[-:]|\.\d{3}/g, "");
  const events = plan.filter((d) => d.topics.length).flatMap((d) => ["BEGIN:VEVENT", `UID:${slug}-${d.date}@exam-paper-analyser`, `DTSTAMP:${stamp}`,
    `DTSTART;VALUE=DATE:${d.date.replaceAll("-", "")}`, `SUMMARY:${clean(`${d.kind === "revise" ? "Revise" : "Study"}: ${slug}`)}`,
    `DESCRIPTION:${clean(d.topics.map((id) => lookup[id].name).join(", "))}`, "END:VEVENT"]);
  download(`${slug}-study-plan.ics`, "text/calendar", ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//exam-paper-analyser//EN", ...events, "END:VCALENDAR", ""].join("\r\n"));
}

function flowChart(steps) {
  return el("div", { class: "flow" }, steps.map(([from, to]) => el("div", {}, el("span", {}, from), el("b", {}, "→"), el("span", {}, to))));
}

function pagePictures(pages, openFirst) {
  return pages.filter((p) => p.picture).map((p, i) => el("details", { open: i === 0 && openFirst },
    el("summary", {}, `Your notes: ${p.file}, page ${p.page}`), el("img", { class: "notepage", loading: "lazy", alt: `${p.file} page ${p.page}`, src: `${base()}/notes/page/${p.id}` })));
}

function answerView(result, again) {
  const verdict = (c) => (c.ok === true ? "Arithmetic matches" : c.ok === false ? "Arithmetic is WRONG" : "Could not check");
  return el("div", { class: "answer" },
    el("p", { class: "chips" }, el("span", { class: result.from_notes ? "" : "flag" }, result.from_notes ? "Based on your notes" : "Not from your notes"),
      result.checked ? el("span", {}, share ? "Checked by the owner" : "Checked by you") : el("span", { class: "flag" }, "AI answer, check it"), el("span", {}, result.model)),
    el("div", { class: "answertext" }, result.answer),
    result.kinds.includes("maths") ? el("div", {}, el("p", { class: "small" }, result.checks.length ? "Only these sums were rechecked, not the method." : "Maths not verified."),
      el("ul", {}, result.checks.map((c) => el("li", { class: c.ok === false ? "wrong" : "" }, `${c.line} : ${verdict(c)}`)))) : null,
    result.flow.length ? el("div", {}, el("p", { class: "small" }, "Simple AI drawn flow. It is not a full exam diagram."), flowChart(result.flow)) : null,
    pagePictures(result.pages, result.kinds.includes("diagram")),
    again.length ? el("div", { class: "buttons" }, again) : null);
}

function answerBox(q) {
  const box = el("div", {});
  const subject = base();
  const edit = (style, text) => {
    const area = el("textarea", { rows: 12, maxlength: 8000 });
    area.value = text;
    box.replaceChildren(el("label", {}, "Your checked answer", area), el("div", { class: "buttons" },
      el("button", { onclick: async () => {
        try { show(await api(`${subject}/questions/${q.id}/answer`, "PUT", { answer: area.value, style })); say("Saved as checked."); }
        catch (error) { say(error.message, true); }
      } }, "Save as checked"),
      el("button", { class: "quiet", onclick: () => (text ? load(style, false) : reset()) }, "Cancel")));
  };
  const show = (result) => box.replaceChildren(answerView(result, [
    noAi ? null : el("button", { class: "quiet", onclick: () => load(result.style === "short" ? "long" : "short", false) }, result.style === "short" ? "Longer answer" : "Shorter answer"),
    share ? null : el("button", { class: "quiet", onclick: () => edit(result.style, result.answer) }, "Edit and check"),
    share || noAi ? null : el("button", { class: "quiet", onclick: () => (!result.checked || confirm("Replace your checked answer with a new AI answer?")) && load(result.style, true) }, "Answer again")].filter(Boolean)));
  const load = async (style, again) => {
    box.replaceChildren(el("p", { class: "small" }, "Writing the answer. This can take a minute."));
    try {
      show(await api(`${subject}/questions/${q.id}/answer`, "POST", { style, again }));
    } catch (error) {
      const own = style === "auto" ? ((q.marks || 13) <= 3 ? "short" : "long") : style;
      if (noAi) return edit(own, "");
      box.replaceChildren(el("p", { class: "small wrong" }, error.message), el("div", { class: "buttons" },
        el("button", { class: "quiet", onclick: () => load(style, again) }, "Try again"),
        share ? null : el("button", { class: "quiet", onclick: () => edit(own, "") }, "Write my own answer")));
    }
  };
  const reset = () => box.replaceChildren(el("button", { class: "quiet", onclick: () => load("auto", false) }, noAi ? "My answer" : "Show answer"));
  reset();
  return box;
}

function questionItem(q) {
  return el("li", {}, el("b", {}, `${q.year} · ${q.marks || "?"} marks `), q.text, answerBox(q));
}

function markTopic(topic, knew) {
  const shaky = recall("shaky", []).filter((x) => x !== topic);
  remember("shaky", knew ? shaky : [...shaky, topic]);
}

function mcqView(holder, model) {
  if (!ranked().length) return void holder.replaceChildren(card("yellow", el("p", {}, "Add a syllabus and papers first.")));
  const units = [...new Map([...data.topics].sort((a, b) => a.unit - b.unit).map((t) => [t.unit, t.unit_title]))];
  const unit = el("select", {}, units.map(([n, title]) => el("option", { value: n }, `Unit ${n}: ${title}`)));
  const area = el("div", {});
  const subject = base();
  const start = () => {
    const topics = ranked().filter((t) => t.unit === Number(unit.value));
    const total = 10;
    const seen = [];
    let index = 0;
    let score = 0;
    const step = async () => {
      if (index >= total) return area.replaceChildren(card("yellow", el("h2", {}, `You scored ${score} of ${seen.length}`), el("p", {}, "Topics you got wrong now get more time in your study plan.")));
      const topic = topics[index % topics.length];
      area.replaceChildren(card("white", el("p", {}, `Writing question ${index + 1} of ${total}...`)));
      let q;
      try {
        q = await api(`${subject}/mcq`, "POST", { topic: topic.id, seen });
      } catch (error) {
        return area.replaceChildren(card("orange", el("p", {}, error.message), el("div", { class: "buttons" }, el("button", { onclick: step }, "Try again"), el("button", { class: "quiet", onclick: () => { index += 1; step(); } }, "Skip topic"))));
      }
      if (!area.isConnected) return;
      seen.push(q.id);
      const after = el("div", {});
      const options = q.options.map((text, i) => el("button", { class: "quiet option", onclick: () => {
        options.forEach((b, j) => { b.disabled = true; if (j === q.answer) b.classList.add("right"); });
        const right = i === q.answer;
        if (!right) options[i].classList.add("bad");
        score += right ? 1 : 0;
        markTopic(q.topic_id, right);
        if (!right) addMiss(q);
        after.replaceChildren(el("p", { class: "big" }, right ? "Correct." : "Not correct."), el("p", {}, q.why),
          el("div", { class: "buttons" }, el("button", { onclick: () => { index += 1; step(); } }, "Next question"),
            el("button", { class: "warn", onclick: async () => {
              try { await api(`${subject}/mcq/${q.id}/report`, "POST"); dropMiss(q.id); score -= right ? 1 : 0; seen.splice(seen.indexOf(q.id), 1); index += 1; step(); } catch (error) { say(error.message, true); }
            } }, "Report wrong question")));
      } }, text));
      area.replaceChildren(card("white quizcard", el("p", { class: "small" }, `Question ${index + 1} of ${total} · ${topic.name} · ${q.from_notes ? "from your notes" : "not from your notes"}`),
        el("h3", {}, q.question), el("div", { class: "options" }, options), after));
    };
    step();
  };
  holder.replaceChildren(card("mint", el("h2", {}, "Unit quiz"), el("p", {}, `10 multiple choice questions on the unit's top ranked topics, written by ${model}. AI can be wrong, so report bad ones.`),
    el("label", {}, "Unit", unit), el("button", { onclick: start }, "Start quiz")), area);
}

function selfQuiz(holder, message) {
  const area = el("div", {});
  const start = async () => {
    try {
      const { questions } = await api(`${base()}/quiz`, "POST", { size: 8, shaky: recall("shaky", []) });
      let index = 0;
      let good = 0;
      const step = () => {
        const q = questions[index];
        if (!q) return area.replaceChildren(card("yellow", el("h2", {}, questions.length ? `You knew ${good} of ${questions.length}` : "No questions yet")));
        const rate = (knew) => { markTopic(q.topic_id, knew); good += knew ? 1 : 0; index += 1; step(); };
        area.replaceChildren(card("white quizcard", el("p", { class: "small" }, `Question ${index + 1} of ${questions.length} · asked in ${q.year} · ${q.marks || "?"} marks`), el("h3", {}, q.text),
          el("div", { class: "buttons" }, el("button", { onclick: () => rate(true) }, "I knew it"), el("button", { class: "warn", onclick: () => rate(false) }, "Need to revise"))));
      };
      step();
    } catch (error) { say(error.message, true); }
  };
  holder.replaceChildren(noAi ? card("orange", el("h2", {}, "Self check"), el("p", {}, "See past questions one by one and rate yourself.")) : card("orange", el("h2", {}, "MCQ quiz needs the AI model"), el("p", {}, message), el("p", {}, "Until then, you can rate yourself on past questions.")),
    card("mint", el("button", { onclick: start }, "Start self check")), area);
}

function notesCard() {
  const input = el("input", { type: "file", multiple: true, accept: ".pdf,.txt,image/*" });
  const list = el("p", { class: "small" }, "Checking notes...");
  const subject = base();
  api(`${subject}/notes`).then(({ files }) => { list.textContent = files.length ? `Added: ${files.join(", ")}` : "No notes yet."; }).catch(() => {});
  return card("mint", el("h2", {}, "Your notes, for answers"), el("p", {}, `Add notes with diagrams. Answers and quiz questions are built from them. ${hosted ? `Parts of them are sent to ${provider} to write answers.` : "Files stay on this Mac."}`), list,
    el("label", {}, "PDF, photos or text", input),
    el("div", { class: "buttons" },
      el("button", { onclick: async (e) => {
        if (!input.files.length) return say("Choose a file.", true);
        const form = new FormData();
        for (const file of input.files) form.append("files", file);
        e.target.disabled = true;
        say("Reading your notes.");
        try {
          const result = await api(`${subject}/notes`, "POST", form);
          await refresh();
          say(result.problems.length ? `Could not read: ${result.problems.join(", ")}` : "Notes added.", result.problems.length > 0);
        } catch (error) { say(error.message, true); e.target.disabled = false; }
      } }, "Upload notes"),
      el("button", { class: "warn", onclick: () => confirm("Remove all notes and saved answers?") && act(api(`${subject}/notes`, "DELETE"), "Notes removed.") }, "Remove notes")));
}

const views = {
  today() {
    const saved = examDate();
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const days = saved ? Math.round((new Date(`${saved}T00:00:00`) - today) / 86400000) : 0;
    const input = el("input", { type: "date", value: saved });
    input.addEventListener("change", () => { remember("examDate", input.value); publishDate(slug, input.value); render(); });
    view.append(card("yellow hero",
      el("div", { class: "count" }, el("strong", {}, days > 0 ? String(days) : "?"), el("span", {}, days === 1 ? "day left" : "days left")),
      el("label", {}, "Your exam date", input)));
    if (ranked().length) view.append(el("div", { class: "grid" }, progressCard(), timerCard()));
    if (!ranked().length) return void view.append(card("mint", el("p", {}, "Add the syllabus to get a study plan.")));
    if (days <= 0) return void view.append(card("mint", el("p", {}, saved ? "That date is today or in the past. Pick your next exam date." : "Pick your exam date to see what to study today.")));
    const holder = el("div", {});
    view.append(el("h2", { class: "title" }, "What to study today"), holder);
    api(`${base()}/plan`, "POST", { days: Math.min(days, 180), shaky: recall("shaky", []), done: recall("done", []) }).then(({ days: plan }) => {
      const lookup = Object.fromEntries(ranked().map((t) => [t.id, t]));
      const colours = ["pink", "mint", "orange", "white"];
      const first = plan[0];
      holder.append(el("div", { class: "grid" }, first.topics.map((id, i) => {
        const topic = lookup[id];
        const done = recall("done", []).includes(id);
        return card(`${colours[i % 4]} sticky${done ? " done" : ""}`,
          el("p", { class: "small" }, `Unit ${topic.unit} · priority ${topic.rank}`),
          el("h3", {}, topic.name),
          el("p", {}, topic.reason),
          pastQuestions(topic),
          el("button", { onclick: () => { const list = recall("done", []); remember("done", done ? list.filter((x) => x !== id) : [...list, id]); render(); } }, done ? "Not done yet" : "Mark as done"));
      })));
      if (!first.topics.length) holder.append(card("mint", el("p", {}, "All topics are marked done. Take a quiz to check them.")));
      holder.append(el("div", { class: "buttons spaced" }, el("button", { class: "quiet", onclick: () => saveCalendar(plan, lookup) }, "Add plan to calendar")));
      if (plan.length > 1) holder.append(el("h2", { class: "title" }, "Next days"), card("white", el("ol", { class: "days" }, plan.slice(1).map((day) =>
        el("li", {}, el("b", {}, `Day ${day.day} · ${day.date}${day.kind === "revise" ? " · revise" : ""}`), el("span", {}, day.topics.map((id) => lookup[id].name).join(", ") || "Rest or catch up"))))));
    }).catch((error) => say(error.message, true));
  },

  heatmap() {
    if (!ranked().length || !data.years.length) return void view.append(card("yellow", el("p", {}, "Add a syllabus and papers to see the heatmap.")));
    const rows = [...ranked()].sort((a, b) => a.unit - b.unit || a.id.localeCompare(b.id, undefined, { numeric: true }));
    const top = Math.max(1, ...rows.map((t) => Math.max(0, ...data.years.map((y) => marks(t, y)))));
    function marks(topic, year) { return topic.questions.filter((q) => q.year === year).reduce((sum, q) => sum + (q.marks || 1), 0); }
    const detail = el("div", {});
    const body = rows.map((topic) => el("tr", {}, el("th", { scope: "row" }, el("small", {}, `U${topic.unit}`), topic.name), data.years.map((year) => {
      const value = marks(topic, year);
      const level = value ? Math.min(4, Math.ceil((value / top) * 4)) : 0;
      return el("td", {}, el("button", { class: `heat h${level}`, "aria-label": `${topic.name}, ${year}, ${value} marks`, onclick: () => {
        const asked = topic.questions.filter((q) => q.year === year);
        detail.replaceChildren(card("white", el("h3", {}, `${topic.name} · ${year}`), asked.length ? el("ul", {}, asked.map(questionItem)) : el("p", {}, "Not asked that year.")));
        detail.scrollIntoView({ behavior: "smooth", block: "nearest" });
      } }, value ? String(value) : ""));
    })));
    view.append(el("h2", { class: "title" }, "Marks by topic and year"), el("p", {}, "Tap a square to see the questions."),
      el("div", { class: "card white scroll" }, el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Topic"), data.years.map((y) => el("th", {}, String(y))))), el("tbody", {}, body))), detail);
  },

  topics() {
    if (!ranked().length) return void view.append(card("yellow", el("p", {}, "Add a syllabus to rank topics.")));
    const method = data.ranking.method === "model" ? "the model" : "simple frequency counting";
    view.append(el("h2", { class: "title" }, "Revision order"), el("p", {}, `Ranked by ${method}. Every topic is listed; low rank does not mean skip.`));
    const colours = ["pink", "orange", "yellow", "mint"];
    view.append(el("div", { class: "stack" }, ranked().map((t) => card(`${colours[Math.min(3, Math.floor((t.rank - 1) / ranked().length * 4))]} row`,
      el("div", { class: "rank" }, String(t.rank)),
      el("div", {}, el("h3", {}, t.name), el("p", { class: "small" }, `Unit ${t.unit}: ${t.unit_title}`), el("p", {}, t.reason), pastQuestions(t))))));
  },

  quiz() {
    const holder = el("div", {});
    view.append(holder);
    api("/api/model").then((status) => (status.ready ? mcqView(holder, status.model) : selfQuiz(holder, status.message))).catch((error) => say(error.message, true));
  },

  check() {
    const flagged = data.questions.filter((q) => q.flags.length);
    const all = recall("showAll", false);
    view.append(el("h2", { class: "title" }, `${flagged.length} of ${data.questions.length} to check`),
      el("p", {}, "Reading is not perfect. Fix these, then the ranking updates. A topic can be wrong even when it is not flagged."),
      el("button", { class: "quiet", onclick: () => { remember("showAll", !all); render(); } }, all ? "Show flagged only" : "Show all questions"));
    const list = all ? data.questions : flagged;
    view.append(el("div", { class: "stack" }, list.map(editor)), newQuestion());
  },

  backtest() {
    if (!data.ranking) return void view.append(card("yellow", el("p", {}, "Add a syllabus and at least 3 years of papers.")));
    const result = data.ranking.backtest;
    view.append(card(result.model_is_better ? "mint" : "orange", el("h2", {}, "Does the model beat counting?"), el("p", { class: "big" }, result.verdict)));
    if (result.runs.length) view.append(el("div", { class: "card white scroll" }, el("table", { class: "plain" },
      el("thead", {}, el("tr", {}, ["Hidden year", "Trained on", "Model", "Counting"].map((h) => el("th", {}, h)))),
      el("tbody", {}, result.runs.map((r) => el("tr", {}, el("td", {}, String(r.year)), el("td", {}, `${r.train_years[0]}–${r.train_years.at(-1)}`), el("td", {}, percent(r.model.marks_coverage)), el("td", {}, percent(r.frequency.marks_coverage))))))));
    const detail = el("div", {});
    if (result.runs.length) view.append(card("yellow", el("h3", {}, "Hide one year and compare"), el("div", { class: "buttons" }, result.runs.map((r) => el("button", { class: "quiet", onclick: () => show(r.year) }, String(r.year))))), detail);
    view.append(card("white", el("p", {}, "Each number is the share of the hidden paper's marks that fell in the top ranked topics. Only earlier years are used. Topic labels come from automatic matching plus your fixes, so wrong labels change these numbers.")));
    async function show(year) {
      try {
        const run = await api(`${base()}/backtest/${year}`);
        const lookup = topicById();
        const column = (name, ids) => card("white", el("h3", {}, name), el("ol", {}, ids.map((id) => el("li", { class: run.actual.includes(id) ? "hit" : "" }, `${run.actual.includes(id) ? "✔ " : ""}${lookup[id].name}`))));
        detail.replaceChildren(el("p", {}, `Top ${run.k} topics chosen without seeing ${year}. A tick means that year asked it.`), el("div", { class: "grid" }, column("Model", run.model_top), column("Counting", run.frequency_top)));
      } catch (error) { say(error.message, true); }
    }
  },

  search() {
    if (!data.questions.length) return void view.append(card("yellow", el("p", {}, "Add papers to search them.")));
    const word = el("input", { type: "search", placeholder: "paging, deadlock, explain", value: recall("search", "") });
    const year = choice("All years", data.years.map((y) => [y, y]));
    const unit = choice("All units", [...new Set(data.topics.map((t) => t.unit))].map((u) => [u, `Unit ${u}`]));
    const mark = choice("All marks", [...new Set(data.questions.map((q) => q.marks).filter(Boolean))].sort((a, b) => a - b).map((m) => [m, `${m} marks`]));
    const results = el("div", {});
    const show = () => {
      remember("search", word.value);
      const terms = word.value.toLowerCase().split(/\s+/).filter(Boolean);
      const lookup = topicById();
      const found = data.questions.filter((q) => terms.every((t) => `${q.text} ${lookup[q.topic]?.name || ""}`.toLowerCase().includes(t))
        && (!year.value || q.year === Number(year.value)) && (!unit.value || q.unit === Number(unit.value)) && (!mark.value || q.marks === Number(mark.value)));
      results.replaceChildren(el("p", { class: "small" }, `${found.length} question${found.length === 1 ? "" : "s"}`),
        ...found.slice(0, 100).map((q) => card("white", el("p", { class: "chips" }, el("span", {}, String(q.year)), el("span", {}, `${q.marks || "?"} marks`), el("span", {}, lookup[q.topic]?.name || "No topic")), el("p", {}, q.text), answerBox(q))));
    };
    [word, year, unit, mark].forEach((field) => field.addEventListener("input", show));
    view.append(el("h2", { class: "title" }, "Search past questions"), card("white", el("label", {}, "Words", word), el("div", { class: "fields" }, el("label", {}, "Year", year), el("label", {}, "Unit", unit), el("label", {}, "Marks", mark)),
      el("button", { class: "quiet", onclick: () => saveCsv() }, "Download all as CSV")), results);
    show();
  },

  insights() {
    if (!data.questions.length || !data.topics.length) return void view.append(card("yellow", el("p", {}, "Add a syllabus and papers to see insights.")));
    const total = data.questions.reduce((sum, q) => sum + (q.marks || 0), 0) || 1;
    const units = [...new Map(data.topics.map((t) => [t.unit, t.unit_title]))];
    view.append(el("h2", { class: "title" }, "Where the marks went"),
      el("div", { class: "card white" }, units.map(([unit, title]) => {
        const share = data.questions.filter((q) => q.unit === unit).reduce((sum, q) => sum + (q.marks || 0), 0) / total;
        return meter(`Unit ${unit}: ${title}`, share, percent(share));
      })));
    const lookup = topicById();
    view.append(el("h2", { class: "title" }, "Asked in more than one year"), el("p", {}, "Questions with very similar wording. Reworded repeats can be missed."));
    if (!data.repeats.length) view.append(card("white", el("p", {}, "None found.")));
    view.append(...data.repeats.slice(0, 30).map((r) => card("white", el("p", { class: "chips" }, r.years.map((y) => el("span", {}, String(y))), el("span", { class: "flag" }, lookup[r.topic]?.name || "No topic")), el("p", {}, r.text))));
  },

  add() {
    const fresh = el("input", { placeholder: "data-structures", maxlength: 60 });
    view.append(card("mint", el("h2", {}, "New subject"), el("p", {}, "Add as many subjects as you like."), el("label", {}, "Subject name", fresh),
      el("button", { onclick: async () => {
        if (!fresh.value.trim()) return say("Type a subject name.", true);
        try {
          const made = await api("/api/subjects", "POST", { name: fresh.value });
          await loadSubjects(made.slug);
          say(`Created ${made.slug}. Now add its syllabus and papers.`);
        } catch (error) { say(error.message, true); }
      } }, "Create subject")));
    if (!data) return;
    if (!noAi) view.append(notesCard());
    if (data.synthetic) return void view.append(card("orange", el("p", {}, "This is the made-up sample. Create your own subject to upload papers.")));
    const syllabusFile = el("input", { type: "file", multiple: true, accept: ".pdf,.txt,image/*" });
    const paperFiles = el("input", { type: "file", multiple: true, accept: ".pdf,.txt,image/*" });
    const rows = el("div", {});
    let picked = [];
    paperFiles.addEventListener("change", () => {
      picked = [...paperFiles.files].map((file) => ({ file, year: el("input", { type: "number", min: 1990, max: 2100, placeholder: "Year", value: file.name.match(/(?:19|20)\d{2}/)?.[0] }) }));
      rows.replaceChildren(...picked.map((p) => el("div", { class: "filerow" }, el("span", {}, p.file.name), p.year)));
    });
    const send = async (kind, files, year) => {
      const form = new FormData();
      for (const file of files) form.append("files", file);
      form.append("kind", kind);
      if (year) form.append("year", year);
      await api(`${base()}/upload`, "POST", form);
    };
    const run = async (button, work) => {
      button.disabled = true;
      say("Reading. Scans and photos can take a minute.");
      try {
        await work();
        await refresh();
        say("Done. Open Check reads to fix anything read badly.");
      } catch (error) { await refresh(); say(error.message, true); }
    };
    view.append(card("yellow", el("h2", {}, `1. Syllabus for ${slug}`), el("label", {}, "PDF, photos or text", syllabusFile),
      el("button", { onclick: (e) => syllabusFile.files.length ? run(e.target, () => send("syllabus", syllabusFile.files)) : say("Choose a file.", true) }, "Upload syllabus")));
    view.append(card("pink", el("h2", {}, "2. Question papers"), el("label", {}, "Pick all years together. Pages of one year share the same year.", paperFiles), rows,
      el("button", { onclick: (e) => {
        if (!picked.length || picked.some((p) => !p.year.value)) return say("Choose files and give each one a year.", true);
        const groups = {};
        picked.forEach((p) => (groups[p.year.value] ||= []).push(p.file));
        run(e.target, async () => {
          for (const [year, files] of Object.entries(groups)) await send("paper", files.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })), year);
        });
      } }, "Upload papers"), el("p", { class: "small" }, hosted ? "Uploading a year again replaces it. Files are deleted after reading." : "Uploading a year again replaces it. Files stay on this Mac.")));
    if (data.years.length) view.append(card("white", el("h2", {}, "Papers added"), data.years.map((year) => el("div", { class: "filerow" },
      el("span", {}, `${year} · questions read: ${data.questions.filter((q) => q.year === year).length}`),
      el("button", { class: "warn", onclick: () => confirm(`Remove the ${year} paper and your fixes for it?`) && act(api(`${base()}/years/${year}`, "DELETE"), "Removed.") }, "Remove")))));
    const text = el("textarea", { rows: 14, placeholder: "Unit 1: Title\nFirst topic; second topic" });
    text.value = data.syllabus_text;
    view.append(card("white", el("h2", {}, "3. Type or fix topics"), el("p", {}, "Keep 'Unit 1: Title' lines. Separate topics with semicolons."), text,
      el("button", { onclick: () => act(api(`${base()}/syllabus`, "PUT", { text: text.value }), "Topics saved.") }, "Save topics")));
    view.append(card("orange", el("h2", {}, "Delete this subject"), el("p", {}, hosted ? `Removes ${slug} and your fixes.` : `Removes ${slug}, its files and fixes from this Mac.`),
      el("button", { class: "warn", onclick: async () => {
        if (!confirm(`Delete ${slug} for good?`)) return;
        try { await api(base(), "DELETE"); await boot(); say("Subject deleted."); } catch (error) { say(error.message, true); }
      } }, "Delete subject")));
  },

  feedback() {
    const rating = el("select", {}, [5, 4, 3, 2, 1].map((n) => el("option", { value: n }, `${n} of 5`)));
    const useful = el("select", {}, ["yes", "partly", "no"].map((v) => el("option", { value: v }, v)));
    const comment = el("textarea", { rows: 4, maxlength: 500 });
    view.append(card("pink", el("h2", {}, "Tell us what to fix"), el("p", {}, "No name, roll number, email or phone. Only the date, your two choices and your comment are saved."),
      el("label", {}, "Rating", rating), el("label", {}, "Did it help you revise?", useful), el("label", {}, "Comment (optional)", comment),
      el("button", { onclick: async (e) => {
        e.target.disabled = true;
        try { await api("/api/feedback", "POST", { rating: Number(rating.value), useful: useful.value, comment: comment.value }); say("Thank you. Saved."); comment.value = ""; }
        catch (error) { say(error.message, true); }
        e.target.disabled = false;
      } }, "Send feedback")));
  },
};

function topicSelect(value) {
  const select = el("select", {}, el("option", { value: "" }, "Choose topic"), data.topics.map((t) => el("option", { value: t.id }, `U${t.unit} · ${t.name}`)));
  select.value = value || "";
  return select;
}

async function act(request, message) {
  const y = window.scrollY;
  try {
    await request;
    await refresh();
    window.scrollTo(0, y);
    say(message);
  } catch (error) { say(error.message, true); }
}

function editor(q) {
  const text = el("textarea", { rows: 3 });
  text.value = q.text;
  const marks = el("input", { type: "number", min: 1, max: 20, value: q.marks });
  const year = el("input", { type: "number", min: 1990, max: 2100, value: q.year });
  const topic = topicSelect(q.topic);
  return card("white",
    el("p", { class: "chips" }, el("span", {}, `${q.year} · Q${q.number}`), q.flags.map((f) => el("span", { class: "flag" }, f))),
    el("label", {}, "Question", text),
    el("div", { class: "fields" }, el("label", {}, "Marks", marks), el("label", {}, "Year", year), el("label", {}, "Topic (sets the unit)", topic)),
    el("div", { class: "buttons" },
      el("button", { onclick: () => act(api(`${base()}/questions/${q.id}`, "PATCH", {
        text: text.value !== q.text ? text.value : null,
        marks: marks.value ? Number(marks.value) : null,
        year: Number(year.value),
        topic: topic.value && (topic.value !== q.topic || text.value === q.text) ? topic.value : null,
      }), "Saved.") }, "Save as correct"),
      el("button", { class: "warn", onclick: () => confirm("Delete this question?") && act(api(`${base()}/questions/${q.id}`, "DELETE"), "Deleted.") }, "Delete")));
}

function newQuestion() {
  const text = el("textarea", { rows: 3 });
  const marks = el("input", { type: "number", min: 1, max: 20 });
  const year = el("input", { type: "number", min: 1990, max: 2100, value: data.years.at(-1) });
  const topic = topicSelect("");
  return card("yellow", el("h3", {}, "Add a question that was missed"), el("label", {}, "Question", text),
    el("div", { class: "fields" }, el("label", {}, "Marks", marks), el("label", {}, "Year", year), el("label", {}, "Topic", topic)),
    el("button", { onclick: () => act(api(`${base()}/questions`, "POST", { text: text.value, year: Number(year.value), marks: marks.value ? Number(marks.value) : null, topic: topic.value || null }), "Added.") }, "Add question"));
}

document.getElementById("new-subject").addEventListener("click", () => {
  current = "add";
  say("");
  render();
  document.querySelector("#view input")?.focus();
});

picker.addEventListener("change", () => {
  slug = picker.value;
  try { localStorage.setItem("subject", slug); } catch {}
  say("");
  refresh().catch((error) => say(error.message, true));
});

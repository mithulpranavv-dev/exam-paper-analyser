const dayString = (offset = 0) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const GAPS = [1, 3];

function addMiss(q) {
  const list = recall("misses", []).filter((m) => m.q.id !== q.id);
  remember("misses", [...list, { q, step: 0, due: dayString(GAPS[0]) }]);
}

function dropMiss(id) {
  remember("misses", recall("misses", []).filter((m) => m.q.id !== id));
}

function reviewResult(id, right) {
  const list = recall("misses", []);
  const item = list.find((m) => m.q.id === id);
  if (!item) return;
  if (right && item.step >= GAPS.length - 1) return dropMiss(id);
  item.step = right ? item.step + 1 : 0;
  item.due = dayString(GAPS[item.step]);
  remember("misses", list);
}

function revisionView(holder) {
  const all = recall("misses", []);
  const due = all.filter((m) => m.due <= dayString());
  let index = 0;
  const step = (queue) => {
    const item = queue[index];
    if (!item) {
      const waiting = recall("misses", []).length;
      return holder.replaceChildren(card("yellow", el("h2", {}, queue.length ? "Revision done" : "Nothing due today"),
        el("p", {}, waiting ? `${waiting} missed question${waiting > 1 ? "s" : ""} waiting for a later day.` : "Missed quiz questions come back here after 1 day and again 3 days later."),
        waiting && !queue.length ? el("button", { class: "quiet", onclick: () => { index = 0; step(recall("misses", [])); } }, "Practise them now") : null));
    }
    const q = item.q;
    const after = el("div", {});
    const options = q.options.map((text, i) => el("button", { class: "quiet option", onclick: () => {
      options.forEach((b, j) => { b.disabled = true; if (j === q.answer) b.classList.add("right"); });
      if (i !== q.answer) options[i].classList.add("bad");
      reviewResult(q.id, i === q.answer);
      after.replaceChildren(el("p", {}, q.why), el("button", { onclick: () => { index += 1; step(queue); } }, "Next"));
    } }, text));
    holder.replaceChildren(card("white quizcard", el("p", { class: "small" }, `Revision ${index + 1} of ${queue.length}`), el("h3", {}, q.question), el("div", { class: "options" }, options), after));
  };
  step(due);
}

function flashView(holder) {
  const cards = data.questions.filter((q) => q.marks && q.marks <= 3);
  const unique = [...new Map(cards.map((q) => [q.text.toLowerCase(), q])).values()].sort(() => Math.random() - 0.5);
  let index = 0;
  const step = () => {
    const q = unique[index];
    if (!q) return holder.replaceChildren(card("yellow", el("h2", {}, unique.length ? "All cards done" : "No short questions"), el("p", {}, "Flashcards use past questions of 3 marks or less."),
      unique.length ? el("button", { onclick: () => { index = 0; step(); } }, "Start again") : null));
    const next = (knew) => { if (q.topic) markTopic(q.topic, knew); index += 1; step(); };
    holder.replaceChildren(card("white flash", el("p", { class: "small" }, `Card ${index + 1} of ${unique.length} · ${q.year} · ${q.marks} marks`), el("h3", {}, q.text), answerBox(q),
      el("div", { class: "buttons" }, el("button", { onclick: () => next(true) }, "I knew it"), el("button", { class: "warn", onclick: () => next(false) }, "Need to revise"))));
  };
  step();
}

const mock = { handle: 0 };

function mockView(holder) {
  const minutes = el("input", { type: "number", min: 5, max: 300, value: 180 });
  const subject = base();
  const start = async () => {
    try {
      const paper = await api(`${subject}/mock`, "POST");
      if (!paper.questions.length) return say("Add papers with marks first.", true);
      clearInterval(mock.handle);
      const end = Date.now() + Math.max(5, Number(minutes.value) || 180) * 60000;
      const face = el("div", { class: "mockclock" });
      const tickMock = () => {
        if (!face.isConnected) return clearInterval(mock.handle);
        const left = Math.max(0, Math.round((end - Date.now()) / 1000));
        face.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
        if (!left) { clearInterval(mock.handle); say("Time is up. Press Finish and mark your answers."); }
      };
      const list = el("div", {});
      const questions = (marking) => {
        const scores = [];
        const total = el("h3", {});
        const sum = () => { total.textContent = `Your score: ${scores.reduce((a, s) => a + (Number(s.value) || 0), 0)} of ${paper.total}`; };
        list.replaceChildren(...paper.questions.map((q, i) => {
          const mine = el("input", { type: "number", min: 0, max: q.marks, placeholder: `0 to ${q.marks}`, oninput: () => { if (Number(mine.value) > q.marks) mine.value = q.marks; sum(); } });
          if (marking) scores.push(mine);
          return card("white", el("p", { class: "small" }, `${i + 1}. ${q.marks} marks · Unit ${q.unit}`), el("p", {}, q.text), marking ? [answerBox(q), el("label", {}, "Marks you give yourself", mine)] : null);
        }));
        if (marking) { sum(); list.append(card("yellow", total, el("p", {}, "This is your own marking, not an examiner's."))); }
      };
      holder.replaceChildren(card("mint", el("p", { class: "small" }, `${paper.total} marks, pattern of the ${paper.pattern_year} paper. Past questions, not a prediction.`), face,
        el("button", { class: "quiet", onclick: () => { clearInterval(mock.handle); face.textContent = "Finished"; questions(true); } }, "Finish and mark")), list);
      questions(false);
      tickMock();
      mock.handle = setInterval(tickMock, 1000);
    } catch (error) { say(error.message, true); }
  };
  holder.replaceChildren(card("pink", el("h2", {}, "Mock exam"), el("p", {}, "A practice paper made from past questions, using the mark pattern of your latest paper."),
    el("label", {}, "Minutes", minutes), el("button", { onclick: start }, "Start mock exam")));
}

const unitQuiz = views.quiz;
let practice = "quiz";

views.quiz = () => {
  if (!data.questions.length) return void view.append(card("yellow", el("p", {}, "Add a syllabus and papers first.")));
  const due = recall("misses", []).filter((m) => m.due <= dayString()).length;
  const modes = noAi ? [["quiz", "Self check"], ["cards", "Flashcards"], ["mock", "Mock exam"]]
    : [["quiz", "Unit quiz"], ["revision", `Missed questions${due ? ` (${due})` : ""}`], ["cards", "Flashcards"], ["mock", "Mock exam"]];
  view.append(el("div", { class: "buttons modes" }, modes.map(([id, label]) => el("button", { class: id === practice ? "" : "quiet", onclick: () => { practice = id; render(); } }, label))));
  if (practice === "quiz") return void unitQuiz();
  const holder = el("div", {});
  view.append(holder);
  ({ revision: revisionView, cards: flashView, mock: mockView })[practice](holder);
};

const searchView = views.search;
views.search = () => {
  if (data.questions.length && !noAi) {
    const doubt = el("textarea", { rows: 2, maxlength: 500, placeholder: "Why can two phase locking still deadlock?" });
    const out = el("div", {});
    const subject = base();
    view.append(card("mint", el("h2", {}, "Ask a doubt"), el("label", {}, "Your doubt", doubt),
      el("button", { onclick: async (e) => {
        if (doubt.value.trim().length < 3) return say("Type your doubt.", true);
        e.target.disabled = true;
        out.replaceChildren(el("p", { class: "small" }, "Thinking. This can take a minute."));
        try {
          const result = await api(`${subject}/ask`, "POST", { question: doubt.value.trim() });
          out.replaceChildren(el("div", { class: "answer" }, el("p", { class: "chips" }, el("span", { class: "flag" }, result.found ? "AI answer from your notes, check it" : "AI general answer, not from your notes. Check it")),
            el("div", { class: "answertext" }, result.answer), pagePictures(result.pages, true)));
        } catch (error) { out.replaceChildren(el("p", { class: "small wrong" }, error.message)); }
        e.target.disabled = false;
      } }, "Ask"), out));
  }
  searchView();
};

async function sheetView(unit) {
  const answers = await api(`${base()}/answers`);
  const topics = ranked().filter((t) => t.unit === unit);
  view.replaceChildren(el("div", { class: "buttons no-print" }, el("button", { onclick: () => window.print() }, "Print or save as PDF"), el("button", { class: "quiet", onclick: render }, "Back")),
    el("div", { class: "sheet" }, el("h2", {}, `${slug} · Unit ${unit}: ${topics[0]?.unit_title || ""}`), el("p", { class: "small" }, "Topic prioritisation, not a prediction. Cover the whole syllabus."),
      topics.map((t) => el("section", {}, el("h3", {}, `${t.name} (priority ${t.rank})`), el("p", { class: "small" }, t.reason),
        el("ul", {}, [...new Map(t.questions.map((q) => [q.text.toLowerCase(), q])).values()].map((q) => el("li", {}, `${q.text} (${q.marks || "?"} marks)`,
          answers[q.id] ? el("div", { class: "answertext" }, el("b", {}, answers[q.id].checked ? "Checked answer: " : "Unchecked AI answer: "), answers[q.id].answer) : null)))))));
  window.scrollTo(0, 0);
}

const topicsView = views.topics;
views.topics = () => {
  if (ranked().length) {
    const units = [...new Set(data.topics.map((t) => t.unit))].sort((a, b) => a - b);
    const unit = choice("Choose unit", units.map((u) => [u, `Unit ${u}`]));
    view.append(card("white", el("h3", {}, "Printable revision sheet"), el("label", {}, "Unit", unit),
      el("button", { onclick: () => (unit.value ? sheetView(Number(unit.value)).catch((error) => say(error.message, true)) : say("Choose a unit.", true)) }, "Make sheet")));
  }
  topicsView();
};

views.planner = async () => {
  const holder = el("div", {});
  view.append(el("h2", { class: "title" }, "All your exams"), holder);
  try {
    const { subjects } = await api("/api/subjects");
    const own = slug;
    const key = (name) => `${name}:examDate`;
    const shown = share && subjects.some((s) => !s.synthetic) ? subjects.filter((s) => !s.synthetic) : subjects;
    const owned = Object.fromEntries(subjects.map((s) => [s.slug, s.exam_date || ""]));
    const read = (name) => { try { return JSON.parse(localStorage.getItem(key(name))) ?? owned[name]; } catch { return memory[key(name)] ?? owned[name]; } };
    const write = (name, value) => { memory[key(name)] = value; try { localStorage.setItem(key(name), JSON.stringify(value)); } catch {} };
    const local = (name, item) => { try { return JSON.parse(localStorage.getItem(`${name}:${item}`)) || []; } catch { return []; } };
    const out = el("div", {});
    const build = async () => {
      out.replaceChildren(el("p", {}, "Building your plan..."));
      const days = {};
      const skipped = [];
      const start = new Date(`${dayString()}T00:00:00`);
      for (const { slug: name } of shown) {
        const exam = read(name);
        const left = exam ? Math.round((new Date(`${exam}T00:00:00`) - start) / 86400000) : 0;
        if (left <= 0) continue;
        try {
          const detail = await api(`/api/subjects/${name}`);
          const { days: plan } = await api(`/api/subjects/${name}/plan`, "POST", { days: Math.min(left, 180), shaky: local(name, "shaky"), done: local(name, "done") });
          const lookup = Object.fromEntries(detail.topics.map((t) => [t.id, t.name]));
          for (const day of plan) if (day.topics.length) (days[day.date] ||= []).push({ name, exam, kind: day.kind, topics: day.topics.map((id) => lookup[id]) });
        } catch { skipped.push(name); }
      }
      const dates = Object.keys(days).sort();
      out.replaceChildren(skipped.length ? card("orange", el("p", {}, `Skipped, syllabus missing: ${skipped.join(", ")}`)) : "",
        ...(dates.length ? dates.map((date) => {
          const entries = days[date].sort((a, b) => a.exam.localeCompare(b.exam));
          return card("white", el("h3", {}, date === dayString() ? `Today, ${date}` : date), el("p", { class: "small" }, `${entries.reduce((n, e) => n + e.topics.length, 0)} topics`),
            el("ul", {}, entries.map((e) => el("li", {}, el("b", {}, `${e.name}${e.kind === "revise" ? " (revise)" : ""}: `), e.topics.join(", ")))));
        }) : [card("yellow", el("p", {}, "Give at least one subject a future exam date."))]));
    };
    if (own !== slug || current !== "planner") return;
    holder.append(card("yellow", shown.map(({ slug: name }) => {
      const input = el("input", { type: "date", value: read(name), "aria-label": `Exam date for ${name}` });
      input.addEventListener("change", () => { write(name, input.value); publishDate(name, input.value); });
      return el("div", { class: "filerow" }, el("span", {}, name), input);
    }), el("button", { onclick: build }, "Build one plan")), out);
    if (shown.some(({ slug: name }) => read(name) > dayString())) await build();
  } catch (error) { say(error.message, true); }
};

tabs.splice(tabs.findIndex(([id]) => id === "today") + 1, 0, ["planner", "Planner"]);
tabs.find(([id]) => id === "quiz")[1] = "Practice";

const cardSettings = {
  get(key) {
    try { return localStorage.getItem(key) || ""; } catch { return ""; }
  },
  set(key, value) {
    try { localStorage.setItem(key, value); } catch {}
  },
};

const stored = (name, key, fallback) => {
  try {
    const raw = localStorage.getItem(`${name}:${key}`);
    return raw === null ? memory[`${name}:${key}`] ?? fallback : JSON.parse(raw);
  } catch {
    return memory[`${name}:${key}`] ?? fallback;
  }
};

async function encodeCard(card) {
  let bytes = new TextEncoder().encode(JSON.stringify(card));
  let kind = "0.";
  if (window.CompressionStream) {
    const packed = new Blob([bytes]).stream().pipeThrough(new CompressionStream("deflate-raw"));
    bytes = new Uint8Array(await new Response(packed).arrayBuffer());
    kind = "1.";
  }
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return kind + btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function cardBase() {
  const typed = hosted ? "" : cardSettings.get("card-base").trim();
  if (!typed) return `${location.origin}/card/`;
  return typed.replace(/#.*$/, "").replace(/\/?$/, "/");
}

const onlyThisComputer = (address) => /^https?:\/\/(127\.0\.0\.1|localhost|0\.0\.0\.0)(:|\/)/.test(address);

async function copyText(text, box) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    box.select();
    if (!document.execCommand("copy")) return say("Select the link and copy it.", true);
  }
  say("Link copied.");
}

views.card = async () => {
  const holder = el("div", {});
  view.append(el("h2", { class: "title" }, "Share your study card"),
    el("p", {}, "One link with your exam dates, portions and what you have studied."), holder);
  const asked = current;
  try {
    const { subjects } = await api("/api/subjects");
    const real = subjects.filter((s) => !s.synthetic);
    const loaded = [];
    for (const item of real.length ? real : subjects) {
      const detail = await api(`/api/subjects/${item.slug}`);
      if (detail.topics.length) loaded.push(detail);
    }
    if (current !== asked || !holder.isConnected) return;
    if (!loaded.length) return void holder.append(card("yellow", el("p", {}, "Add a syllabus first.")));

    const result = el("div", {});
    const clear = () => result.replaceChildren();
    const name = el("input", { maxlength: 30, placeholder: "Optional", value: cardSettings.get("card-name") });
    name.addEventListener("input", () => { cardSettings.set("card-name", name.value); clear(); });
    const address = el("input", { type: "url", placeholder: "https://yourname.github.io/exam-paper-analyser/", value: cardSettings.get("card-base") });
    address.addEventListener("input", () => { cardSettings.set("card-base", address.value); clear(); });

    const picks = loaded.map((detail) => {
      const include = el("input", { type: "checkbox", checked: true });
      include.addEventListener("change", clear);
      const count = el("p", { class: "small" });
      const done = () => new Set(stored(detail.slug, "done", []));
      const tally = () => { count.textContent = `${detail.topics.filter((t) => done().has(t.id)).length} of ${detail.topics.length} topics studied`; };
      const boxes = detail.topics.map((topic) => {
        const box = el("input", { type: "checkbox", checked: done().has(topic.id) });
        box.addEventListener("change", () => {
          const list = done();
          if (box.checked) list.add(topic.id);
          else list.delete(topic.id);
          memory[`${detail.slug}:done`] = [...list];
          cardSettings.set(`${detail.slug}:done`, JSON.stringify([...list]));
          tally();
          clear();
        });
        return el("label", { class: "tick" }, box, el("span", {}, `U${topic.unit}. ${topic.name}`));
      });
      tally();
      return { detail, include, node: card("white", el("label", { class: "tick" }, include, el("b", {}, detail.slug)), count,
        el("details", {}, el("summary", {}, "Tick what you have studied"), boxes)) };
    });

    const build = async () => {
      const chosen = picks.filter((p) => p.include.checked);
      if (!chosen.length) return say("Choose at least one subject.", true);
      const payload = {
        v: 1, n: name.value.trim(), at: dayString(),
        s: chosen.map(({ detail }) => {
          const done = new Set(stored(detail.slug, "done", []));
          const shaky = new Set(stored(detail.slug, "shaky", []));
          const units = new Map();
          for (const t of detail.topics) {
            if (!units.has(t.unit)) units.set(t.unit, [t.unit, t.unit_title, []]);
            units.get(t.unit)[2].push([t.name, done.has(t.id) ? 1 : shaky.has(t.id) ? 2 : 0]);
          }
          return { t: detail.slug.replace(/-/g, " "), e: stored(detail.slug, "examDate", detail.exam_date || "") || "", q: detail.questions.length, u: [...units.values()] };
        }),
      };
      const link = `${cardBase()}#${await encodeCard(payload)}`;
      const box = el("textarea", { rows: 4, readonly: true, "aria-label": "Your link" });
      box.value = link;
      const local = onlyThisComputer(link);
      say("");
      result.replaceChildren(card("mint", el("h3", {}, "Your link"), box,
        local ? el("p", { class: "wrong" }, "This link opens only on this computer. To send it to friends, put your card page address above first.") : null,
        el("div", { class: "buttons" },
          el("button", { onclick: () => copyText(link, box) }, "Copy link"),
          el("a", { class: "button", href: link, target: "_blank", rel: "noopener" }, "Preview cards"),
          local ? null : el("a", { class: "button", href: `https://wa.me/?text=${encodeURIComponent(link)}`, target: "_blank", rel: "noopener" }, "Send on WhatsApp")),
        el("p", { class: "small" }, "Anyone who has the link can see these details. Make a new link after you study more.")));
    };

    holder.append(...picks.map((p) => p.node),
      card("yellow", el("label", {}, "Your name on the card", name), hosted ? null : el("label", {}, "Card page address", address),
        hosted ? null : el("p", { class: "small" }, "Leave the address empty to preview. The README shows how to get one."),
        el("button", { onclick: () => build().catch((error) => say(error.message, true)) }, "Create my link")), result);
  } catch (error) {
    say(error.message, true);
  }
};

tabs.splice(tabs.findIndex(([id]) => id === "planner") + 1, 0, ["card", "Share"]);

(() => {
  const root = document.documentElement;
  const deck = document.getElementById("deck");
  const toggle = document.getElementById("theme");
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let theme = window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  try {
    const saved = localStorage.getItem("theme");
    if (saved === "light" || saved === "dark") theme = saved;
  } catch {}
  const apply = () => {
    root.dataset.theme = theme;
    toggle.textContent = theme === "light" ? "Dark theme" : "Light theme";
    document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f7f7fa" : "#060608";
  };
  toggle.addEventListener("click", () => {
    theme = theme === "light" ? "dark" : "light";
    apply();
    try { localStorage.setItem("theme", theme); } catch {}
  });
  apply();

  const el = (tag, name, ...children) => {
    const node = document.createElement(tag);
    if (name) node.className = name;
    node.append(...children.filter((child) => child !== null && child !== undefined));
    return node;
  };

  async function decode(text) {
    const [kind, body] = [text.slice(0, 2), text.slice(2)];
    const binary = atob(body.replace(/-/g, "+").replace(/_/g, "/"));
    const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
    if (kind === "0.") return JSON.parse(new TextDecoder().decode(bytes));
    if (kind !== "1.") throw new Error("unknown");
    const reader = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
    const decoder = new TextDecoder();
    let out = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      out += decoder.decode(value, { stream: true });
      if (out.length > 300000) {
        reader.cancel();
        throw new Error("too large");
      }
    }
    return JSON.parse(out + decoder.decode());
  }

  const daysLeft = (date) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date || "")) return null;
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return Math.round((new Date(`${date}T00:00:00`) - today) / 86400000);
  };
  const pretty = (date) => new Date(`${date}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const percent = (part, whole) => (whole ? Math.round((part / whole) * 100) : 0);

  function bar(share) {
    const fill = el("i");
    fill.dataset.width = share;
    return el("div", "track", fill);
  }

  function ring(share) {
    const node = el("div", "ring", el("span", "", `${share}%`));
    node.dataset.share = share;
    node.setAttribute("role", "img");
    node.setAttribute("aria-label", `${share}% studied`);
    return node;
  }

  const stat = (value, label) => el("div", "", el("b", "", String(value)), label);

  function examLine(left) {
    if (left === null) return "no exam date";
    if (left < 0) return "exam over";
    if (left === 0) return "exam today";
    return left === 1 ? "day left" : "days left";
  }

  function subjectCard(subject) {
    const units = subject.u.map(([number, title, topics]) => ({ number: Number(number), title: String(title), topics: topics.map(([name, state]) => ({ name: String(name), state })) }));
    const all = units.flatMap((u) => u.topics);
    const done = all.filter((t) => t.state === 1).length;
    const left = daysLeft(subject.e);
    const card = el("section", "card deal",
      el("div", "head", el("div", "",
        el("h2", "", String(subject.t)),
        el("p", "muted", left === null ? "Exam date not set" : `Exam on ${pretty(subject.e)}`),
        el("div", "days", left !== null && left > 0 ? String(left) : "–"),
        el("p", "muted", examLine(left))), ring(percent(done, all.length))),
      el("div", "stats", stat(`${done}/${all.length}`, "topics studied"), stat(all.filter((t) => t.state === 2).length, "to revise again"),
        stat(Number(subject.q) || 0, "past questions read")));
    units.forEach((unit) => {
      const part = unit.topics.filter((t) => t.state === 1).length;
      card.append(el("div", "unit",
        el("div", "row", el("h3", "", `Unit ${unit.number}: ${unit.title}`), el("span", "muted", `${part}/${unit.topics.length}`)),
        bar(percent(part, unit.topics.length)),
        el("ul", "", ...unit.topics.map((t) => el("li", t.state === 1 ? "done" : t.state === 2 ? "revise" : "", t.name)))));
    });
    return card;
  }

  function reveal(card) {
    card.classList.add("in");
    card.querySelectorAll(".track i").forEach((fill) => { fill.style.width = `${fill.dataset.width}%`; });
    card.querySelectorAll(".ring").forEach((node) => {
      const goal = Number(node.dataset.share);
      const label = node.firstChild;
      let start = 0;
      const step = (time) => {
        start ||= time;
        const at = still ? 1 : Math.min(1, (time - start) / 1100);
        const value = Math.round(goal * (1 - (1 - at) ** 3));
        node.style.setProperty("--p", value);
        label.textContent = `${value}%`;
        if (at < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
  }

  function show(cards) {
    deck.replaceChildren(...cards);
    const watcher = new IntersectionObserver((entries) => {
      entries.filter((e) => e.isIntersecting).forEach((entry, i) => {
        watcher.unobserve(entry.target);
        setTimeout(() => reveal(entry.target), still ? 0 : i * 180);
      });
    }, { threshold: 0.01 });
    cards.forEach((card) => watcher.observe(card));
  }

  const message = (title, text) => show([el("section", "card deal", el("h2", "", title), el("p", "muted", text))]);

  async function open() {
    const code = location.hash.slice(1);
    if (!code) return message("No study card", "Open the full link that your friend sent you.");
    try {
      const card = await decode(code);
      if (card.v !== 1 || !card.s.length) throw new Error("empty");
      const name = String(card.n || "").trim();
      const hero = el("header", "", el("h1", "", name ? `${name}'s study card` : "Study card"),
        el("p", "muted", `Shared on ${pretty(card.at)}. It shows progress on that day.`));
      show([el("section", "card deal", hero), ...card.s.map(subjectCard)]);
    } catch {
      message("This link is not complete", "Ask your friend to send the whole link again.");
    }
  }

  window.addEventListener("hashchange", () => { window.scrollTo(0, 0); open(); });
  open();
})();

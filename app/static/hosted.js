const COPIES = "copies";

function readCopies() {
  try {
    return JSON.parse(localStorage.getItem(COPIES)) || {};
  } catch {
    return {};
  }
}

function writeCopies(copies) {
  try {
    localStorage.setItem(COPIES, JSON.stringify(copies));
  } catch {
    say("This browser could not keep a copy of your work.", true);
  }
}

async function keepCopy(path, method) {
  const match = path.match(/^\/api\/subjects\/([a-z0-9-]+)(\/.*)?$/);
  if (!match || /\/(plan|quiz|mock|mcq|ask|report)$/.test(path)) return;
  const [, name, rest] = match;
  const copies = readCopies();
  if (method === "DELETE" && !rest) {
    delete copies[name];
    return writeCopies(copies);
  }
  try {
    const response = await fetch(`/api/subjects/${name}/backup`);
    if (!response.ok) return;
    const copy = await response.json();
    if (name.startsWith("sample-synthetic")) return;
    if (copy.units.length || copy.questions.length) copies[name] = copy;
    else delete copies[name];
    writeCopies(copies);
  } catch {}
}

async function restoreCopies() {
  let restored = false;
  for (const copy of Object.values(readCopies())) {
    try {
      const response = await fetch("/api/restore", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(copy) });
      if (response.ok && (await response.json()).restored) restored = true;
    } catch {}
  }
  return restored;
}

function adultBox() {
  const box = el("input", { type: "checkbox", onchange: () => {
    document.cookie = `adult=${box.checked ? 1 : 0}; path=/; max-age=${box.checked ? 2592000 : 0}; samesite=lax`;
  } });
  box.checked = document.cookie.split("; ").includes("adult=1");
  return el("label", { class: "adult" }, box, "I am 18 or older");
}

function signInBar(signed) {
  if (document.getElementById("account")) return;
  const links = signed
    ? [el("a", { class: "button", href: "/.auth/logout?post_logout_redirect_uri=/" }, "Sign out")]
    : [el("span", {}, "Sign in for AI:"),
      el("a", { class: "button", href: "/.auth/login/google?post_login_redirect_uri=/" }, "Google"),
      el("a", { class: "button", href: "/.auth/login/aad?post_login_redirect_uri=/" }, "Microsoft")];
  if (provider === "Google Gemini") links.unshift(adultBox());
  document.querySelector(".topbar").prepend(el("div", { id: "account" }, links));
}

function privacyNote() {
  if (document.querySelector(".privacy")) return;
  const wipe = el("button", { class: "quiet", type: "button", onclick: async () => {
    if (!confirm("Delete all your subjects, ticks and saved work from this site and browser?")) return;
    try {
      const response = await fetch("/api/workspace", { method: "DELETE" });
      if (!response.ok) throw new Error("Could not delete. Try again.");
      const theme = localStorage.getItem("theme");
      localStorage.clear();
      if (theme) localStorage.setItem("theme", theme);
      location.reload();
    } catch (error) {
      say(error.message, true);
    }
  } }, "Delete all my data");
  document.body.append(el("footer", { class: "privacy" },
    el("p", {}, "Your work is private to this browser. Question and syllabus files are deleted after they are read. Text and notes are kept on the server for up to 48 hours without use, and a copy of the text stays in this browser. Upload only material you are allowed to use."),
    noAi ? null : el("p", {}, `Signing in is only needed for AI features. Your name and email are not saved. Questions and parts of your notes are sent to ${provider} to write answers. AI can be wrong.`),
    noAi || provider !== "Google Gemini" ? null : el("p", {}, "AI runs on Google's free Gemini tier. Google may use what is sent to improve its products, and people may read it, so put no personal details in notes or questions. AI is only for users aged 18 or older, and not for users in the EEA, Switzerland or the UK."),
    wipe));
}

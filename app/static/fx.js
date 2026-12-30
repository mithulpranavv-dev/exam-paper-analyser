(() => {
  const canvas = document.getElementById("net");
  const paint = canvas.getContext("2d");
  if (!paint) return;
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let nodes = [];
  let width = 0;
  let height = 0;
  let tint = "";
  const readTint = () => { tint = getComputedStyle(document.documentElement).getPropertyValue("--red-rgb").trim(); };
  function size() {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
    const count = Math.min(60, Math.round((width * height) / 22000));
    nodes = Array.from({ length: count }, () => ({ x: Math.random() * width, y: Math.random() * height, dx: (Math.random() - 0.5) * 0.25, dy: (Math.random() - 0.5) * 0.25 }));
  }
  function draw() {
    paint.clearRect(0, 0, width, height);
    nodes.forEach((node, i) => {
      if (!still) {
        node.x = (node.x + node.dx + width) % width;
        node.y = (node.y + node.dy + height) % height;
      }
      paint.fillStyle = `rgba(${tint},.55)`;
      paint.fillRect(node.x - 1.5, node.y - 1.5, 3, 3);
      for (const other of nodes.slice(i + 1)) {
        const gap = Math.hypot(node.x - other.x, node.y - other.y);
        if (gap < 130) {
          paint.strokeStyle = `rgba(${tint},${0.18 * (1 - gap / 130)})`;
          paint.beginPath();
          paint.moveTo(node.x, node.y);
          paint.lineTo(other.x, other.y);
          paint.stroke();
        }
      }
    });
    if (!still) requestAnimationFrame(draw);
  }
  window.addEventListener("resize", () => { size(); if (still) draw(); });
  window.addEventListener("themechange", () => { readTint(); if (still) draw(); });
  readTint();
  size();
  draw();
})();

(() => {
  if (!window.matchMedia("(pointer: fine)").matches || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const root = document.documentElement;
  const make = (tag, name) => {
    const node = document.createElement(tag);
    node.className = name;
    node.setAttribute("aria-hidden", "true");
    document.body.append(node);
    return node;
  };
  const trail = make("canvas", "cur cur-trail");
  const ring = make("div", "cur cur-ring");
  const dot = make("div", "cur cur-dot");
  const tag = make("div", "cur cur-tag");
  const svg = (name, attributes) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    return node;
  };
  const art = svg("svg", { viewBox: "-20 -20 40 40", width: 40, height: 40 });
  art.append(svg("circle", { r: 15, fill: "none", "stroke-dasharray": "3 5" }),
    svg("path", { d: "M-19 0H-12M19 0H12M0-19V-12M0 19V12", "stroke-width": 1.4, fill: "none" }));
  ring.append(art);
  const action = document.createElement("b");
  const place = document.createElement("span");
  tag.append(action, place);
  const paint = trail.getContext("2d");
  const points = Array.from({ length: 8 }, () => ({ x: 0, y: 0 }));
  const mouse = { x: 0, y: 0 };
  const lag = { x: 0, y: 0 };
  let on = false;
  let tint = "";
  const readTint = () => { tint = getComputedStyle(root).getPropertyValue("--cyan-rgb").trim(); };
  window.addEventListener("themechange", readTint);
  readTint();
  const size = () => { trail.width = root.clientWidth; trail.height = root.clientHeight; };
  size();
  window.addEventListener("resize", size);
  window.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse") return;
    mouse.x = event.clientX;
    mouse.y = event.clientY;
    if (!on) {
      on = true;
      root.classList.add("has-cur");
      Object.assign(lag, mouse);
      points.forEach((p) => Object.assign(p, mouse));
    }
    root.classList.remove("cur-out");
  });
  document.addEventListener("pointerover", (event) => {
    const hit = event.target.closest?.("a,button,summary,select,input,textarea");
    ring.classList.toggle("hot", !!hit);
    action.textContent = !hit ? "" : hit.matches("summary") ? "expand" : hit.matches("select") ? "choose" : hit.matches("textarea,input") ? "type" : "press";
  });
  root.addEventListener("mouseleave", () => root.classList.add("cur-out"));
  window.addEventListener("pointerdown", (event) => {
    if (event.pointerType !== "mouse") return;
    ring.classList.add("down");
    const ripple = make("div", "rip");
    ripple.style.left = `${event.clientX}px`;
    ripple.style.top = `${event.clientY}px`;
    setTimeout(() => ripple.remove(), 750);
  });
  window.addEventListener("pointerup", () => ring.classList.remove("down"));
  const frame = () => {
    requestAnimationFrame(frame);
    if (!on) return;
    lag.x += (mouse.x - lag.x) * 0.2;
    lag.y += (mouse.y - lag.y) * 0.2;
    dot.style.transform = `translate3d(${mouse.x}px,${mouse.y}px,0)`;
    ring.style.transform = `translate3d(${lag.x}px,${lag.y}px,0)`;
    tag.style.transform = `translate3d(${lag.x + 26}px,${lag.y + 20}px,0)`;
    place.textContent = `x ${String(Math.round(mouse.x)).padStart(4, "0")}  y ${String(Math.round(mouse.y)).padStart(4, "0")}`;
    let previous = mouse;
    for (const p of points) {
      p.x += (previous.x - p.x) * 0.34;
      p.y += (previous.y - p.y) * 0.34;
      previous = p;
    }
    paint.clearRect(0, 0, trail.width, trail.height);
    points.forEach((p, i) => {
      if (!i) return;
      const fade = 1 - i / points.length;
      paint.strokeStyle = paint.fillStyle = `rgba(${tint},${0.7 * fade})`;
      paint.beginPath();
      paint.moveTo(points[i - 1].x, points[i - 1].y);
      paint.lineTo(p.x, p.y);
      paint.stroke();
      paint.beginPath();
      paint.arc(p.x, p.y, 3.2 * fade + 0.6, 0, Math.PI * 2);
      paint.fill();
    });
  };
  frame();
})();

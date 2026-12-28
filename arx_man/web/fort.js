/* The fortress plan: four walls with real gates. From outside in: the computer's load, the router, the model, the mind.
   Closed walls mean nothing leaves this computer. A gate opens when an answer comes from outside, and the core beats while it thinks. */
window.Fort = (() => {
  const c = document.getElementById("fort"), g = c.getContext("2d"), calm = matchMedia("(prefers-reduced-motion:reduce)").matches, S = { load: 0, think: 0, gate: 0, model: 0, word: 0 }, now = { ...S }; let W, H, D, t = 0;
  const size = () => { D = Math.min(2, devicePixelRatio || 1); W = innerWidth; H = innerHeight; c.width = W * D; c.height = H * D; };
  /* A bastion trace: n arrow-headed corners, as drawn for star forts. */
  const star = (n, r, a, open) => { const p = []; for (let i = 0; i < n; i++) { const m = a + i / n * 6.2832, s = 3.1416 / n; for (const [u, k] of [[-.62, .86], [-.3, .84], [-.24, .93], [0, 1.1], [.24, .93], [.3, .84], [.62, .86]]) p.push([Math.cos(m + u * s) * r * k, Math.sin(m + u * s) * r * k]); } g.beginPath(); p.forEach(([x, y], i) => { const gate = i % 7 === 6 && open > .02; if (!i) g.moveTo(x, y); else g.lineTo(x, y); if (gate) { const q = p[(i + 1) % p.length], o = open * .42; g.lineTo(x + (q[0] - x) * (.5 - o), y + (q[1] - y) * (.5 - o)); g.moveTo(x + (q[0] - x) * (.5 + o), y + (q[1] - y) * (.5 + o)); } }); if (open <= .02) g.closePath(); else g.lineTo(...p[0]); g.stroke(); };
  function draw() {
    for (const k in S) now[k] += (S[k] - now[k]) * .06; S.word *= .9; t += calm ? 0 : .0016 + now.think * .006;
    const rtl = document.documentElement.dir === "rtl", wide = W >= 1000, R = Math.min(W * (wide ? .215 : .33), H * (wide ? .36 : .19)); g.setTransform(D, 0, 0, D, 0, 0); g.clearRect(0, 0, W, H); g.translate(wide ? W * (rtl ? .25 : .75) : W / 2, H * (wide ? .52 : .32)); g.strokeStyle = "#fafafa"; g.lineJoin = "miter";
    g.globalAlpha = .3; g.lineWidth = 1; for (let i = 0; i < 90; i++) { const a = i / 90 * 6.2832, on = i / 90 < now.load, r = R * 1.22; g.globalAlpha = on ? .95 : .22; g.beginPath(); g.moveTo(Math.cos(a - 1.57) * r, Math.sin(a - 1.57) * r); g.lineTo(Math.cos(a - 1.57) * (r + (on ? 13 : 6)), Math.sin(a - 1.57) * (r + (on ? 13 : 6))); g.stroke(); }
    g.globalAlpha = .9; g.lineWidth = 1.2; star(8, R, t, now.gate); g.globalAlpha = .4; star(8, R * .93, t, now.gate); g.globalAlpha = .9; g.lineWidth = 1.6; star(6, R * .68, -t * 1.6, now.gate); g.globalAlpha = .25 + now.model * .7; g.lineWidth = 2.2; star(5, R * .42, t * 2.4, 0);
    g.globalAlpha = 1; g.fillStyle = "#fafafa"; const b = R * (.1 + (calm ? 0 : now.think * .035 * Math.sin(performance.now() / 260)) + now.word * .06), m = b / 3; /* the mark's tower: three merlons */
    g.beginPath(); g.moveTo(-b, b); g.lineTo(-b, -b); g.lineTo(-b + m * 1.2, -b); g.lineTo(-b + m * 1.2, -b + m); g.lineTo(-m * .6, -b + m); g.lineTo(-m * .6, -b); g.lineTo(m * .6, -b); g.lineTo(m * .6, -b + m); g.lineTo(b - m * 1.2, -b + m); g.lineTo(b - m * 1.2, -b); g.lineTo(b, -b); g.lineTo(b, b); g.closePath(); g.fill(); g.globalAlpha = 1;
    if (!document.hidden) requestAnimationFrame(draw); else document.addEventListener("visibilitychange", () => requestAnimationFrame(draw), { once: true });
  }
  addEventListener("resize", size); size(); requestAnimationFrame(draw); return S;
})();

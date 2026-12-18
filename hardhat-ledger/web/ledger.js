let filter = "", seen = new Set(), first = true;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const sh = (h) => h.slice(0, 12) + "…";
const cls = (n) => /Denied/.test(n) ? "den" : /Emergency/.test(n) ? "eme" : /AccessGranted/.test(n) ? "acc" : /Consent/.test(n) ? "con" : "";
document.querySelectorAll(".chips button").forEach((b) => b.onclick = () => { filter = b.dataset.f; document.querySelectorAll(".chips button").forEach((x) => x.classList.toggle("on", x === b)); draw(); });
let data = null;
async function tick() {
  try {
    const [l, s] = await Promise.all([fetch("/api/ledger").then((r) => r.json()), fetch("/api/status").then((r) => r.json())]);
    $("t-n").textContent = s.node === "up" ? "up (block " + s.block + ")" : "DOWN"; $("t-n").className = s.node === "up" ? "ok" : "bad";
    if (l.error) { $("foot").textContent = l.error; return; }
    data = l; draw();
  } catch (e) { $("t-n").textContent = "server error"; }
}
function draw() {
  if (!data) return;
  let intact = true, prev = null, denied = 0, emerg = 0;
  const rows = data.blocks.map((b) => { const linked = prev === null || b.parentHash === prev; if (!linked) intact = false; prev = b.hash;
    b.events.forEach((e) => { if (/Denied/.test(e.name)) denied++; if (/Emergency/.test(e.name)) emerg++; }); return { b, linked }; });
  $("t-b").textContent = data.blocks.length; $("t-c").textContent = intact ? "intact" : "BROKEN"; $("t-c").className = intact ? "ok" : "bad";
  $("t-d").textContent = denied; $("t-e").textContent = emerg;
  const list = rows.filter(({ b }) => !filter || b.events.some((e) => e.name.includes(filter))).reverse().slice(0, 200);
  $("rows").innerHTML = list.map(({ b, linked }) => `<tr class="${!first && !seen.has(b.number) ? "new" : ""}"><td class="m">#${b.number}</td><td class="m">${new Date(b.timestamp * 1000).toISOString().slice(11, 19)}</td>
    <td class="m">${sh(b.hash)}</td><td class="m ${linked ? "ok" : "bad"}">${sh(b.parentHash)} ${linked ? "✓" : "✗ broken"}</td>
    <td>${b.events.map((e) => `<span class="ev ${cls(e.name)}" title="${esc(e.args.map((a) => a[0] + "=" + a[1]).join("\n"))}">${esc(e.name)}</span>`).join("") || "<span class=sub>deploy / transaction</span>"}</td></tr>`).join("");
  data.blocks.forEach((b) => seen.add(b.number)); first = false;
  $("foot").textContent = "Each block's parent hash equals the hash of the block before it (✓). Hover an event for its fields. Contract " + data.contract;
}
tick(); setInterval(tick, 2000);

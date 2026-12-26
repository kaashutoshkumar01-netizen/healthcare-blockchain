(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var API = "";
  var state = { index: 0, proof: null, tampered: false, root: null, timer: null };

  function get(path) { return fetch(API + path, { cache: "no-store" }).then(function (r) { return r.json().then(function (j) { if (!r.ok) { var e = new Error(j.detail || r.status); e.status = r.status; throw e; } return j; }); }); }
  function bytes(hex) { var a = new Uint8Array(hex.length / 2); for (var i = 0; i < a.length; i++) a[i] = parseInt(hex.substr(i * 2, 2), 16); return a; }
  function hex(buf) { return Array.prototype.map.call(new Uint8Array(buf), function (b) { return ("0" + b.toString(16)).slice(-2); }).join(""); }
  // Same rules as backend/ledger_proof.py: leaf = sha256(0x00 + block hash), node = sha256(0x01 + left + right)
  function sha(prefix, parts) {
    var len = 1; parts.forEach(function (p) { len += p.length; });
    var all = new Uint8Array(len); all[0] = prefix; var o = 1; parts.forEach(function (p) { all.set(p, o); o += p.length; });
    return crypto.subtle.digest("SHA-256", all).then(hex);
  }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function row(label, value, cls) { var r = el("div", "row"); r.appendChild(el("b", "", label)); r.appendChild(el("span", "h " + (cls || ""), value)); return r; }
  function flip(h) { return (h[0] === "0" ? "1" : "0") + h.slice(1); }   // change the first character

  function render() {
    var p = state.proof, steps = $("steps"); steps.textContent = ""; $("verdict").className = "verdict";
    if (!p) return;
    var blockHash = state.tampered ? flip(p.block_hash) : p.block_hash;
    var chain = sha(0, [bytes(blockHash)]).then(function (leaf) {
      var s0 = el("li", "step"); s0.appendChild(el("div", "t", "Start: the block's own hash" + (state.tampered ? " (one character changed)" : "")));
      s0.appendChild(row("block #" + p.index, blockHash)); s0.appendChild(row("leaf", leaf, "res")); steps.appendChild(s0);
      var cur = Promise.resolve(leaf);
      p.path.forEach(function (st, i) {
        cur = cur.then(function (h) {
          var left = st.side === "left" ? st.hash : h, right = st.side === "left" ? h : st.hash;
          return sha(1, [bytes(left), bytes(right)]).then(function (res) {
            var s = el("li", "step"); s.appendChild(el("div", "t", "Level " + (i + 1) + ": join with the neighbour on the " + st.side));
            s.appendChild(row("left", left)); s.appendChild(row("right", right)); s.appendChild(row("sha256", res, "res")); steps.appendChild(s);
            return res;
          });
        });
      });
      return cur;
    });
    return chain.then(function (computed) {
      var ok = computed === p.root, v = $("verdict");
      var s = el("li", "step" + (ok ? "" : " bad")); s.appendChild(el("div", "t", "Compare with the ledger's root"));
      s.appendChild(row("computed", computed, "res")); s.appendChild(row("ledger root", p.root, "res")); steps.appendChild(s);
      v.className = "verdict " + (ok ? "ok" : "bad");
      v.textContent = ok ? "Proof valid: block #" + p.index + " is inside the ledger root." : "Proof FAILED: the computed root does not match. This block (or its proof) was altered.";
    });
  }

  function load(index) {
    state.index = index;
    return get("/ledger/proof/" + index).then(function (p) { state.proof = p; state.root = p.root; $("onchain").className = "onchain"; return render(); })
      .catch(function (e) { $("verdict").className = "verdict bad"; $("verdict").textContent = "Could not load the proof: " + e.message; });
  }

  function fillSelect(n) {
    var sel = $("blk"), keep = state.index; sel.textContent = "";
    for (var i = n - 1; i >= 0; i--) { var o = el("option", "", "Block #" + i + (i === n - 1 ? " (latest)" : "")); o.value = i; sel.appendChild(o); }
    sel.value = String(Math.min(keep, n - 1));
  }

  function poll() {
    get("/ledger/merkle").then(function (m) {
      var live = $("live");
      if (state.root && m.root !== state.root) {
        live.className = "live changed"; live.textContent = "The ledger grew: now " + m.blocks + " blocks, new root. Re-checking...";
        fillSelect(m.blocks); load(state.index).then(function () { live.className = "live"; live.textContent = m.blocks + " blocks, updated just now"; });
      } else { live.className = "live"; live.textContent = m.blocks + " blocks, root unchanged"; }
    }).catch(function () { $("live").textContent = "Backend not reachable"; });
  }

  function anchors() {
    get("/ledger/onchain/anchors").then(function (list) {
      var box = $("anchors"); box.textContent = "";
      if (!list.length) { box.appendChild(el("div", "anc mute", "No on-chain anchor saved yet. Run hardhat-ledger/scripts/anchor_ledger.js (see docs/ONCHAIN_ANCHORING.md).")); return; }
      list.slice(0, 3).forEach(function (a) {
        var d = el("div", "anc"); d.appendChild(el("div", "", a.network + " (chain " + a.chain_id + "), " + a.blocks + " blocks, block " + a.block_number + ", " + new Date(a.block_timestamp * 1000).toISOString().replace("T", " ").slice(0, 19) + " UTC"));
        d.appendChild(el("div", "h", "tx " + a.tx_hash)); d.appendChild(el("div", "h", "root " + a.root));
        if (a.explorer_url) { var l = el("a", "", "Open on the block explorer"); l.href = a.explorer_url; l.target = "_blank"; l.rel = "noopener noreferrer"; d.appendChild(l); }
        box.appendChild(d);
      });
    }).catch(function () {});
  }

  $("ask").addEventListener("click", function () {
    var out = $("onchain"); out.className = "onchain show"; out.textContent = "Asking the chain...";
    get("/ledger/onchain/verify/" + state.index).then(function (r) {
      if (!r.anchored) { out.className = "onchain show bad"; out.textContent = r.detail || "This ledger root is not anchored on-chain."; return; }
      out.className = "onchain show " + (r.verified_on_chain ? "ok" : "bad");
      out.textContent = r.verified_on_chain ? "The smart contract accepted this proof (contract " + r.contract + ", anchor tx " + r.tx_hash + ")." : "The smart contract rejected this proof.";
    }).catch(function (e) { out.className = "onchain show bad"; out.textContent = e.message; });
  });
  $("blk").addEventListener("change", function () { state.tampered = false; $("tamper").setAttribute("aria-pressed", "false"); load(parseInt(this.value, 10)); });
  $("latest").addEventListener("click", function () { var s = $("blk"); s.value = s.options[0].value; state.tampered = false; $("tamper").setAttribute("aria-pressed", "false"); load(parseInt(s.value, 10)); });
  $("tamper").addEventListener("click", function () { state.tampered = !state.tampered; this.setAttribute("aria-pressed", String(state.tampered)); render(); });

  get("/ledger/merkle").then(function (m) {
    var q = parseInt(new URLSearchParams(location.search).get("block"), 10);
    state.index = isNaN(q) ? m.blocks - 1 : Math.min(Math.max(q, 0), m.blocks - 1);
    fillSelect(m.blocks); state.root = m.root; return load(state.index);
  }).then(function () { poll(); state.timer = setInterval(poll, 5000); });
  anchors();
})();

// Fails if a visible English string in index.html has no Hindi translation.
const fs = require("fs"), vm = require("vm");
const html = ["index.html", "welcome.html", "privacy.html", "terms.html", "contact.html", "licenses.html", "404.html"].map((f) => fs.readFileSync(__dirname + "/" + f, "utf8")).join("\n").replace(/<script[\s\S]*?<\/script>/g, "");
const src = fs.readFileSync(__dirname + "/js/i18n.js", "utf8");
const dict = JSON.parse(src.match(/const DICT = (.*);\n  const PATTERNS/)[1]);
const strings = new Set();
for (const m of html.matchAll(/>([^<>]+)</g)) { const t = m[1].trim(); if (t) strings.add(t); }
for (const m of html.matchAll(/(?:placeholder|aria-label)="([^"]+)"/g)) strings.add(m[1]);
const skip = new Set(["Healthcare Blockchain", "·", "1", "2", "3", "4", "AA", "55,500", "/", ".", "three.js", "vendor/three.LICENSE", "requirements.txt"]);
let missing = [];
for (const s of strings) for (const l of ["hi"]) if (!dict[l][s] && !skip.has(s)) missing.push(l + ": " + s);
console.log(strings.size + " strings checked, " + Object.keys(dict.hi).length + " translations per language");
if (missing.length) { console.error("MISSING:\n" + missing.join("\n")); process.exit(1); }
console.log("i18n coverage OK");

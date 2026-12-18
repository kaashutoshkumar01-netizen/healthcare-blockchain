// Registers the service worker so Chrome on Android offers "Install app" / "Add to Home screen".
if ("serviceWorker" in navigator) { window.addEventListener("load", function () { navigator.serviceWorker.register("sw.js", { scope: "./" }).catch(function () {}); }); }

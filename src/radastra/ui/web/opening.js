// Animation du logo à l'ouverture (E60). La lumière monte dans les racines
// (opening.webm, muet), l'étoile s'allume, puis son cœur devient une fenêtre ronde
// sur la vraie galaxie, déjà dessinée derrière. Un clic ou une touche la passe.
// Chargé en premier : l'écran est noir et la vidéo part pendant que le reste se charge.
window.RadastraOpening = (function () {
  "use strict";

  var KEY = "radastra.opening", SEEN = "radastra.openingSeen";
  var DIVE = 2.5167, END = 3.5667; // secondes de la vidéo : début et fin de la plongée
  var HOLD = 2.45; // la vidéo attend ici si la galaxie n'est pas prête
  var W = 1920, H = 1080; // taille de la vidéo
  var STALL_MS = 2500, WAIT_MS = 10000; // vidéo qui ne part pas ; galaxie trop longue à venir
  var FADE_MS = 250, MENUS_MS = 500, MENUS_FADE_MS = 900;

  var root = null, video = null, callback = null;
  var follow = null; // place du centre de la galaxie à l'écran pendant l'arrivée (écart au milieu)
  var ready = false, diving = false, done = true, started = 0;

  function stored(storage, key) {
    try { return window[storage].getItem(key); } catch (e) { return null; }
  }

  function smooth(x) {
    var c = Math.min(1, Math.max(0, x));
    return c * c * (3 - 2 * c);
  }

  // Le cœur de l'étoile dans la vidéo, à l'avancement d de la plongée (même calcul que l'image).
  function core(d) {
    var width = Math.pow(1 / 64, Math.pow(d, 2.1) * (1.35 - 0.35 * d));
    var left = (width - 1 / 64) / (1 - 1 / 64);
    return { radius: 19.38 / width, y: -0.515625 * left / width * H / 2 }; // y : écart au centre
  }

  function wholeScale() { // tout le logo reste visible
    return Math.min(window.innerHeight / H, window.innerWidth / (W * 0.58));
  }

  // Pendant la plongée, la caméra avance tout droit : l'étoile reste pile devant le centre de la
  // galaxie. (Dans la vidéo, elle glisse vite vers le milieu : on compense.)
  function place(d, now) { // now : heure de l'image
    var w = window.innerWidth, h = window.innerHeight;
    // Pendant la plongée, l'image s'étend jusqu'à couvrir la fenêtre.
    var whole = wholeScale(), cover = Math.max(h / H, w / W);
    var base = whole + (cover - whole) * smooth(d * 2);
    var star = core(d), y = follow ? follow(now) : core(0).y * whole; // place de l'étoile à l'écran, écart au centre
    var scale = base * Math.max(1, (H / 2 - y / base) / (H / 2 - star.y), (H / 2 + y / base) / (H / 2 + star.y)); // haut et bas de l'image restent couverts
    video.style.transform = "translate(-50%, -50%) translate(0, " + (y - star.y * scale) + "px) scale(" + scale + ")";
    if (d <= 0) return;
    var radius = star.radius * scale;
    var hole = "radial-gradient(circle at 50% " + (h / 2 + y) + "px, rgba(0,0,0," + (1 - smooth(d / 0.3)) + ") " +
      radius * 0.885 + "px, #000 " + radius * 0.985 + "px)";
    root.style.webkitMaskImage = hole;
    root.style.maskImage = hole;
    root.style.opacity = String(1 - smooth((d - 0.85) / 0.15));
  }

  function release() { // la galaxie commence son arrivée (E29)
    var run = callback;
    callback = null;
    if (run) follow = run(diving, core(0).y * wholeScale()) || null; // vrai : on arrive par l'étoile, placée là
  }

  function finish(fade) {
    if (done) return;
    done = true;
    document.removeEventListener("keydown", onKey, true);
    video.pause();
    if (fade) {
      root.style.transition = "opacity " + FADE_MS + "ms";
      root.style.opacity = "0";
    }
    window.setTimeout(function () { root.remove(); }, fade ? FADE_MS : 0);
    window.setTimeout(function () { // les menus reviennent en douceur
      document.body.classList.add("opening-menus");
      document.body.classList.remove("opening");
      window.setTimeout(function () { document.body.classList.remove("opening-menus"); }, MENUS_FADE_MS);
    }, fade ? 0 : MENUS_MS);
    if (ready) release(); // sinon ready() s'en charge
  }

  function step(now) {
    if (done) return;
    var t = video.currentTime, waited = performance.now() - started;
    if ((t === 0 && waited > STALL_MS) || (!ready && waited > WAIT_MS)) { finish(true); return; }
    if (!ready && t >= HOLD) {
      video.pause();
      if (t > DIVE) video.currentTime = HOLD;
    } else if (t >= HOLD && !diving) {
      diving = true;
      if (t > DIVE + 0.1) { video.currentTime = DIVE; t = DIVE; } // page occupée : la plongée se voit en entier
      play();
      release();
    }
    var d = diving ? (t - DIVE) / (END - DIVE) : 0;
    if (d >= 1 || video.ended) { finish(false); return; }
    place(d, now);
    window.requestAnimationFrame(step);
  }

  function play() {
    var promise = video.play();
    // Une lecture interrompue par une pause n'est pas une panne.
    if (promise) promise.catch(function (error) { if (error.name !== "AbortError") finish(true); });
  }

  function onKey(event) {
    if (event.ctrlKey || event.altKey || event.metaKey || /^(Shift|Control|Alt|Meta|F\d+)$/.test(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    finish(true);
  }

  function start() {
    var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var seen = stored("sessionStorage", SEEN); // page rechargée : la fenêtre était déjà ouverte
    try { window.sessionStorage.setItem(SEEN, "1"); } catch (e) { /* stockage refusé */ }
    if (reduced || seen || stored("localStorage", KEY) === "false") return;
    done = false;
    started = performance.now();
    root = document.createElement("div");
    root.id = "opening";
    root.setAttribute("aria-hidden", "true");
    video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    video.preload = "auto";
    video.width = W;
    video.height = H;
    video.addEventListener("error", function () { finish(true); });
    video.src = "opening.webm";
    root.appendChild(video);
    root.addEventListener("pointerdown", function () { finish(true); });
    document.addEventListener("keydown", onKey, true);
    document.body.classList.add("opening");
    document.body.appendChild(root);
    place(0);
    play();
    window.requestAnimationFrame(step);
  }

  start();

  return {
    // Appelé quand la page est prête ; `run` lance l'arrivée sur la galaxie, au moment de la plongée.
    ready: function (run) {
      ready = true;
      callback = run || null;
      if (done) release();
    },
    playing: function () { return !done; },
  };
})();

// Visite guidée (décision 32, E49 à E53) : des bulles, une étape à la fois.
//
// Six étapes : bienvenue, domaines, couleur = âge, liens, lire une note, ton
// coffre ; puis, si on choisit « En savoir plus », quatre en option : notes de
// Claude, ce que Claude a lu, à valider, réglages (E52). « Revoir la visite »,
// dans les Réglages, la relance (E53).
// « Suivant », « Précédent », « Passer » ; au clavier → ← et Échap.
// La caméra ne bouge que par les gestes que la galaxie prête à la visite
// (window.RadastraGalaxy.tour) : vols lents et courts, aucun en mode calme.
// La visite démarre d'elle-même une seule fois, sur le coffre d'exemple.
window.RadastraTour = (function () {
  "use strict";

  var SEEN_KEY = "radastra.tourSeen";
  var ESSENTIAL = 6; // les six premières étapes ; les suivantes sont en option

  // Panneaux de droite, ouverts par leur bouton de la barre (un seul à la fois, E47).
  function panelOpen(name) { var p = document.getElementById(name); return !!p && !p.hidden; }
  function openPanel(name) {
    var toggle = document.getElementById(name + "-toggle");
    if (toggle && !toggle.hidden && !panelOpen(name)) toggle.click();
  }
  function closePanel(name) {
    var toggle = document.getElementById(name + "-toggle");
    if (toggle && panelOpen(name)) toggle.click();
  }
  function closePanels() { ["settings", "inbox", "reads", "search", "connect"].forEach(closePanel); }
  var texts = {};
  var session = null;
  var bubble = null;
  var index = -1; // étape affichée ; -1 : visite fermée
  var steps = [];

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // texte, jamais du HTML (E7)
    return node;
  }

  function galaxy() { return window.RadastraGalaxy && window.RadastraGalaxy.tour; }

  // Les étapes : texte, élément montré (facultatif) et geste de caméra.
  function buildSteps() {
    var targets = galaxy() ? galaxy().targets() : {};
    var example = !!(session && session.example);
    var ageColors = galaxy() ? galaxy().ageColors() : true;
    var twinkles = galaxy() ? galaxy().twinkles() : true;
    return [
      { key: "welcome", enter: function (g) { g.overview(); } },
      { key: "domains", anchor: "#legend", enter: function (g) { g.overview(); } },
      // Thème « Contrastées » ou « Personnalisées » : la couleur dit le domaine, pas l'âge (E55).
      { key: "age", anchor: "#legend", below: true, variant: ageColors ? "" : "none", enter: function (g) { if (targets.oldest) g.look(targets.oldest); } },
      // Vrai coffre sans lien : une phrase simple remplace l'exemple (E54).
      { key: "links", variant: targets.linked ? "" : "none",
        enter: function (g) { if (targets.linked) g.look(targets.linked); else g.overview(); g.slowComets(true); },
        leave: function (g) { g.slowComets(false); } },
      // La note la plus reliée, sinon la plus ancienne : il y a toujours une note à ouvrir.
      { key: "read", anchor: "#note", enter: function (g) {
        var note = targets.linked || targets.oldest;
        if (note) g.open(note); else g.overview();
      } },
      { key: example ? "vault_example" : "vault_real", folder: example, enter: function (g) { g.overview(); } },
      // En option (E52).
      // Aucune note de Claude (« none »), ou scintillement coupé dans les Réglages (« off ») : rien ne
      // scintille, la bulle le dit au lieu de décrire une étoile qu'on ne voit pas (E55).
      { key: "twinkle", anchor: "#legend .note", below: true,
        variant: !targets.claude ? "none" : (twinkles ? "" : "off"),
        enter: function (g) { if (targets.claude) g.look(targets.claude); else g.overview(); } },
      { key: "reads", anchor: "#reads", enter: function (g) { g.overview(); openPanel("reads"); },
        leave: function () { closePanel("reads"); } },
      { key: "inbox", anchor: "#inbox", enter: function (g) { g.overview(); openPanel("inbox"); },
        leave: function () { closePanel("inbox"); } },
      { key: "settings", anchor: "#settings", enter: function (g) { g.overview(); openPanel("settings"); },
        leave: function () { closePanel("settings"); } },
    ];
  }

  function seen() {
    try { return window.localStorage.getItem(SEEN_KEY) === "1"; } catch (e) { return true; }
  }

  function remember() {
    try { window.localStorage.setItem(SEEN_KEY, "1"); } catch (e) { /* stockage refusé : tant pis */ }
  }

  // Place la bulle : à côté de l'élément montré s'il est visible, sinon en bas au centre.
  function place() {
    if (!bubble || index < 0) return;
    var step = steps[index];
    var target = step.anchor ? document.querySelector(step.anchor) : null;
    var box = target && !target.hidden ? target.getBoundingClientRect() : null;
    bubble.classList.toggle("floating", !box || !box.width);
    bubble.style.left = bubble.style.top = "";
    if (!box || !box.width) return;
    var width = bubble.offsetWidth, height = bubble.offsetHeight, gap = 14;
    var left, top;
    // Jamais par-dessus la barre du haut (« Lu par Claude », « À valider »…).
    var toolbar = document.querySelector(".toolbar");
    var floor = toolbar ? toolbar.getBoundingClientRect().bottom + 8 : 8;
    if (step.below) {
      // Sous l'élément, aligné à gauche : le centre de l'écran, où la caméra a posé l'étoile, reste libre.
      left = box.left;
      top = box.bottom + gap;
    } else {
      left = box.right + gap; // à droite (légende)
      if (left + width > window.innerWidth - 8) left = box.left - width - gap; // sinon à gauche (panneau de droite)
      top = box.top;
      // Fenêtre étroite : à gauche du panneau, la bulle cacherait la légende. Sous le panneau
      // s'il y a la place (au-dessus du bandeau), alignée sur son bord droit.
      var legend = document.getElementById("legend");
      var lbox = legend && !legend.hidden ? legend.getBoundingClientRect() : null;
      var hidesLegend = lbox && left < lbox.right && top < lbox.bottom;
      if (hidesLegend && box.bottom + gap + height <= window.innerHeight - 100) {
        left = box.right - width;
        top = box.bottom + gap;
      }
    }
    left = Math.max(8, Math.min(left, window.innerWidth - width - 8));
    top = Math.max(floor, Math.min(top, window.innerHeight - height - 8));
    bubble.style.left = left + "px";
    bubble.style.top = top + "px";
  }

  function button(text, className, action) {
    var node = el("button", className, text);
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  }

  function show(next) {
    var g = galaxy();
    if (!g || next < 0 || next >= steps.length) return;
    if (index >= 0 && steps[index].leave) steps[index].leave(g);
    index = next;
    var step = steps[index];
    step.enter(g);

    bubble.replaceChildren();
    // Avancement en tête de bulle : « 3 / 6 » pour l'essentiel, « En savoir plus : 2 / 4 » pour les options.
    var optional = index >= ESSENTIAL;
    bubble.appendChild(el("div", "count", optional
      ? (texts.tour_more_step || "").replace("{n}", index - ESSENTIAL + 1).replace("{total}", steps.length - ESSENTIAL)
      : (texts.tour_step || "").replace("{n}", index + 1).replace("{total}", ESSENTIAL)));
    // Variante (« none », « off ») : son titre s'il en a un, sinon le titre ordinaire.
    var suffix = step.variant ? "_" + step.variant : "";
    var title = el("h2", "", texts["tour_" + step.key + suffix + "_title"] || texts["tour_" + step.key + "_title"]);
    title.id = "tour-title";
    bubble.appendChild(title);
    // Exemple absent ou invisible dans ce coffre : la phrase de la variante (E54, E55).
    bubble.appendChild(el("p", "", texts["tour_" + step.key + suffix]));
    if (step.folder) {
      var folder = button(texts.tour_open_folder, "folder", function () {
        window.RadastraBridge.openConfigFolder().then(function (result) {
          if (!result || !result.ok) folder.textContent = texts.tour_folder_failed;
        }, function () { folder.textContent = texts.tour_folder_failed; });
      });
      bubble.appendChild(folder);
    }
    var bar = el("div", "bar");
    var lastEssential = index === ESSENTIAL - 1, last = index === steps.length - 1;
    if (!lastEssential && !last) bar.appendChild(button(texts.tour_skip, "skip", close));
    if (index > 0) bar.appendChild(button(texts.tour_prev, "prev", function () { show(index - 1); }));
    var forward;
    if (lastEssential) {
      // Fin de l'essentiel : terminer, ou continuer avec les étapes en option.
      bar.appendChild(button(texts.tour_more, "more", function () { show(index + 1); }));
      forward = button(texts.tour_done, "next", close);
    } else {
      forward = button(last ? texts.tour_done : texts.tour_next, "next", last ? close : function () { show(index + 1); });
    }
    bar.appendChild(forward);
    bubble.appendChild(bar);
    bubble.hidden = false;
    place();
    // Le panneau de lecture s'ouvre pendant le vol : on recale la bulle ensuite.
    window.setTimeout(place, 400);
    window.setTimeout(place, 2000);
    forward.focus();
  }

  function start() {
    if (!galaxy()) return;
    steps = buildSteps();
    index = -1;
    closePanels(); // « Revoir la visite » est lancé depuis les Réglages ouverts
    galaxy().hold(true); // la galaxie ne tourne plus : l'image reste immobile
    show(0);
  }

  function close() {
    var g = galaxy();
    if (index >= 0 && steps[index].leave && g) steps[index].leave(g);
    index = -1;
    if (g) g.hold(false);
    if (bubble) bubble.hidden = true;
  }

  function isOpen() { return index >= 0; }

  // Au clavier : → et ← changent d'étape, Échap quitte. Jamais pendant une saisie.
  function onKey(event) {
    if (index < 0) return;
    var target = event.target;
    if (target && (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable)) return;
    if (event.key === "ArrowRight") {
      if (index < steps.length - 1) show(index + 1);
    } else if (event.key === "ArrowLeft") {
      if (index > 0) show(index - 1);
    } else if (event.key === "Escape") {
      close();
    } else {
      return;
    }
    event.preventDefault();
    event.stopPropagation(); // Échap ne ferme pas en même temps la note ou un panneau
  }

  var listening = false;
  function init(received, receivedSession) {
    texts = received || {};
    session = receivedSession || null;
    bubble = document.getElementById("tour");
    // « Revoir la visite » (E53) : dans les Réglages de la fenêtre, pas dans la page de démonstration.
    var again = document.getElementById("tour-again");
    if (again && session) {
      again.textContent = texts.tour_again;
      again.hidden = false;
      if (!again.dataset.ready) {
        again.dataset.ready = "1";
        again.addEventListener("click", start);
      }
    }
    if (!listening) {
      listening = true;
      document.addEventListener("keydown", onKey, true);
      window.addEventListener("resize", place);
    }
  }

  // Première vue d'ensemble posée : sur le coffre d'exemple, la visite démarre
  // d'elle-même la première fois, puis plus jamais (E49).
  function ready() {
    if (!session || !session.example || seen() || isOpen()) return;
    remember();
    start();
  }

  return { init: init, ready: ready, start: start, close: close, isOpen: isOpen };
})();

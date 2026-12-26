// Galaxie de Radastra (section 22) : une étoile par note, un amas par domaine.
//
// Règle de sécurité (E7) : tout texte venu des notes est inséré avec
// textContent, jamais comme du HTML. Un titre « <script> » s'affiche tel quel.
"use strict";

(function () {
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // E8 : le mode calme est gardé d'un lancement à l'autre (E15) ; il est
  // d'office si le système demande de réduire les animations.
  var calm = !!reduceMotion || load("calm", "false") === "true";
  var texts = {};
  var graph = null;
  var data = null;
  var sky = null; // ciel : nébuleuses et étoiles lointaines (E13)
  var flying = false; // un déplacement de caméra est en cours : la rotation attend
  var framed = false; // la vue d'ensemble est cadrée une fois que les étoiles sont posées
  // Recul maximal à la molette (E56) : deux fois la distance de la vue d'ensemble,
  // pour ne jamais perdre la galaxie de vue. Levé pendant les vols (l'ouverture part de plus loin).
  var ZOOM_OUT_MAX = 2;
  var zoomLimit = Infinity;
  var hub = null; // étoile qui relie le plus de domaines : cœur de la galaxie (E19)
  var focused = null; // étoile choisie d'un clic : la caméra la suit (E12)
  var domainFocus = null; // domaine choisi dans la légende, { id } : la caméra le suit (E33)

  // Vitesse maximale de la rotation, en radians par image (E18) : le double de
  // l'ancienne en vue à plat, la moitié en 3D (demande de l'utilisateur).
  var SPIN_MAX_FLAT = 0.0024, SPIN_MAX_3D = 0.0006;
  // Rotation des galaxies (E20) : c'est la galaxie qui tourne, pas la caméra.
  // spinAngle est l'angle actuel : à plat, celui du disque autour de son axe ;
  // en 3D, celui de chaque petite galaxie autour du sien, et les petites
  // galaxies tournent ensemble autour de la galaxie centrale, ORBIT_RATIO fois moins vite.
  var spinAngle = 0, ORBIT_RATIO = 0.5;
  var orbitAxis = { x: 0, y: 1, z: 0 }; // axe de la galaxie centrale (3D)
  var SETTLED_ALPHA = 0.02; // en dessous, les étoiles sont considérées comme posées
  var FOCUS_DISTANCE = 140; // recul de la caméra devant l'étoile choisie
  var FLIGHT_MS = 1200;
  var FLAT_ELEVATION = 50 * Math.PI / 180; // vue à plat : on regarde le disque de biais, comme une galaxie
  var SKY_RADIUS = 20000;
  // Retour en douceur après un lâcher au clic-molette (E21) : aucune étoile ne
  // dépasse une vitesse limite par pas de calcul (environ 65 pas par seconde).
  // La limite part de RELEASE_MAX_STEP et s'élargit peu à peu pendant
  // RELEASE_MS : pas de saut quand elle disparaît. Les liens tirent toujours
  // autant, donc l'étoile revient bien à sa place, sans être rappelée d'un coup.
  // (Freiner la vitesse ne marchait pas : le calcul s'éteignait en chemin.)
  var RELEASE_MS = 4000, RELEASE_MAX_STEP = 1.2;
  // Les forces du calcul s'estompent à chaque pas : pendant le retour, elles
  // s'estompent quatre fois moins vite, sinon l'étoile s'arrêterait en chemin.
  var NORMAL_FADE = 0.0228, RELEASE_FADE = 0.0057;
  var releasedAt = -Infinity;
  // Brouillard de profondeur (E27) : sa densité suit le recul de la caméra ;
  // à la distance du pivot, un objet perd environ 15 % de son éclat.
  var FOG_STRENGTH = 0.4;
  var LINK_CURVE = 0.4; // liens en filaments courbes (E28)
  var INTRO_MS = 3800, INTRO_FAR = 7; // ouverture en vol (E29) : départ 7 fois plus loin
  var LOGO_FAR = 2.4; // après l'animation du logo (E60) : déjà visible par la fenêtre ronde
  // Éblouissement (E30) : force, étalement, seuil de luminosité.
  var BLOOM_STRENGTH = 0.6, BLOOM_RADIUS = 0.45, BLOOM_THRESHOLD = 0.3;

  // Le mode calme arrête la rotation, pas les vols de caméra (E8). Seule la
  // demande du système (réduire les animations) rend les déplacements instantanés.
  function flight(ms) { return reduceMotion ? 0 : ms; }

  // --- Réglages gardés par la fenêtre (E15) ----------------------------------------------
  // Constantes avant leur lecture : une variable « var » existe dès le début
  // mais ne reçoit sa valeur qu'à sa ligne ; plus bas, elle vaudrait undefined.
  var SPACING_MIN = 1, SPACING_MAX = 3, SPACING_DEFAULT = 1.6;

  function load(key, fallback) {
    try {
      var value = window.localStorage.getItem("radastra." + key);
      // Réglages gardés avant le changement de nom (décision 31) : repris une fois.
      if (value === null) value = window.localStorage.getItem("racine." + key);
      return value === null ? fallback : value;
    } catch (e) {
      return fallback; // pas de mémoire (fenêtre privée) : valeur par défaut
    }
  }

  function save(key, value) {
    try { window.localStorage.setItem("radastra." + key, String(value)); } catch (e) { /* tant pis */ }
  }

  function clampSpeed(value) {
    var number = Number(value);
    if (!isFinite(number)) return SPEED_DEFAULT;
    return Math.min(SPEED_MAX, Math.max(SPEED_MIN, number));
  }

  function clampSpacing(value) {
    var number = Number(value);
    if (!isFinite(number)) return SPACING_DEFAULT;
    return Math.min(SPACING_MAX, Math.max(SPACING_MIN, number));
  }

  var SPEED_MIN = 0.05, SPEED_MAX = 1, SPEED_DEFAULT = 0.4; // part de la vitesse maximale
  var spacing = clampSpacing(load("spacing", SPACING_DEFAULT)); // écart entre les amas (E14)
  // Vitesse de rotation (E18), une par vue : la vue à plat tourne plus vite par
  // nature, chacune garde son propre réglage. L'ancienne clé commune sert de départ.
  var speedFlat = clampSpeed(load("speedFlat", load("speed", SPEED_DEFAULT)));
  var speed3d = clampSpeed(load("speed3d", load("speed", SPEED_DEFAULT)));
  function currentSpeed() { return flat ? speedFlat : speed3d; }

  // Luminosité (E32), une par vue comme la vitesse : multiplie l'opacité de tout
  // ce qui brille (étoiles, halos, poussière, nébuleuses, liens, comètes) et
  // allège le brouillard. Le ciel du fond n'en dépend pas. Plafonnée à 150 % :
  // au-delà, les couches qui s'additionnent viraient au blanc.
  var BRIGHT_MIN = 0.5, BRIGHT_MAX = 1.5, BRIGHT_DEFAULT = 1;
  function clampBright(value) {
    var number = Number(value);
    if (!isFinite(number)) return BRIGHT_DEFAULT;
    return Math.min(BRIGHT_MAX, Math.max(BRIGHT_MIN, number));
  }
  // Vitesse des comètes (E40) : un seul curseur pour toutes, dans les deux vues.
  // Il multiplie la vitesse de base ; les écarts entre comètes restent les mêmes.
  var PACE_MIN = 0.25, PACE_MAX = 3, PACE_DEFAULT = 1;
  function clampPace(value) {
    var number = Number(value);
    if (!isFinite(number)) return PACE_DEFAULT;
    return Math.min(PACE_MAX, Math.max(PACE_MIN, number));
  }
  var cometPace = clampPace(load("cometPace", PACE_DEFAULT));
  var brightFlat = clampBright(load("brightFlat", BRIGHT_DEFAULT));
  var bright3d = clampBright(load("bright3d", BRIGHT_DEFAULT));
  function brightness() { return flat ? brightFlat : bright3d; }
  // Opacité réglée à chaque image : marquée pour que applyBrightness la laisse.
  function lum(material, opacity) {
    material.userData.dynamic = true;
    material.opacity = Math.min(1, opacity * brightness());
  }
  // Les autres matériaux gardent leur opacité de départ ; on la multiplie.
  function applyBrightness(object) {
    if (object === sky) return;
    var list = Array.isArray(object.material) ? object.material : object.material ? [object.material] : [];
    list.forEach(function (m) {
      if (!m.transparent || m.userData.dynamic) return;
      if (m.userData.baseOpacity === undefined) m.userData.baseOpacity = m.opacity;
      m.opacity = Math.min(1, m.userData.baseOpacity * brightness());
    });
    object.children.forEach(applyBrightness);
  }
  var skyFixed = load("skyFixed", "true") !== "false"; // ciel immobile pendant la rotation (E16)
  var flat = load("flat", "false") === "true"; // vue à plat (E17)

  // Couleurs (E22) : thème choisi et couleurs personnalisées par domaine.
  var Themes = window.RadastraThemes;
  var theme = load("theme", "realistic");
  if (Themes.THEMES.indexOf(theme) < 0) theme = "realistic";
  var customColors = loadColors();
  var comets = load("comets", "true") !== "false"; // comètes sur les liens (E24)
  var twinkle = load("twinkle", "true") !== "false"; // notes de Claude qui scintillent (E25)
  var shapes = load("shapes", "false") === "true"; // forme du cœur selon le type (E42), décochée par défaut
  var showLinks = load("links", "true") !== "false"; // liens visibles (E39)
  var showReads = load("readMarks", "true") !== "false"; // couronnes des notes lues (E39)
  var legendFolded = load("legendFolded", "false") === "true"; // légende repliée (E39)
  var bloom = false; // éblouissement (E30) : coupé, sans case ; seulement depuis la console de la démo
  var introFlight = load("intro", "true") !== "false"; // ouverture en vol (E29)
  var logoOpening = load("opening", "true") !== "false"; // animation du logo au lancement (E60), lue par opening.js
  var domainColors = Object.create(null); // couleur de chaque domaine dans le thème actuel

  // Couleurs personnalisées : objet sans prototype (un domaine nommé
  // « __proto__ » reste une simple clé) et seules les couleurs #rrggbb gardées.
  function loadColors() {
    var colors = Object.create(null);
    try {
      var stored = JSON.parse(load("colors", "{}"));
      if (stored && typeof stored === "object") {
        Object.keys(stored).forEach(function (key) {
          if (Themes.validHex(stored[key])) colors[key] = stored[key];
        });
      }
    } catch (e) { /* mémoire illisible : aucune couleur personnalisée */ }
    return colors;
  }

  function saveColors() {
    // Object.fromEntries crée de vraies clés, même « __proto__ ».
    save("colors", JSON.stringify(Object.fromEntries(Object.keys(customColors).map(function (key) {
      return [key, customColors[key]];
    }))));
  }

  // --- Textes et panneaux -----------------------------------------------------------------

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // E7 : du texte, jamais du HTML
    return node;
  }

  // E58 : sans WebGL (vieille carte graphique, pilote absent, machine virtuelle), la
  // bibliothèque échoue et la galaxie restait noire, sans un mot.
  function webglAvailable() {
    try {
      var canvas = document.createElement("canvas");
      return !!(canvas.getContext("webgl2") || canvas.getContext("webgl"));
    } catch (e) {
      return false;
    }
  }

  function setStatus(message) {
    document.getElementById("status").textContent = message || "";
  }

  function rgb(hex) {
    var h = hex.replace("#", "");
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }

  // Couleur de chaque domaine selon le thème (E22), dans l'ordre des domaines.
  function computeDomainColors() {
    domainColors = Object.create(null);
    data.domains.forEach(function (d, i) {
      domainColors[d.id] = Themes.domainColor(theme, d.id, i, d.color, customColors);
    });
  }

  function domainHex(node) {
    return domainColors[node.domain] || node.color;
  }

  // Couleur pleine de l'étoile : sa fraîcheur en thème réaliste, son domaine sinon.
  function starHex(node) {
    return Themes.starColor(theme, node, domainHex(node));
  }

  // Couleur avec transparence : les notes périmées sont pâlies (E5).
  function starColor(node) {
    var c = rgb(starHex(node));
    return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + (node.stale ? 0.28 : 1) + ")";
  }

  function domainLabel(domain) {
    return domain || texts.no_domain;
  }

  // Bulle « c'est quoi ? » (E48) au bout de `parent`.
  function help(parent, key) {
    return window.RadastraHelp ? window.RadastraHelp.attach(parent, key) : null;
  }

  // Les « ? » des Réglages vont dans le <label>, une seule fois (showSettings est rappelée).
  function helpOnce(inputId, key) {
    var label = document.getElementById(inputId).parentNode;
    if (!label.querySelector("button.whatis")) help(label, key);
  }

  function showLegend() {
    var legend = document.getElementById("legend");
    legend.replaceChildren();
    // Légende repliable (E39) : la flèche reste visible pour la rouvrir.
    var head = el("div", "head");
    head.appendChild(el("h2", "", texts.legend));
    help(head, "domain");
    var fold = el("button", "fold");
    fold.type = "button";
    fold.addEventListener("click", function () { setLegendFolded(!legendFolded); });
    head.appendChild(fold);
    legend.appendChild(head);
    var counts = {};
    data.nodes.forEach(function (n) { counts[n.domain] = (counts[n.domain] || 0) + 1; });
    var list = el("ul");
    data.domains.forEach(function (d) {
      // Chaque domaine est un bouton (E33) : clic ou Entrée, la caméra y va.
      var item = el("li");
      var button = el("button", "domain");
      button.type = "button";
      button.__domain = d.id;
      button.addEventListener("click", function () { focusDomain(d.id); });
      var swatch = el("span", "swatch");
      swatch.style.background = domainColors[d.id];
      swatch.style.color = domainColors[d.id];
      button.appendChild(swatch);
      button.appendChild(el("span", "", domainLabel(d.id)));
      button.appendChild(el("span", "count", String(counts[d.id] || 0)));
      item.appendChild(button);
      list.appendChild(item);
    });
    legend.appendChild(list);
    // Thème réaliste : la couleur des étoiles dit leur fraîcheur, la légende le
    // montre (dégradé des repères d'âge, de récente à ancienne).
    if (theme === "realistic") {
      var ramp = el("div", "ramp", texts.star_color);
      help(ramp, "age");
      var bar = el("div", "bar");
      bar.style.background = "linear-gradient(to right, " + Themes.AGE_RAMP.map(function (s) { return s[1]; }).join(", ") + ")";
      ramp.appendChild(bar);
      var ends = el("div", "ends");
      ends.appendChild(el("span", "", texts.fresh));
      ends.appendChild(el("span", "", texts.old));
      ramp.appendChild(ends);
      legend.appendChild(ramp);
    }
    if (twinkle && claudeStars().length) {
      var claudeNote = legend.appendChild(el("div", "note", texts.legend_claude));
      help(claudeNote, "twinkle");
    }
    if (shapes) showShapes(legend);
    markFolded();
    legend.hidden = false;
    markLegend();
  }

  // Nom d'un type de note dans la langue de la fenêtre ; un type inconnu reste tel quel.
  function typeLabel(type) {
    var key = "type_" + type;
    return Object.prototype.hasOwnProperty.call(texts, key) && texts[key] ? texts[key] : String(type);
  }

  // Légende des formes (E42) : seulement celles présentes, puis « ● autres ».
  function showShapes(legend) {
    var types = {};
    data.nodes.forEach(function (n) {
      var shape = shapeOf(n);
      if (shape === "round") return;
      if (!types[shape]) types[shape] = [];
      if (types[shape].indexOf(n.type) < 0) types[shape].push(n.type);
    });
    var present = SHAPE_ORDER.filter(function (s) { return types[s]; });
    if (!present.length) return;
    var box = el("div", "shapes");
    box.appendChild(el("div", "", texts.shapes_legend));
    present.forEach(function (s) {
      box.appendChild(el("div", "shape", SHAPE_SIGN[s] + " " + types[s].map(typeLabel).join(", ")));
    });
    box.appendChild(el("div", "shape", SHAPE_SIGN.round + " " + texts.shapes_other));
    legend.appendChild(box);
  }

  // Légende repliée (E39) : seule la flèche reste, avec son nom pour le lecteur d'écran.
  function markFolded() {
    var legend = document.getElementById("legend");
    legend.classList.toggle("folded", legendFolded);
    var fold = legend.querySelector("button.fold");
    if (!fold) return;
    var label = legendFolded ? texts.legend_show : texts.legend_hide;
    fold.textContent = legendFolded ? "›" : "‹";
    fold.title = label;
    fold.setAttribute("aria-label", label);
    fold.setAttribute("aria-expanded", String(!legendFolded));
  }

  function setLegendFolded(value) {
    legendFolded = !!value;
    save("legendFolded", legendFolded);
    markFolded();
  }

  // Le domaine suivi est signalé dans la légende (bouton enfoncé) ; celui de
  // l'étoile choisie aussi, plus discrètement.
  function markLegend() {
    document.querySelectorAll("#legend button.domain").forEach(function (b) {
      b.setAttribute("aria-pressed", String(!!domainFocus && b.__domain === domainFocus.id));
      // Étoile choisie (E34) : son domaine est rappelé, plus discrètement.
      if (focused && b.__domain === focused.domain) b.setAttribute("aria-current", "true");
      else b.removeAttribute("aria-current");
    });
  }

  // Fiche au survol (E7).
  var mouse = { x: 0, y: 0 };
  var underMouse = null; // étoile que la bibliothèque voit sous la souris (la plus proche de la caméra)
  var carded = null; // étoile dont la fiche est montrée
  document.addEventListener("mousemove", function (event) {
    mouse.x = event.clientX;
    mouse.y = event.clientY;
    // E59 : dans la sphère d'une grosse étoile, la souris peut s'approcher du centre
    // d'une petite voisine : la fiche suit l'étoile visée, sans attendre la bibliothèque.
    if (underMouse) {
      var aimed = nearestStar(underMouse);
      if (aimed !== carded) showCard(aimed);
    }
    placeCard();
  });

  // E59 : la bibliothèque choisit l'étoile la plus proche de la caméra dont la sphère
  // touche la souris ; une petite étoile visée en plein centre perdait contre une
  // grosse voisine posée devant (environ 1 clic sur 20, la mauvaise note s'ouvrait).
  // On garde l'étoile dont le centre, à l'écran, est le plus près de la souris.
  var AIM_PX = 12;
  function nearestStar(node) {
    if (!node || !graph) return node;
    var camera = graph.camera(), dir = camera.getWorldDirection(camera.position.clone());
    var origin = graph.graph2ScreenCoords(node.x, node.y, node.z);
    var best = node, bestGap = Math.hypot(origin.x - mouse.x, origin.y - mouse.y);
    data.nodes.forEach(function (n) {
      if (n === node || !isFinite(n.x) || !isFinite(n.y) || !isFinite(n.z)) return;
      var ahead = (n.x - camera.position.x) * dir.x + (n.y - camera.position.y) * dir.y
        + (n.z - camera.position.z) * dir.z;
      if (ahead <= 0) return; // derrière la caméra
      var s = graph.graph2ScreenCoords(n.x, n.y, n.z);
      var gap = Math.hypot(s.x - mouse.x, s.y - mouse.y);
      if (gap < AIM_PX && gap < bestGap) {
        best = n;
        bestGap = gap;
      }
    });
    return best;
  }

  function placeCard() {
    var card = document.getElementById("card");
    if (card.hidden) return;
    var x = mouse.x + 18, y = mouse.y + 18;
    var box = card.getBoundingClientRect();
    if (x + box.width > window.innerWidth - 8) x = mouse.x - box.width - 18;
    if (y + box.height > window.innerHeight - 8) y = mouse.y - box.height - 18;
    card.style.left = x + "px";
    card.style.top = y + "px";
  }

  function showCard(node) {
    carded = node || null;
    var card = document.getElementById("card");
    document.getElementById("galaxy").style.cursor = node ? "pointer" : "";
    if (!node) {
      card.hidden = true;
      return;
    }
    card.replaceChildren();
    var title = el("h3", "", node.title);
    if (node.stale) title.appendChild(el("span", "badge", texts.stale));
    card.appendChild(title);
    var meta = [texts.domain + " : " + domainLabel(node.domain)];
    if (node.updated) meta.push(texts.updated + " : " + (window.RadastraDates ? window.RadastraDates.formatDate(node.updated) : node.updated));
    if (node.type) meta.push(texts.type + " : " + typeLabel(node.type)); // E42 : jamais la forme seule
    if (node.author) meta.push(texts.author + " : " + node.author);
    meta.push(node.links + " " + texts.links);
    card.appendChild(el("div", "meta", meta.join(" · ")));
    if (node.summary) card.appendChild(el("p", "summary", node.summary));
    card.hidden = false;
    placeCard();
  }

  // --- Amas ---------------------------------------------------------------------------------

  // Chaque étoile a une place, vers laquelle elle est tirée.
  // - En 3D (E26) : chaque domaine est une petite galaxie spirale, centrée sur
  //   un point d'une sphère (points de Fibonacci) et inclinée à sa façon.
  //   Place = centre du domaine × écart + position dans sa petite galaxie
  //   (l'écart éloigne les galaxies sans les grossir).
  // - Vue à plat (E17) : une place dans une seule grande spirale (computeSpiral).
  var centers = Object.create(null); // centre de chaque domaine, à écart 1 (3D)
  var offsets = Object.create(null); // place dans la petite galaxie de son domaine (3D)
  var targets = Object.create(null); // place dans la grande spirale, à écart 1 (à plat)
  var minis = []; // forme de chaque petite galaxie, pour sa poussière (3D)
  var miniOf = Object.create(null); // forme de la petite galaxie de chaque domaine
  function computeCenters() {
    centers = Object.create(null);
    offsets = Object.create(null);
    targets = Object.create(null);
    minis = [];
    miniOf = Object.create(null);
    orbitAxis = { x: 0, y: 1, z: 0 };
    if (flat) {
      computeSpiral();
      return;
    }
    // La petite galaxie du cœur (E19) au centre, comme le bulbe de la vue à
    // plat ; les autres sur une sphère autour d'elle. La caméra, qui vise le
    // cœur, n'a ainsi qu'un rayon à couvrir, pas tout un diamètre.
    var core = hub ? hub.domain : null;
    var around = data.domains.filter(function (d) { return d.id !== core; });
    if (core !== null) centers[core] = { x: 0, y: 0, z: 0 };
    var count = around.length || 1;
    var radius = 60 + 14 * count;
    around.forEach(function (d, i) {
      var y = count === 1 ? 0 : 1 - (2 * i) / (count - 1);
      var r = Math.sqrt(1 - y * y);
      var theta = i * Math.PI * (3 - Math.sqrt(5));
      centers[d.id] = { x: radius * r * Math.cos(theta), y: radius * y, z: radius * r * Math.sin(theta) };
    });
    computeMinis();
  }

  function normalize(v) {
    var l = Math.hypot(v.x, v.y, v.z) || 1;
    return { x: v.x / l, y: v.y / l, z: v.z / l };
  }

  function cross(a, b) {
    return { x: a.y * b.z - a.z * b.y, y: a.z * b.x - a.x * b.z, z: a.x * b.y - a.y * b.x };
  }

  // Petites galaxies (E26) : dans le plan de chaque galaxie (axes u et v), la
  // note la plus reliée du domaine au centre, les autres sur deux bras qui
  // s'enroulent, les plus reliées près du centre. Inclinaison et écarts au
  // hasard, mais toujours les mêmes d'un lancement à l'autre.
  var MINI_TWIST = 2.8;
  function computeMinis() {
    var random = seeded(41);
    var groups = Object.create(null);
    data.nodes.forEach(function (n) { (groups[n.domain] = groups[n.domain] || []).push(n); });
    data.domains.forEach(function (d) {
      var stars = groups[d.id] || [];
      stars.sort(function (a, b) { return b.links - a.links || (a.id < b.id ? -1 : 1); });
      // Axe de la galaxie au hasard, puis deux axes u et v dans son plan.
      var axis = normalize({ x: random() * 2 - 1, y: random() * 2 - 1, z: random() * 2 - 1 });
      var helper = Math.abs(axis.y) < 0.9 ? { x: 0, y: 1, z: 0 } : { x: 1, y: 0, z: 0 };
      var u = normalize(cross(axis, helper));
      var v = cross(axis, u);
      var size = 16 + 14 * Math.sqrt(stars.length);
      var turn = random() * Math.PI * 2;
      var mini = { domain: d.id, u: u, v: v, axis: axis, size: size, turn: turn };
      minis.push(mini);
      miniOf[d.id] = mini;
      if (hub && d.id === hub.domain) orbitAxis = axis; // les autres tournent autour de cet axe
      stars.forEach(function (n, i) {
        var local = { a: 0, b: 0 };
        if (i > 0) {
          var t = i / Math.max(1, stars.length - 1);
          var r = 5 + size * Math.pow(t, 0.8) + (random() - 0.5) * 3;
          var angle = turn + (i % 2) * Math.PI + MINI_TWIST * t + (random() - 0.5) * 0.15;
          local = { a: r * Math.cos(angle), b: r * Math.sin(angle) };
        }
        offsets[n.id] = miniPoint(mini, local.a, local.b, 0);
      });
    });
  }

  // Point d'une petite galaxie : a et b dans son plan, h de part et d'autre.
  function miniPoint(mini, a, b, h) {
    return {
      x: mini.u.x * a + mini.v.x * b + mini.axis.x * h,
      y: mini.u.y * a + mini.v.y * b + mini.axis.y * h,
      z: mini.u.z * a + mini.v.z * b + mini.axis.z * h,
    };
  }

  // Place d'une étoile, écart compris, la galaxie tournée de l'angle donné
  // (l'angle actuel par défaut) ; null si elle n'en a pas (E20).
  function targetOf(id, domain, angle) {
    var a = angle === undefined ? spinAngle : angle;
    if (flat) {
      var t = targets[id];
      if (!t) return null;
      var c = Math.cos(a), s = Math.sin(a); // le disque tourne autour de son axe (y)
      return { x: (t.x * c + t.z * s) * spacing, y: 0, z: (t.z * c - t.x * s) * spacing };
    }
    var center = centers[domain], o = offsets[id], mini = miniOf[domain];
    if (!center || !o) return null;
    var local = mini ? rotate(o, mini.axis, a) : o; // la petite galaxie tourne sur elle-même
    return rotate({ x: center.x * spacing + local.x, y: center.y * spacing + local.y, z: center.z * spacing + local.z },
      orbitAxis, a * ORBIT_RATIO); // et autour de la galaxie centrale
  }

  // Galaxie spirale ronde (E17). Le domaine du cœur forme le bulbe central,
  // le cœur tout au centre ; chaque autre domaine est un bras qui part du bulbe
  // et s'enroule. Le long d'un bras, les notes les plus reliées sont près du
  // centre. Un petit écart au hasard (toujours le même) évite l'alignement.
  var SPIRAL_TWIST = 3.4; // radians d'enroulement d'un bras, du bulbe au bord
  function computeSpiral() {
    var random = seeded(23);
    var core = hub ? hub.domain : null;
    var groups = Object.create(null);
    data.nodes.forEach(function (n) { (groups[n.domain] = groups[n.domain] || []).push(n); });
    Object.keys(groups).forEach(function (d) {
      groups[d].sort(function (a, b) { return b.links - a.links || (a.id < b.id ? -1 : 1); });
    });
    var bulge = core !== null && groups[core] ? groups[core] : [];
    if (hub && bulge.indexOf(hub) > 0) { bulge.splice(bulge.indexOf(hub), 1); bulge.unshift(hub); }
    var arms = data.domains.map(function (d) { return d.id; }).filter(function (d) { return d !== core && groups[d]; });
    var longest = arms.reduce(function (m, d) { return Math.max(m, groups[d].length); }, 1);
    var bulgeRadius = 14 + 6 * Math.sqrt(bulge.length);
    var inner = bulgeRadius * 1.25;
    var outer = inner + 50 + 22 * Math.sqrt(longest);
    var golden = Math.PI * (3 - Math.sqrt(5));
    bulge.forEach(function (n, i) {
      var r = bulgeRadius * Math.sqrt(i / Math.max(1, bulge.length)); // le cœur (rang 0) au centre
      targets[n.id] = { x: r * Math.cos(i * golden), y: 0, z: r * Math.sin(i * golden) };
    });
    arms.forEach(function (d, k) {
      var stars = groups[d];
      stars.forEach(function (n, i) {
        var t = (i + 0.5) / stars.length;
        var r = inner + (outer - inner) * Math.pow(t, 0.8);
        var angle = (2 * Math.PI * k) / arms.length + SPIRAL_TWIST * t;
        var jitter = (random() - 0.5) * (4 + 8 * t); // le bras s'élargit vers le bord
        var spread = (random() - 0.5) * 0.06;
        targets[n.id] = {
          x: (r + jitter) * Math.cos(angle + spread),
          y: 0,
          z: (r + jitter) * Math.sin(angle + spread),
        };
      });
    });
    galaxyRadius = outer;
    spiral = { arms: arms, inner: inner, outer: outer, bulge: bulgeRadius };
  }
  var galaxyRadius = 0;
  var spiral = null; // forme de la spirale, pour la poussière des bras
  var ARM_FOG_OPACITY = 0.06, ARM_FOG_PUFFS = 18;

  var tickAngle = 0; // angle de la galaxie au pas de calcul précédent
  var lastAlpha = 1; // vigueur actuelle du calcul : les étoiles sont posées quand elle retombe
  function clusterForce() {
    var nodes = [];
    // Cette force passe en dernier à chaque pas (déclarée après les liens et la
    // répulsion) : la limite du retour s'applique donc à la vitesse totale.
    function force(alpha) {
      lastAlpha = alpha;
      var progress = (performance.now() - releasedAt) / RELEASE_MS;
      var limit = progress < 1 ? RELEASE_MAX_STEP * (1 + 12 * progress * progress) : Infinity;
      var turned = tickAngle !== spinAngle;
      nodes.forEach(function (n) {
        // Chaque étoile vers sa place (grande spirale à plat, petite galaxie
        // en 3D), assez fort pour que les liens ne déforment pas la forme.
        var c = targetOf(n.id, n.domain);
        if (c && turned) {
          // La galaxie a tourné depuis le pas précédent : l'étoile est emportée
          // du même déplacement que sa place, sans retard ni à-coup (E20).
          var before = targetOf(n.id, n.domain, tickAngle);
          n.x += c.x - before.x;
          n.y += c.y - before.y;
          n.z += c.z - before.z;
        }
        if (c) {
          var k = 0.25 * alpha;
          n.vx += (c.x - n.x) * k;
          n.vy += (c.y - n.y) * k;
          n.vz += (c.z - n.z) * k;
        }
        if (limit < Infinity) {
          var v = Math.hypot(n.vx, n.vy, n.vz);
          if (v > limit) {
            var cut = limit / v;
            n.vx *= cut;
            n.vy *= cut;
            n.vz *= cut;
          }
        }
      });
      tickAngle = spinAngle;
    }
    force.initialize = function (list) { nodes = list; };
    return force;
  }

  // Vue à plat : chaque étoile est tenue sur le plan horizontal (y = 0).
  function applyFlat() {
    data.nodes.forEach(function (n) {
      if (flat) n.fy = 0;
      else delete n.fy;
    });
  }

  // Liens courbes (E28) : en 3D, chaque lien se courbe dans son propre plan
  // (toujours le même), comme les filaments de la toile cosmique ; à plat,
  // la courbe reste dans le plan du disque.
  function curveRotation(link) {
    if (flat) return 0;
    var a = typeof link.source === "object" ? link.source.id : link.source;
    var b = typeof link.target === "object" ? link.target.id : link.target;
    return phaseOf(a + "|" + b);
  }

  // Liens (E12) : presque invisibles de loin, de plus en plus nets quand la
  // caméra s'en approche. L'échelle est le rayon de la galaxie : la règle vaut
  // quels que soient le nombre de notes, l'écart choisi et la vue.
  var LINK_MIN = 0.03, LINK_MAX = 0.35, LINK_FAR = 1.5, LINK_NEAR = 0.3;
  var COMET_OPACITY = 0.6;
  function linkOpacity() { return LINK_MIN; }
  function linkFade(distance, reach) {
    var t = (LINK_FAR * reach - distance) / ((LINK_FAR - LINK_NEAR) * reach);
    return LINK_MIN + (LINK_MAX - LINK_MIN) * Math.min(1, Math.max(0, t));
  }
  function fadeLinks(cam) {
    var reach = 1;
    data.nodes.forEach(function (n) { reach = Math.max(reach, Math.hypot(n.x || 0, n.y || 0, n.z || 0)); });
    graph.graphData().links.forEach(function (l) {
      var line = l.__lineObj, a = l.source, b = l.target;
      if (!line || !line.material || typeof a !== "object" || typeof b !== "object") return;
      // La bibliothèque partage un matériau entre les liens de même couleur :
      // chaque lien reçoit le sien, pour avoir sa propre transparence.
      if (line.material !== l.__fadeMaterial) {
        if (l.__fadeMaterial) l.__fadeMaterial.dispose();
        l.__fadeMaterial = line.material.clone();
        line.material = l.__fadeMaterial;
      }
      line.visible = showLinks; // liens cachés (E39) : les comètes, rangées à part, restent
      var dx = (a.x + b.x) / 2 - cam.x, dy = (a.y + b.y) / 2 - cam.y, dz = (a.z + b.z) / 2 - cam.z;
      lum(l.__fadeMaterial, linkFade(Math.hypot(dx, dy, dz), reach));
      // Comètes (E24) : la bibliothèque leur donne 3 × l'opacité des liens, presque
      // rien maintenant ; elles gardent la leur, quelle que soit la distance.
      if (l.__photonsObj) l.__photonsObj.children.forEach(function (c) { if (c.material) lum(c.material, COMET_OPACITY); });
    });
  }

  // Longueur voulue d'un lien : l'écart entre les places de ses deux étoiles,
  // pour que les liens suivent le dessin au lieu de le déformer (par exemple
  // ramener les bouts des bras vers le centre). Sans place connue : une
  // longueur commune, qui s'allonge moins vite que l'écart entre amas.
  var domainOfId = Object.create(null);
  function linkDistance(link) {
    if (link) {
      var ia = typeof link.source === "object" ? link.source.id : link.source;
      var ib = typeof link.target === "object" ? link.target.id : link.target;
      var a = targetOf(ia, domainOfId[ia]), b = targetOf(ib, domainOfId[ib]);
      if (a && b) return Math.max(10, Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z));
    }
    return 28 * Math.sqrt(spacing);
  }

  // Les étoiles se replacent ; la vue d'ensemble sera recadrée quand elles se
  // seront reposées, sauf si une étoile est centrée.
  function resettle() {
    if (!graph) return;
    graph.d3Force("link").distance(linkDistance);
    if (!focused && !domainFocus) framed = false;
    graph.d3ReheatSimulation();
  }

  // --- Lumière et ciel (Three.js recopié dans vendor/, facultatif) --------------------------

  // Halo : un disque flou de la couleur du domaine. Texture partagée. Mélange
  // normal et non additif : le fond du canevas est transparent, un mélange
  // additif n'aurait rien sur quoi s'ajouter.
  var glowTexture = null;
  function glow() {
    if (!glowTexture) {
      var canvas = document.createElement("canvas");
      canvas.width = canvas.height = 128;
      var ctx = canvas.getContext("2d");
      var g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
      g.addColorStop(0, "rgba(255,255,255,1)");
      // L'étoile couvre le premier quart du rayon : la lumière visible commence là.
      g.addColorStop(0.25, "rgba(255,255,255,0.75)");
      g.addColorStop(0.45, "rgba(255,255,255,0.28)");
      g.addColorStop(0.7, "rgba(255,255,255,0.07)");
      g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 128, 128);
      glowTexture = new THREE.CanvasTexture(canvas);
    }
    return glowTexture;
  }

  function starRadius(node) {
    return 4 * Math.cbrt(2 + node.links * 0.8); // même calcul que nodeRelSize × ∛nodeVal
  }

  // Matériaux partagés par couleur : changer de thème change seulement le
  // matériau de chaque halo, sans reconstruire les étoiles.
  var haloMaterials = {};
  function haloMaterial(node) {
    var hex = starHex(node);
    var key = hex + (node.stale ? ":pale" : "");
    if (!haloMaterials[key]) {
      haloMaterials[key] = new THREE.SpriteMaterial({
        map: glow(),
        color: hex,
        transparent: true,
        opacity: node.stale ? 0.12 : 0.4, // l'éblouissement (E30) ajoute sa propre lueur
        depthWrite: false,
      });
    }
    return haloMaterials[key];
  }

  // Nébuleuse du domaine (E23) : chaque étoile porte un grand voile très pâle
  // de la couleur de son domaine ; les voiles d'un même amas se superposent
  // en un nuage doux. Texture sans cœur brillant, contrairement au halo.
  var cloudTexture = null;
  function cloud() {
    if (!cloudTexture) {
      var canvas = document.createElement("canvas");
      canvas.width = canvas.height = 128;
      var ctx = canvas.getContext("2d");
      var g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
      g.addColorStop(0, "rgba(255,255,255,1)");
      g.addColorStop(0.4, "rgba(255,255,255,0.45)");
      g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 128, 128);
      cloudTexture = new THREE.CanvasTexture(canvas);
    }
    return cloudTexture;
  }

  var NEBULA_OPACITY = 0.045, NEBULA_SIZE = 110;
  var nebulaMaterials = {};
  function nebulaMaterial(node) {
    var hex = domainHex(node);
    if (!nebulaMaterials[hex]) {
      nebulaMaterials[hex] = new THREE.SpriteMaterial({
        map: cloud(), color: hex, transparent: true, opacity: NEBULA_OPACITY, depthWrite: false,
      });
    }
    return nebulaMaterials[hex];
  }

  // Étoiles lumineuses (E13) : au lieu d'une boule, un cœur blanc éclatant
  // teinté sur les bords, et pour les étoiles assez reliées, de fines
  // aigrettes en croix, comme sur les photos de télescope. Textures partagées.
  var coreTexture = null, spikeTexture = null;
  function coreGlow() {
    if (!coreTexture) {
      var canvas = document.createElement("canvas");
      canvas.width = canvas.height = 64;
      var ctx = canvas.getContext("2d");
      var g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
      g.addColorStop(0, "rgba(255,255,255,1)");
      g.addColorStop(0.15, "rgba(255,255,255,0.95)");
      g.addColorStop(0.35, "rgba(255,255,255,0.35)");
      g.addColorStop(0.6, "rgba(255,255,255,0.08)");
      g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 64, 64);
      coreTexture = new THREE.CanvasTexture(canvas);
    }
    return coreTexture;
  }

  // Forme du cœur selon le type de note (E42) : la couleur n'est jamais la seule
  // information. Seul le petit cœur change ; halo, aigrettes et nébuleuse restent.
  // Tout type inconnu (ou absent) garde le rond.
  var SHAPE_OF = {
    decision: "diamond", preference: "diamond", // celles qui ne vieillissent jamais (H7)
    person: "square", client: "square",
    idea: "triangle",
    equipment: "hexagon",
  };
  var SHAPE_ORDER = ["diamond", "hexagon", "triangle", "square"];
  var SHAPE_SIGN = { round: "\u25cf", diamond: "\u25c6", hexagon: "\u2b22", triangle: "\u25b2", square: "\u25a0" };
  function shapeOf(node) {
    if (!shapes) return "round";
    return Object.prototype.hasOwnProperty.call(SHAPE_OF, node.type) ? SHAPE_OF[node.type] : "round";
  }
  var shapeTextures = {};
  function shapePoints(shape) {
    var r = 15, sides = { diamond: 4, square: 4, triangle: 3, hexagon: 6 }[shape];
    var start = { diamond: -Math.PI / 2, square: -Math.PI / 4, triangle: -Math.PI / 2, hexagon: 0 }[shape];
    if (shape === "square") r = 13 * Math.SQRT2; // même surface apparente que les autres
    var points = [];
    for (var i = 0; i < sides; i++) {
      var a = start + (i * 2 * Math.PI) / sides;
      points.push([32 + r * Math.cos(a), 32 + r * Math.sin(a) + (shape === "triangle" ? 3 : 0)]);
    }
    return points;
  }
  function coreShape(shape) {
    if (shape === "round") return coreGlow();
    if (!shapeTextures[shape]) {
      var canvas = document.createElement("canvas");
      canvas.width = canvas.height = 64;
      var ctx = canvas.getContext("2d");
      // Une lueur douce, comme le rond, puis la forme nette par-dessus.
      var g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
      g.addColorStop(0, "rgba(255,255,255,0.35)");
      g.addColorStop(0.6, "rgba(255,255,255,0.06)");
      g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 64, 64);
      ctx.beginPath();
      shapePoints(shape).forEach(function (p, i) { if (i) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
      ctx.closePath();
      ctx.shadowColor = "rgba(255,255,255,0.9)";
      ctx.shadowBlur = 6;
      ctx.fillStyle = "rgba(255,255,255,0.95)";
      ctx.fill();
      shapeTextures[shape] = new THREE.CanvasTexture(canvas);
    }
    return shapeTextures[shape];
  }

  function spikes() {
    if (!spikeTexture) {
      var N = 256, canvas = document.createElement("canvas");
      canvas.width = canvas.height = N;
      var ctx = canvas.getContext("2d");
      [[3, 1], [9, 0.22]].forEach(function (line) { // un trait fin, puis un voile autour
        var thick = line[0], alpha = line[1];
        var g = ctx.createLinearGradient(0, 0, N, 0);
        g.addColorStop(0, "rgba(255,255,255,0)");
        g.addColorStop(0.5, "rgba(255,255,255," + alpha + ")");
        g.addColorStop(1, "rgba(255,255,255,0)");
        ctx.fillStyle = g;
        ctx.fillRect(0, N / 2 - thick / 2, N, thick); // aigrette horizontale
        ctx.save();
        ctx.translate(N / 2, N / 2);
        ctx.rotate(Math.PI / 2);
        ctx.translate(-N / 2, -N / 2);
        ctx.fillRect(0, N / 2 - thick / 2, N, thick); // aigrette verticale
        ctx.restore();
      });
      spikeTexture = new THREE.CanvasTexture(canvas);
    }
    return spikeTexture;
  }

  var SPIKE_MIN_LINKS = 3; // en dessous, une étoile n'a pas d'aigrettes
  // Dans chaque domaine, l'étoile principale (la plus reliée, au centre de sa
  // petite galaxie) a les grandes aigrettes ; celles des autres restent plus
  // petites que les siennes (au plus SPIKE_SATELLITE de leur longueur).
  var SPIKE_LEAD = 7, SPIKE_OTHER = 4, SPIKE_SATELLITE = 0.45;
  var leads = Object.create(null); // étoile principale de chaque domaine
  function findLeads() {
    leads = Object.create(null);
    data.nodes.forEach(function (n) {
      var best = leads[n.domain];
      if (!best || n.links > best.links || (n.links === best.links && n.id < best.id)) leads[n.domain] = n;
    });
  }

  function spikeSize(node) {
    var lead = leads[node.domain];
    if (!lead || lead === node) return starRadius(node) * SPIKE_LEAD;
    return Math.min(starRadius(node) * SPIKE_OTHER, starRadius(lead) * SPIKE_LEAD * SPIKE_SATELLITE);
  }
  var coreMaterials = {}, spikeMaterials = {};
  function coreMaterial(node) {
    var hex = Themes.mix(starHex(node), "#ffffff", 0.55); // cœur presque blanc, teinté
    var shape = shapeOf(node);
    var key = hex + (node.stale ? ":pale" : "") + ":" + shape;
    if (!coreMaterials[key]) {
      coreMaterials[key] = new THREE.SpriteMaterial({
        map: coreShape(shape), color: hex, transparent: true, opacity: node.stale ? 0.3 : 1, depthWrite: false,
      });
    }
    return coreMaterials[key];
  }

  function spikeMaterial(node) {
    var hex = starHex(node);
    var key = hex + (node.stale ? ":pale" : "");
    if (!spikeMaterials[key]) {
      spikeMaterials[key] = new THREE.SpriteMaterial({
        map: spikes(), color: hex, transparent: true, opacity: node.stale ? 0.15 : 0.5, depthWrite: false,
      });
    }
    return spikeMaterials[key];
  }

  function lightSprite(material, size, order) {
    var sprite = new THREE.Sprite(material);
    sprite.scale.set(size, size, 1);
    sprite.raycast = function () {}; // seule la boule invisible de la bibliothèque capte la souris
    sprite.renderOrder = order;
    return sprite;
  }

  // Objet ajouté à chaque étoile : voile de nébuleuse, halo, aigrettes, cœur.
  function starLights(node) {
    var group = new THREE.Group();
    var r = starRadius(node);
    node.__veil = lightSprite(nebulaMaterial(node), NEBULA_SIZE, -1); // derrière tout le reste
    node.__haloSize = r * 5.5; // diamètre du halo : 2,75 fois celui de l'étoile
    node.__halo = lightSprite(haloMaterial(node), node.__haloSize, 0);
    node.__core = lightSprite(coreMaterial(node), r * 2.4, 2);
    group.add(node.__veil);
    group.add(node.__halo);
    if (node.links >= SPIKE_MIN_LINKS) {
      node.__spikes = lightSprite(spikeMaterial(node), spikeSize(node), 1);
      group.add(node.__spikes);
    }
    group.add(node.__core);
    // Couronne « lue par Claude » (E38) : cachée tant que la note n'a pas été lue.
    node.__read = lightSprite(new THREE.SpriteMaterial({
      map: readTexture(), color: READ_COLOR, transparent: true, opacity: 0, depthWrite: false,
    }), node.__haloSize * READ_SIZE, 3);
    node.__read.visible = false;
    group.add(node.__read);
    return group;
  }

  // Bulbe de la vue à plat (E17) : une lueur chaude au cœur de la galaxie.
  var bulgeGlow = null;
  function buildBulge() {
    var sprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map: cloud(), color: "#ffd9a8", transparent: true, opacity: 0.22, depthWrite: false,
    }));
    sprite.raycast = function () {};
    sprite.renderOrder = -1;
    return sprite;
  }

  // Repère de sélection (E34) : un fin anneau en quatre arcs autour de l'étoile
  // choisie, ou de l'étoile principale du domaine suivi (E33). Discret, il tourne
  // lentement, immobile en mode calme. Il ne capte pas la souris.
  var SELECT_OPACITY = 0.55, SELECT_SIZE = 7;
  var selectMark = null;
  function ringTexture() {
    var canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    var ctx = canvas.getContext("2d");
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 5;
    ctx.lineCap = "round";
    for (var i = 0; i < 4; i++) {
      ctx.beginPath();
      ctx.arc(64, 64, 54, i * Math.PI / 2 + 0.3, (i + 1) * Math.PI / 2 - 0.3);
      ctx.stroke();
    }
    return new THREE.CanvasTexture(canvas);
  }
  function buildSelectMark() {
    var sprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map: ringTexture(), color: "#cfd8ff", transparent: true, opacity: SELECT_OPACITY, depthWrite: false, depthTest: false,
    }));
    sprite.raycast = function () {};
    sprite.visible = false;
    return sprite;
  }
  function selectedStar() {
    return focused || (domainFocus ? leads[domainFocus.id] : null) || null;
  }
  function placeSelectMark(now) {
    if (!selectMark) return;
    var star = selectedStar();
    selectMark.visible = !!star && isFinite(star.x) && isFinite(star.y) && isFinite(star.z);
    if (!selectMark.visible) return;
    selectMark.position.set(star.x, star.y, star.z); // l'étoile elle-même, pas sa place
    var size = Math.max(8, starRadius(star) * SELECT_SIZE);
    selectMark.scale.set(size, size, 1);
    if (!calm) selectMark.material.rotation = now * 0.0003;
  }

  // « Ce que Claude a lu » (E38) : une couronne dorée autour des étoiles que
  // Claude a lues depuis 2 heures. Elle est vive juste après la lecture, puis
  // pâlit doucement jusqu'au quart, et disparaît après 2 heures. Les deux
  // premières minutes, elle respire (immobile en mode calme).
  var READ_COLOR = "#ffcf7a", READ_OPACITY = 0.55, READ_FLOOR = 0.25, READ_SIZE = 1, READ_PULSE_MS = 120000;
  var readAt = Object.create(null); // chemin de la note → heure de sa dernière lecture (ms)
  var readWindowMs = 2 * 3600 * 1000;
  var readTextureCache = null;
  function readTexture() {
    if (!readTextureCache) {
      var canvas = document.createElement("canvas");
      canvas.width = canvas.height = 128;
      var ctx = canvas.getContext("2d");
      var g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
      g.addColorStop(0, "rgba(255,255,255,0)");
      g.addColorStop(0.42, "rgba(255,255,255,0)");
      g.addColorStop(0.58, "rgba(255,255,255,0.9)");
      g.addColorStop(0.72, "rgba(255,255,255,0.3)");
      g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 128, 128);
      readTextureCache = new THREE.CanvasTexture(canvas);
    }
    return readTextureCache;
  }
  function setReads(items, minutes) {
    readWindowMs = Math.max(1, minutes || 120) * 60000;
    readAt = Object.create(null);
    (items || []).forEach(function (item) {
      var ms = Date.parse(item.time);
      if (isFinite(ms) && !(readAt[item.path] >= ms)) readAt[item.path] = ms;
    });
  }
  function readLevel(node, nowMs) {
    var at = readAt[node.id];
    if (at === undefined) return 0;
    var age = Math.max(0, nowMs - at);
    if (age > readWindowMs) return 0;
    return 1 - (1 - READ_FLOOR) * age / readWindowMs;
  }
  function placeReadMarks(now) {
    var nowMs = Date.now();
    data.nodes.forEach(function (n) {
      if (!n.__read) return;
      var level = readLevel(n, nowMs);
      n.__read.visible = showReads && level > 0; // couronnes cachées (E39) : les lectures restent notées
      if (!n.__read.visible) return;
      var fresh = moving() && nowMs - readAt[n.id] < READ_PULSE_MS;
      var pulse = fresh ? 1 + 0.18 * Math.sin(now * 0.004) : 1;
      lum(n.__read.material, READ_OPACITY * level);
      var size = n.__haloSize * READ_SIZE * pulse;
      n.__read.scale.set(size, size, 1);
    });
  }
  function focusPath(id) {
    var node = data && data.nodes.find(function (n) { return n.id === id; });
    if (node && graph && focused !== node) focusOn(node);
  }

  // Poussière décorative. Ce ne sont pas des notes : elle ne capte pas la souris.
  // - Vue à plat (E17) : minuscules points le long de chaque bras, de la
  //   couleur du domaine, poussière chaude dans le bulbe et léger brouillard
  //   des bras. Avec quelques notes par bras, l'œil ne verrait pas la spirale.
  // - 3D (E26) : la même chose en petit pour chaque petite galaxie, avec une
  //   lueur au centre.
  var dust = null;
  function clearDust() {
    if (!dust) return;
    graph.scene().remove(dust);
    // Les voiles partagent la géométrie interne des sprites de Three.js : on
    // ne libère que celle de la poussière, et les matériaux.
    dust.traverse(function (c) {
      if (c.isPoints) c.geometry.dispose();
      if (c.material) c.material.dispose();
    });
    dust = null;
  }

  function dustPoints(positions, colors, size) {
    var geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    var points = new THREE.Points(geometry, new THREE.PointsMaterial({
      size: size, vertexColors: true, transparent: true, opacity: DUST_OPACITY, depthWrite: false,
      map: coreGlow(), // des points ronds et doux, pas des carrés
    }));
    points.raycast = function () {};
    return points;
  }

  function fogPuff(material, x, y, z, size) {
    var puff = new THREE.Sprite(material);
    puff.position.set(x, y, z);
    puff.scale.set(size, size, 1);
    puff.raycast = function () {};
    puff.renderOrder = -1;
    return puff;
  }

  function buildDust() {
    clearDust();
    dust = new THREE.Group();
    if (flat) {
      if (spiral) buildSpiralDust();
    } else {
      buildMiniDust();
    }
    graph.scene().add(dust);
  }

  function buildSpiralDust() {
    var random = seeded(31);
    var positions = [], colors = [];
    function add(x, z, hex, light) {
      var c = rgb(hex);
      positions.push(x, (random() - 0.5) * 3, z);
      colors.push(c[0] / 255 * light, c[1] / 255 * light, c[2] / 255 * light);
    }
    for (var i = 0; i < 500; i++) { // bulbe : plus dense au centre
      var r = spiral.bulge * 1.4 * Math.pow(random(), 1.6), a = random() * Math.PI * 2;
      add(r * Math.cos(a), r * Math.sin(a), "#ffd9a8", 0.7 + random() * 0.3);
    }
    spiral.arms.forEach(function (d, k) {
      var hex = domainColors[d] || "#8fa2ff";
      for (var j = 0; j < 700; j++) {
        var t = random() * 1.12; // la poussière dépasse un peu la dernière étoile
        var radius = spiral.inner + (spiral.outer - spiral.inner) * Math.pow(t, 0.8);
        var angle = (2 * Math.PI * k) / spiral.arms.length + SPIRAL_TWIST * t;
        var width = 5 + 16 * t; // le bras s'élargit vers le bord
        var off = (random() + random() + random() - 1.5) * width; // plus dense au milieu du bras
        add((radius + off) * Math.cos(angle), (radius + off) * Math.sin(angle), hex, 0.35 + random() * 0.5);
      }
    });
    // Brouillard des bras : des voiles doux de la couleur du domaine, posés le
    // long de chaque bras ; de près, deux bras voisins se distinguent. Ils ne
    // pâlissent pas quand on s'approche : c'est de près qu'ils servent.
    spiral.arms.forEach(function (d, k) {
      var material = new THREE.SpriteMaterial({
        map: cloud(), color: domainColors[d] || "#8fa2ff", transparent: true, opacity: ARM_FOG_OPACITY, depthWrite: false,
      });
      for (var j = 0; j < ARM_FOG_PUFFS; j++) {
        var t = 0.04 + (1.1 * j) / (ARM_FOG_PUFFS - 1);
        var radius = spiral.inner + (spiral.outer - spiral.inner) * Math.pow(t, 0.8);
        var angle = (2 * Math.PI * k) / spiral.arms.length + SPIRAL_TWIST * t;
        dust.add(fogPuff(material, radius * Math.cos(angle), 0, radius * Math.sin(angle), 22 + 40 * t));
      }
    });
    dust.add(dustPoints(positions, colors, 2.6));
  }

  // Une petite galaxie par domaine (E26) : poussière sur deux bras, cœur de
  // poussière chaude, lueur au centre et voiles le long des bras. Chaque
  // galaxie est un groupe placé sur le centre de son domaine (× écart) à chaque image.
  // De près, la poussière et la lueur du centre pâlissent (jusqu'à
  // MINI_NEAR_FADE de leur éclat) : vues en gros plan, elles éblouissaient.
  var MINI_GLOW_OPACITY = 0.22, MINI_FOG_OPACITY = 0.05, DUST_OPACITY = 0.85, MINI_NEAR_FADE = 0.35;
  function buildMiniDust() {
    var random = seeded(53);
    minis.forEach(function (mini) {
      var hex = domainColors[mini.domain] || "#8fa2ff";
      var warm = Themes.mix(hex, "#ffe2b8", 0.6);
      var group = new THREE.Group();
      group.userData.domain = mini.domain;
      var positions = [], colors = [];
      function add(p, color, light) {
        var c = rgb(color);
        positions.push(p.x, p.y, p.z);
        colors.push(c[0] / 255 * light, c[1] / 255 * light, c[2] / 255 * light);
      }
      for (var i = 0; i < 160; i++) { // cœur, plus dense au centre
        var r = mini.size * 0.35 * Math.pow(random(), 1.7), a = random() * Math.PI * 2;
        add(miniPoint(mini, r * Math.cos(a), r * Math.sin(a), (random() - 0.5) * 3), warm, 0.6 + random() * 0.4);
      }
      for (var j = 0; j < 520; j++) { // deux bras
        var t = random() * 1.15;
        var radius = 5 + mini.size * Math.pow(t, 0.8);
        var angle = mini.turn + (j % 2) * Math.PI + MINI_TWIST * t;
        var off = (random() + random() + random() - 1.5) * (2 + 6 * t);
        add(miniPoint(mini, (radius + off) * Math.cos(angle), (radius + off) * Math.sin(angle), (random() - 0.5) * 2),
          hex, 0.3 + random() * 0.5);
      }
      var points = dustPoints(positions, colors, 2.4);
      group.add(points);
      var glowMaterial = new THREE.SpriteMaterial({
        map: cloud(), color: warm, transparent: true, opacity: MINI_GLOW_OPACITY, depthWrite: false,
      });
      group.add(fogPuff(glowMaterial, 0, 0, 0, mini.size * 1.2));
      group.userData.points = points.material;
      group.userData.glow = glowMaterial;
      group.userData.mini = mini;
      var fogMaterial = new THREE.SpriteMaterial({
        map: cloud(), color: hex, transparent: true, opacity: MINI_FOG_OPACITY, depthWrite: false,
      });
      for (var k = 0; k < 12; k++) {
        var tt = 0.1 + (k >> 1) / 5;
        var rr = 5 + mini.size * Math.pow(tt, 0.8);
        var aa = mini.turn + (k % 2) * Math.PI + MINI_TWIST * tt;
        var p = miniPoint(mini, rr * Math.cos(aa), rr * Math.sin(aa), 0);
        group.add(fogPuff(fogMaterial, p.x, p.y, p.z, 10 + 16 * tt));
      }
      dust.add(group);
    });
  }

  function refreshColors() {
    computeDomainColors();
    showLegend();
    if (!graph) return;
    if (window.THREE) buildDust();
    graph.nodeColor(function (n) { return starColor(n); }); // nouvelle fonction : la bibliothèque recolore
    graph.linkDirectionalParticleColor(function (l) { return cometColor(l); });
    data.nodes.forEach(function (n) {
      if (n.__halo) n.__halo.material = haloMaterial(n);
      if (n.__core) n.__core.material = coreMaterial(n);
      if (n.__spikes) n.__spikes.material = spikeMaterial(n);
      if (n.__veil) n.__veil.material = nebulaMaterial(n);
    });
  }

  // Hasard reproductible : le même ciel à chaque lancement.
  function seeded(seed) {
    return function () {
      seed = (seed + 0x6d2b79f5) | 0;
      var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Nébuleuses : base noire, nuages bleu nuit très doux. Image panoramique
  // (2:1) collée à l'intérieur d'une grande sphère ; chaque nuage est aussi
  // dessiné décalé d'une largeur pour que la couture ne se voie pas.
  function nebulaTexture() {
    var W = 2048, H = 1024, random = seeded(7);
    var canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    var ctx = canvas.getContext("2d");
    ctx.fillStyle = "#000000";
    ctx.fillRect(0, 0, W, H);
    // Légères touches de nébuleuse sur du noir. L'écran ne montre qu'environ
    // un septième de l'image, agrandi trois fois : un nuage de 40 pixels ici
    // en couvre 120 à l'écran. Mélange normal : un chevauchement ne dépasse
    // jamais la couleur du nuage.
    var tones = [[11, 15, 44], [8, 12, 36], [13, 10, 38], [6, 14, 32]];
    for (var i = 0; i < 22; i++) {
      var x = random() * W, y = H * (0.25 + random() * 0.5);
      var r = 12 + random() * 42, stretch = 1.3 + random() * 1.2;
      var tone = tones[Math.floor(random() * tones.length)];
      var alpha = 0.3 + random() * 0.4;
      [-W, 0, W].forEach(function (shift) {
        ctx.save();
        ctx.translate(x + shift, y);
        ctx.scale(stretch, 1); // nuages étirés : des voiles plutôt que des ronds
        var g = ctx.createRadialGradient(0, 0, 0, 0, 0, r);
        g.addColorStop(0, "rgba(" + tone.join(",") + "," + alpha + ")");
        g.addColorStop(0.45, "rgba(" + tone.join(",") + "," + (alpha * 0.4) + ")");
        g.addColorStop(1, "rgba(" + tone.join(",") + ",0)");
        ctx.fillStyle = g;
        ctx.fillRect(-r, -r, 2 * r, 2 * r);
        ctx.restore();
      });
    }
    var texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
  }

  function starLayer(random, count, size, opacity, color) {
    var positions = new Float32Array(count * 3);
    for (var i = 0; i < count; i++) {
      var u = random() * 2 - 1, theta = random() * Math.PI * 2, s = Math.sqrt(1 - u * u);
      var r = SKY_RADIUS * 0.8;
      positions[i * 3] = r * s * Math.cos(theta);
      positions[i * 3 + 1] = r * u;
      positions[i * 3 + 2] = r * s * Math.sin(theta);
    }
    var geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    var points = new THREE.Points(geometry, new THREE.PointsMaterial({
      color: color, size: size, sizeAttenuation: false, transparent: true, opacity: opacity, depthWrite: false,
      fog: false, // le ciel est « à l'infini » : jamais dans le brouillard
    }));
    points.raycast = function () {};
    return points;
  }

  // Le ciel suit la caméra (il est « à l'infini ») : on ne peut jamais s'en approcher.
  function buildSky() {
    var group = new THREE.Group();
    var dome = new THREE.Mesh(
      new THREE.SphereGeometry(SKY_RADIUS, 48, 32),
      new THREE.MeshBasicMaterial({ map: nebulaTexture(), side: THREE.BackSide, depthWrite: false, fog: false })
    );
    dome.raycast = function () {};
    dome.renderOrder = -2;
    group.add(dome);
    var random = seeded(11);
    group.add(starLayer(random, 1400, 1.1, 0.22, 0x7f8ab8)); // poussière d'étoiles
    group.add(starLayer(random, 120, 1.6, 0.45, 0xc9d1ff)); // quelques étoiles plus vives
    return group;
  }

  // --- Comètes et scintillement (E24, E25) ----------------------------------------------------

  // Les comètes et le scintillement bougent : arrêtés en mode calme et quand le
  // système demande moins d'animations.
  function moving() { return !calm && !reduceMotion; }

  // Une petite comète parcourt chaque lien, de la couleur de l'étoile de départ.
  function cometColor(link) {
    return typeof link.source === "object" ? starHex(link.source) : "#c9d1ff";
  }

  // Vitesse propre à chaque lien (de 0,6 à 1,4 fois la vitesse de base) : les
  // comètes d'une étoile très reliée ne partent pas toutes ensemble, comme une explosion.
  var COMET_SPEED = 0.004;
  var cometBrake = 1; // visite guidée, étape des liens : les comètes ralentissent (E50)
  function cometSpeed(link) {
    var a = typeof link.source === "object" ? link.source.id : link.source;
    var b = typeof link.target === "object" ? link.target.id : link.target;
    return COMET_SPEED * cometPace * cometBrake * (0.6 + 0.8 * phaseOf(a + ">" + b) / (Math.PI * 2));
  }

  function refreshComets() {
    if (!graph) return;
    var on = comets && moving();
    graph.linkDirectionalParticles(function () { return on ? 1 : 0; }); // nouvelle fonction : redessin
  }

  function claudeStars() {
    return data ? data.nodes.filter(function (n) { return n.author === "claude"; }) : [];
  }

  // Phase propre à chaque étoile, tirée de son chemin : elles ne scintillent pas ensemble.
  function phaseOf(id) {
    var h = 0;
    for (var i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) | 0;
    return ((h >>> 0) % 1000) / 1000 * Math.PI * 2;
  }

  // À chaque image : le halo des notes écrites par Claude respire ; les
  // nébuleuses pâlissent quand la caméra s'approche (on les traverse sans être
  // aveuglé) ; le bulbe suit le cœur de la galaxie.
  var twinklers = [];
  function animateLights(now) {
    // La boule de la bibliothèque n'est plus dessinée (même transparente, elle
    // cacherait la lumière derrière elle), mais elle capte toujours la souris.
    data.nodes.forEach(function (n) {
      var sphere = n.__threeObj;
      if (sphere && sphere.material && sphere.material.visible) sphere.material.visible = false;
    });
    var on = twinkle && moving();
    twinklers.forEach(function (n) {
      if (!n.__halo) return;
      var s = on ? 1 + 0.45 * Math.max(0, Math.sin(now * 0.0025 + n.__phase)) : 1;
      n.__halo.scale.set(n.__haloSize * s, n.__haloSize * s, 1);
    });
    var p = pivot(), cam = graph.camera().position;
    var away = Math.hypot(cam.x - p.x, cam.y - p.y, cam.z - p.z);
    var fade = Math.min(1, Math.max(0, (away - 120) / 300));
    Object.keys(nebulaMaterials).forEach(function (key) { lum(nebulaMaterials[key], NEBULA_OPACITY * fade); });
    fadeLinks(cam);
    var fog = graph.scene().fog;
    if (fog) fog.density = FOG_STRENGTH / Math.max(away, 50) / brightness(); // plus lumineux : brouillard plus léger
    if (dust && flat) {
      dust.scale.set(spacing, spacing, spacing); // places de la spirale × écart
      dust.rotation.set(0, spinAngle, 0); // la poussière tourne avec le disque (E20)
    }
    if (dust && !flat) {
      dust.scale.set(1, 1, 1);
      dust.rotation.set(0, 0, 0);
      var orbitTurn = new THREE.Quaternion().setFromAxisAngle(
        new THREE.Vector3(orbitAxis.x, orbitAxis.y, orbitAxis.z), spinAngle * ORBIT_RATIO);
      dust.children.forEach(function (group) {
        // Chaque petite galaxie sur le centre de son domaine, tournée sur
        // elle-même puis autour de la galaxie centrale, comme ses étoiles.
        var c = centers[group.userData.domain], mini = group.userData.mini;
        if (!c || !mini) return;
        var at = rotate({ x: c.x * spacing, y: c.y * spacing, z: c.z * spacing }, orbitAxis, spinAngle * ORBIT_RATIO);
        group.position.set(at.x, at.y, at.z);
        group.quaternion.setFromAxisAngle(new THREE.Vector3(mini.axis.x, mini.axis.y, mini.axis.z), spinAngle)
          .premultiply(orbitTurn);
        var near = Math.hypot(cam.x - at.x, cam.y - at.y, cam.z - at.z);
        var dim = Math.min(1, Math.max(MINI_NEAR_FADE, (near - mini.size * 0.5) / (mini.size * 2.5)));
        lum(group.userData.points, DUST_OPACITY * dim);
        lum(group.userData.glow, MINI_GLOW_OPACITY * dim);
      });
    }
    if (bulgeGlow) {
      bulgeGlow.visible = flat && !!hub;
      bulgeGlow.position.set(0, 0, 0); // centre du disque, place du cœur
      var size = galaxyRadius * spacing * 0.9;
      bulgeGlow.scale.set(size, size, 1);
    }
    placeSelectMark(now);
    placeReadMarks(now);
    applyBrightness(graph.scene());
  }

  // --- Caméra -------------------------------------------------------------------------------

  function setCalm(value) {
    calm = value;
    if (!reduceMotion) save("calm", calm); // demandé par le système : rien à retenir
    var button = document.getElementById("calm");
    button.textContent = calm ? texts.calm_off : texts.calm;
    button.setAttribute("aria-pressed", String(calm));
    refreshComets();
  }

  // Point que vise la caméra : l'étoile choisie (E12), sinon le centre de la
  // galaxie, place du cœur (E19), qui ne bouge pas quand la galaxie tourne ni
  // quand on tire le cœur au clic-molette.
  function pivot() {
    if (domainFocus) return domainPlace(domainFocus.id) || { x: 0, y: 0, z: 0 };
    var star = focused;
    // Tant que le calcul n'a pas posé les étoiles, elles n'ont pas de position :
    // le centre sert de pivot, sinon la caméra hériterait de valeurs « NaN ».
    if (!star || !isFinite(star.x) || !isFinite(star.y) || !isFinite(star.z)) return { x: 0, y: 0, z: 0 };
    return { x: star.x, y: star.y, z: star.z };
  }

  // Cœur de la galaxie (E19) : l'étoile qui relie le plus de domaines entre eux
  // (liens vers un autre domaine), puis le plus de liens en tout ; à égalité, la
  // première dans l'ordre des chemins, donc toujours la même.
  function findHub() {
    var domainOf = {}, bridges = {};
    data.nodes.forEach(function (n) { domainOf[n.id] = n.domain; bridges[n.id] = 0; });
    data.links.forEach(function (l) {
      var a = typeof l.source === "object" ? l.source.id : l.source;
      var b = typeof l.target === "object" ? l.target.id : l.target;
      if (domainOf[a] !== domainOf[b]) { bridges[a] += 1; bridges[b] += 1; }
    });
    return data.nodes.reduce(function (best, n) {
      if (!best) return n;
      if (bridges[n.id] !== bridges[best.id]) return bridges[n.id] > bridges[best.id] ? n : best;
      return n.links > best.links ? n : best;
    }, null);
  }

  // Rotation d'un vecteur v autour d'un axe unitaire k (formule de Rodrigues).
  function rotate(v, k, angle) {
    var c = Math.cos(angle), s = Math.sin(angle);
    var dot = k.x * v.x + k.y * v.y + k.z * v.z;
    var cross = { x: k.y * v.z - k.z * v.y, y: k.z * v.x - k.x * v.z, z: k.x * v.y - k.y * v.x };
    return {
      x: v.x * c + cross.x * s + k.x * dot * (1 - c),
      y: v.y * c + cross.y * s + k.y * dot * (1 - c),
      z: v.z * c + cross.z * s + k.z * dot * (1 - c),
    };
  }

  // Étoile choisie (E12) : la caméra suit sa place pendant que la galaxie
  // tourne, elle reste donc au centre de l'écran. On suit sa place et non
  // l'étoile : tirée au clic-molette, elle ne traîne pas la caméra avec elle.
  var focusMark = null;
  function followFocus() {
    var place = focused ? targetOf(focused.id, focused.domain) : domainFocus ? domainPlace(domainFocus.id) : null;
    if (place && focusMark && !flying) {
      var dx = place.x - focusMark.x, dy = place.y - focusMark.y, dz = place.z - focusMark.z;
      var controls = graph.controls();
      graph.camera().position.set(graph.camera().position.x + dx, graph.camera().position.y + dy, graph.camera().position.z + dz);
      if (controls && controls.target) controls.target.set(controls.target.x + dx, controls.target.y + dy, controls.target.z + dz);
    }
    focusMark = place;
  }

  // À chaque image (E20) : la galaxie tourne d'un pas, sauf en mode calme (E8)
  // ou pendant un vol de caméra. Le pas dépend du temps écoulé, pas du nombre
  // d'images : la vitesse ne varie pas quand l'ordinateur ralentit (E18). La
  // caméra ne tourne jamais seule : le sens de rotation reste le même, quel
  // que soit l'angle de vue.
  var lastFrame = 0;
  var skyTurn = null;
  function spin(now) {
    var elapsed = lastFrame ? Math.min(now - lastFrame, 100) : 16.7;
    lastFrame = now;
    if (graph && !calm && !flying && !touring) {
      spinAngle += (flat ? SPIN_MAX_FLAT : SPIN_MAX_3D) * currentSpeed() * (elapsed / 16.7);
    }
    if (graph) {
      var controls = graph.controls();
      if (controls) controls.maxDistance = flying ? Infinity : zoomLimit; // E56
      followFocus();
      if (lastAlpha < SETTLED_ALPHA) settled();
    }
    if (sky) {
      sky.position.copy(graph.camera().position);
      // Ciel immobile (E16) : il ne tourne pas ; sinon il tourne avec la galaxie.
      if (!skyTurn) skyTurn = new THREE.Vector3();
      var axis = flat ? { x: 0, y: 1, z: 0 } : orbitAxis;
      skyTurn.set(axis.x, axis.y, axis.z);
      sky.quaternion.setFromAxisAngle(skyTurn, skyFixed ? 0 : spinAngle * (flat ? 1 : ORBIT_RATIO));
    }
    if (graph && window.THREE) animateLights(now);
    window.requestAnimationFrame(spin);
  }

  // Les étoiles se sont posées : retour au rythme normal du calcul, et
  // cadrage de la vue d'ensemble s'il était attendu (après un changement d'écart ou de vue).
  function settled() {
    if (releasing) {
      releasing = false;
      graph.d3AlphaDecay(NORMAL_FADE);
    }
    if (framed) return;
    framed = true;
    // Étoile ou domaine choisi pendant que les étoiles se posaient : on ne l'abandonne
    // pas pour la vue d'ensemble (E17).
    if (focused || domainFocus) return;
    frame(flight(900));
  }
  var releasing = false;

  function fly(position, lookAt, duration) {
    var ms = duration === undefined ? flight(FLIGHT_MS) : duration;
    straight = 0;
    flying = true;
    graph.cameraPosition(position, lookAt, ms);
    window.setTimeout(function () { flying = false; }, ms + 50);
  }

  // Arrivée par l'étoile du logo (E60) : la caméra part de plus bas et avance en ligne droite, sans
  // jamais tourner. La galaxie apparaît donc derrière l'étoile (`starY` pixels du milieu de la fenêtre),
  // puis rejoint le milieu en grandissant. Renvoie sa place du moment : l'étoile la suit.
  var straight = 0; // vol en ligne droite en cours (0 : aucun)
  function flyStraight(view, far, duration, starY) {
    var p = view.lookAt, camera = graph.camera(), id = straight = performance.now();
    var toCamera = new THREE.Vector3(view.position.x - p.x, view.position.y - p.y, view.position.z - p.z);
    var perPixel = Math.tan((camera.fov * Math.PI) / 360) / (window.innerHeight / 2);
    var side = new THREE.Vector3().crossVectors(camera.up, toCamera);
    var shift = side.cross(toCamera).normalize().multiplyScalar(-starY * perPixel * toCamera.length() * far); // vers le bas
    // `now` : l'heure de l'image, la même pour l'étoile et la caméra, même sur un PC lent.
    function left(now) { var k = Math.min(1, Math.max(0, (now - id) / duration)); return (1 - k) * (1 - k); }
    function move(now) {
      if (straight !== id) return; // un autre déplacement a pris la main
      var rest = left(now), away = 1 + (far - 1) * rest;
      var x = p.x + shift.x * rest, y = p.y + shift.y * rest, z = p.z + shift.z * rest;
      graph.cameraPosition({ x: x + toCamera.x * away, y: y + toCamera.y * away, z: z + toCamera.z * away }, { x: x, y: y, z: z });
      if (rest > 0) { window.requestAnimationFrame(move); return; }
      straight = 0;
      flying = false;
    }
    flying = true;
    var controls = graph.controls();
    if (controls) controls.maxDistance = Infinity; // dès la première image : sinon la limite de recul (E56) la décale
    if (controls && controls.addEventListener) controls.addEventListener("start", function () { // souris ou molette : la main passe
      if (straight === id) { straight = 0; flying = false; }
    });
    move(id);
    return function (now) { var rest = left(now); return (starY * far * rest) / (1 + (far - 1) * rest); };
  }

  // Clic sur une étoile : elle devient le centre provisoire. La caméra s'en
  // approche en gardant l'angle de vue actuel, sans coller à l'étoile.
  function focusOn(node, duration) {
    if (focused === node) {
      // Panneau de lecture fermé : le clic le rouvre (E41) ; sinon on relâche l'étoile.
      if (window.RadastraReader && !window.RadastraReader.isOpen()) window.RadastraReader.open(node);
      else unfocus(); // second clic sur la même étoile
      return;
    }
    focused = node;
    domainFocus = null;
    if (window.RadastraReader) window.RadastraReader.open(node); // lecture de la note (E41)
    markLegend();
    var cam = graph.cameraPosition();
    var dx = cam.x - node.x, dy = cam.y - node.y, dz = cam.z - node.z;
    var length = Math.hypot(dx, dy, dz) || 1;
    var distance = FOCUS_DISTANCE + starRadius(node) * 4;
    fly({ x: node.x + (dx / length) * distance, y: node.y + (dy / length) * distance, z: node.z + (dz / length) * distance },
      { x: node.x, y: node.y, z: node.z }, duration);
  }

  // --- Visite guidée (E49, E50) ---------------------------------------------------------------
  // La visite ne déplace la caméra que par ces gestes. Vols lents et courts ;
  // aucun vol en mode calme ni si le système demande moins d'animations : la vue
  // change d'un coup. Pendant la visite, la galaxie ne tourne pas : l'image reste
  // immobile entre deux étapes, et la caméra ne suit jamais une comète.
  var TOUR_FLIGHT_MS = 1800;
  var touring = false;
  function tourFlight() { return calm || reduceMotion ? 0 : TOUR_FLIGHT_MS; }
  function nodeById(id) { return data && data.nodes.find(function (n) { return n.id === id; }); }
  var tour = {
    // Seul le thème réaliste colore les étoiles selon leur âge ; les autres, selon le domaine.
    ageColors: function () { return theme === "realistic"; },
    // Scintillement des notes de Claude allumé dans les Réglages ?
    twinkles: function () { return twinkle; },
    // Étoiles à montrer : la plus reliée et la plus ancienne (la plus orange : la couleur se lit
    // mieux que sur une note juste périmée). Jamais un hub ni le dossier système.
    targets: function () {
      var notes = (data ? data.nodes : []).filter(function (n) {
        return n.type !== "hub" && n.type !== "log" && String(n.domain).charAt(0) !== "_";
      });
      var linked = notes.slice().sort(function (a, b) { return (b.links || 0) - (a.links || 0); })[0];
      var oldest = notes.slice().sort(function (a, b) { return (b.age || 0) - (a.age || 0); })[0];
      // Note de Claude la plus reliée (étape 7, E52) : elle scintille.
      var claude = notes.filter(function (n) { return n.author === "claude"; })
        .sort(function (a, b) { return (b.links || 0) - (a.links || 0); })[0];
      return { linked: linked && linked.links ? linked.id : null, oldest: oldest ? oldest.id : null,
        claude: claude ? claude.id : null };
    },
    hold: function (value) { touring = !!value; },
    // Regarder une étoile sans ouvrir la note. Elle devient l'étoile choisie : son anneau
    // de sélection la montre, et un clic dessus ouvre sa note.
    look: function (id) {
      var node = nodeById(id);
      if (!graph || !node) return;
      if (window.RadastraReader) window.RadastraReader.close();
      focused = node;
      domainFocus = null;
      markLegend();
      var at = node; // position de l'étoile dessinée (comme pour un clic, focusOn)
      var cam = graph.cameraPosition();
      var dx = cam.x - at.x, dy = cam.y - at.y, dz = cam.z - at.z;
      var length = Math.hypot(dx, dy, dz) || 1;
      var distance = (FOCUS_DISTANCE + starRadius(node) * 4) * 1.6; // un peu de recul : on voit les voisines
      fly({ x: at.x + (dx / length) * distance, y: at.y + (dy / length) * distance, z: at.z + (dz / length) * distance },
        { x: at.x, y: at.y, z: at.z }, tourFlight());
    },
    // Ouvrir une note, comme un clic sur son étoile.
    open: function (id) {
      var node = nodeById(id);
      if (!graph || !node) return;
      // Déjà regardée à l'étape d'avant : la caméra est en place, on ouvre seulement la note.
      if (focused === node) { if (window.RadastraReader) window.RadastraReader.open(node); return; }
      focusOn(node, tourFlight());
    },
    overview: function () {
      if (!graph) return;
      if (window.RadastraReader) window.RadastraReader.close();
      focused = null;
      domainFocus = null;
      markLegend();
      frame(tourFlight());
    },
    slowComets: function (value) {
      cometBrake = value ? 0.35 : 1;
      if (graph) graph.linkDirectionalParticleSpeed(function (l) { return cometSpeed(l); });
    },
  };

  // Clic dans le vide pendant qu'un menu est ouvert : il se ferme, comme avec Échap (E63).
  // Un texte en cours n'est jamais perdu : correction (une question est posée), texte collé
  // pas encore envoyé (le panneau reste ouvert).
  function closeMenu() {
    if (window.RadastraTour && window.RadastraTour.isOpen()) return false; // la visite gère ses panneaux
    var open = ["settings", "inbox", "reads", "search", "connect"].filter(function (id) {
      return !document.getElementById(id).hidden;
    })[0];
    if (!open) return false;
    var pasted = document.querySelector("#inbox .paste-text");
    if (open === "inbox" && pasted && pasted.value.trim()) return true;
    document.getElementById(open + "-toggle").click();
    return true;
  }

  // Clic dans le vide (ou second clic) : retour à la vue d'ensemble, autour du cœur.
  function unfocus() {
    focused = null;
    domainFocus = null;
    markLegend();
    if (window.RadastraReader) window.RadastraReader.close();
    frame(flight(FLIGHT_MS));
  }

  // Place d'un domaine : celle de son étoile principale (la plus reliée, celle
  // aux grandes aigrettes). En 3D, le centre de sa petite galaxie ; à plat, la
  // première étoile de son bras, au départ du bulbe.
  function domainPlace(domain) {
    var lead = leads[domain];
    return lead ? targetOf(lead.id, lead.domain) : null;
  }

  // Clic sur un domaine de la légende (E33) : la caméra recule juste assez pour
  // voir tout le domaine, dans sa direction actuelle, puis le suit pendant que la
  // galaxie tourne. Second clic sur le même domaine : retour à la vue d'ensemble.
  function focusDomain(id) {
    if (!graph) return;
    if (domainFocus && domainFocus.id === id) {
      unfocus();
      return;
    }
    var p = domainPlace(id);
    if (!p) return;
    if (window.RadastraReader) window.RadastraReader.close(); // un domaine n'est pas une note
    focused = null;
    domainFocus = { id: id };
    markLegend();
    var reach = 0;
    data.nodes.forEach(function (n) {
      if (n.domain !== id) return;
      var t = targetOf(n.id, n.domain);
      reach = Math.max(reach, Math.hypot(t.x - p.x, t.y - p.y, t.z - p.z) + starRadius(n));
    });
    var camera = graph.camera(), cam = graph.cameraPosition();
    var half = (camera.fov * Math.PI) / 360;
    var halfWide = Math.atan(Math.tan(half) * camera.aspect);
    var distance = Math.max(FOCUS_DISTANCE, (reach / Math.sin(Math.min(half, halfWide))) * 1.1 + 20);
    var dx = cam.x - p.x, dy = cam.y - p.y, dz = cam.z - p.z;
    var length = Math.hypot(dx, dy, dz) || 1;
    fly({ x: p.x + (dx / length) * distance, y: p.y + (dy / length) * distance, z: p.z + (dz / length) * distance }, p);
  }

  // Vue d'ensemble (E19) : la caméra vise le cœur de la galaxie et recule juste
  // assez pour voir toutes les étoiles, dans sa direction actuelle.
  function frame(duration) {
    var view = frameView();
    fly(view.position, view.lookAt, duration);
  }

  // Ouverture en vol (E29) : la caméra part de très loin dans la même
  // direction, puis plonge vers la vue d'ensemble. Instantané si le système
  // demande moins d'animations (E8).
  function intro(fromLogo, starY) {
    var view = frameView();
    var p = view.lookAt;
    framed = true; // la vue d'ensemble est celle de l'arrivée
    // Vue d'ensemble posée (après le vol d'ouverture) : la visite peut démarrer d'elle-même (E49).
    // Rechargée après « Garder » (V6) : on revient sur la vue d'ensemble, sans vol.
    var quiet = window.RadastraInbox && window.RadastraInbox.quietReload();
    var arrival = introFlight && !quiet ? flight(INTRO_MS) : 0;
    if (window.RadastraTour) window.setTimeout(window.RadastraTour.ready, arrival + 800);
    if (!introFlight || quiet) { // ouverture en vol décochée : directement la vue d'ensemble
      graph.cameraPosition(view.position, p);
      return;
    }
    if (fromLogo === true && arrival) return flyStraight(view, LOGO_FAR, arrival, starY);
    graph.cameraPosition({
      x: p.x + (view.position.x - p.x) * INTRO_FAR,
      y: p.y + (view.position.y - p.y) * INTRO_FAR,
      z: p.z + (view.position.z - p.z) * INTRO_FAR,
    }, p);
    fly(view.position, p, arrival);
  }

  function frameView() {
    var p = pivot(), cam = graph.cameraPosition(), camera = graph.camera();
    var reach = 0;
    data.nodes.forEach(function (n) {
      reach = Math.max(reach, Math.hypot(n.x - p.x, n.y - p.y, n.z - p.z) + starRadius(n));
    });
    var half = (camera.fov * Math.PI) / 360; // demi-angle vertical
    var halfWide = Math.atan(Math.tan(half) * camera.aspect); // demi-angle horizontal
    var distance = (reach / Math.sin(Math.min(half, halfWide))) * 1.08 + 20;
    if (isFinite(distance) && distance > 0) zoomLimit = distance * ZOOM_OUT_MAX; // E56
    var dx = cam.x - p.x, dy = cam.y - p.y, dz = cam.z - p.z;
    var length = Math.hypot(dx, dy, dz);
    if (length < 1e-6) { dx = 0; dy = 0; dz = 1; length = 1; }
    return {
      position: { x: p.x + (dx / length) * distance, y: p.y + (dy / length) * distance, z: p.z + (dz / length) * distance },
      lookAt: p,
    };
  }

  // Direction de la caméra pour la vue à plat : même azimut, vue plongeante (E17).
  function tiltCamera(duration) {
    var from = pivot(), cam = graph.cameraPosition();
    var dx = cam.x - from.x, dy = cam.y - from.y, dz = cam.z - from.z;
    var distance = Math.hypot(dx, dy, dz) || 400;
    // Étoile choisie : la caméra vise la place de l'étoile dans la nouvelle vue, pas
    // celle qu'elle quitte (sinon elle regarde le vide : écran noir, E17).
    var place = focused ? targetOf(focused.id, focused.domain) : null;
    var p = place && isFinite(place.x) && isFinite(place.y) && isFinite(place.z) ? place : from;
    var azimuth = Math.atan2(dx, dz);
    var elevation = flat ? FLAT_ELEVATION : 0.15;
    straight = 0;
    flying = true;
    graph.cameraPosition({
      x: p.x + distance * Math.cos(elevation) * Math.sin(azimuth),
      y: p.y + distance * Math.sin(elevation),
      z: p.z + distance * Math.cos(elevation) * Math.cos(azimuth),
    }, p, duration);
    window.setTimeout(function () { flying = false; }, duration + 50);
  }

  // --- Réglages (E14, E16, E17) -------------------------------------------------------------

  function setSpacing(value) {
    spacing = clampSpacing(value);
    save("spacing", spacing);
    resettle();
  }

  function setSpeed(value) {
    var value2 = clampSpeed(value);
    if (flat) { speedFlat = value2; save("speedFlat", speedFlat); }
    else { speed3d = value2; save("speed3d", speed3d); }
  }

  function setBright(value) {
    var level = clampBright(value);
    if (flat) { brightFlat = level; save("brightFlat", brightFlat); }
    else { bright3d = level; save("bright3d", bright3d); }
  }

  function setSkyFixed(value) {
    skyFixed = !!value;
    save("skyFixed", skyFixed);
  }

  function setFlat(value) {
    flat = !!value;
    save("flat", flat);
    document.getElementById("speed").value = String(currentSpeed()); // réglages propres à cette vue
    document.getElementById("bright").value = String(brightness());
    if (!graph) return;
    computeCenters();
    applyFlat();
    if (window.THREE) buildDust();
    graph.linkOpacity(linkOpacity());
    graph.linkCurveRotation(function (l) { return curveRotation(l); }); // nouvelle fonction : redessin
    tiltCamera(flight(FLIGHT_MS));
    resettle();
  }

  function setTheme(value) {
    theme = Themes.THEMES.indexOf(value) >= 0 ? value : "realistic";
    save("theme", theme);
    showColorPickers();
    refreshColors();
  }

  function setCustomColor(domain, hex) {
    if (!Themes.validHex(hex)) return;
    customColors[domain] = hex;
    saveColors();
    refreshColors();
  }

  function resetColors() {
    customColors = Object.create(null);
    saveColors();
    showColorPickers();
    refreshColors();
  }

  function setShowLinks(value) {
    showLinks = !!value;
    save("links", showLinks);
    if (graph) graph.graphData().links.forEach(function (l) { if (l.__lineObj) l.__lineObj.visible = showLinks; });
  }

  function setShowReads(value) {
    showReads = !!value;
    save("readMarks", showReads);
    if (graph && data) placeReadMarks(performance.now());
  }

  function setCometPace(value) {
    cometPace = clampPace(value);
    save("cometPace", cometPace);
    if (graph) graph.linkDirectionalParticleSpeed(function (l) { return cometSpeed(l); }); // nouvelle fonction : relue
  }

  function setComets(value) {
    comets = !!value;
    save("comets", comets);
    refreshComets();
  }

  // Éblouissement (E30) : les étoiles brillantes débordent de lumière. Il
  // passe après le dessin de la scène, par le compositeur de la bibliothèque.
  var bloomPass = null;
  function setupBloom() {
    if (bloomPass || !graph || !window.THREE || !window.THREE_BLOOM || typeof graph.postProcessingComposer !== "function") return;
    var size = new THREE.Vector2(window.innerWidth, window.innerHeight);
    bloomPass = new window.THREE_BLOOM.UnrealBloomPass(size, BLOOM_STRENGTH, BLOOM_RADIUS, BLOOM_THRESHOLD);
    bloomPass.enabled = bloom;
    graph.postProcessingComposer().addPass(bloomPass);
  }

  // Préparé seulement au premier allumage : coupé, il ne coûte rien.
  function setBloom(value) {
    bloom = !!value;
    if (bloom) setupBloom();
    if (bloomPass) bloomPass.enabled = bloom;
  }

  function setIntro(value) {
    introFlight = !!value;
    save("intro", introFlight);
  }

  function setLogoOpening(value) { // vaut pour le prochain lancement
    logoOpening = !!value;
    save("opening", logoOpening);
  }

  // Page prête : l'arrivée commence pendant la plongée dans l'étoile (E60), ou tout de suite sans animation.
  function pageReady(run) {
    if (window.RadastraOpening) window.RadastraOpening.ready(run);
    else if (run) run();
  }

  function setShapes(value) {
    shapes = !!value;
    save("shapes", shapes);
    if (!data || !data.nodes.length) return;
    data.nodes.forEach(function (n) { if (n.__core) n.__core.material = coreMaterial(n); });
    showLegend();
  }

  function setTwinkle(value) {
    twinkle = !!value;
    save("twinkle", twinkle);
    if (data && data.nodes.length) showLegend();
  }

  // Thème personnalisé : un sélecteur de couleur par domaine, prérempli avec
  // la couleur actuelle (choisie, sinon celle du thème contrasté).
  function showColorPickers() {
    var box = document.getElementById("custom-colors");
    var reset = document.getElementById("colors-reset");
    var custom = theme === "custom" && data && data.domains.length > 0;
    box.hidden = !custom;
    reset.hidden = !custom;
    reset.textContent = texts.colors_reset;
    box.replaceChildren();
    if (!custom) return;
    data.domains.forEach(function (d, i) {
      var row = el("label");
      row.appendChild(el("span", "", domainLabel(d.id)));
      var input = document.createElement("input");
      input.type = "color";
      input.value = Themes.domainColor("custom", d.id, i, d.color, customColors);
      input.setAttribute("aria-label", domainLabel(d.id));
      input.addEventListener("input", function () { setCustomColor(d.id, input.value); });
      row.appendChild(input);
      box.appendChild(row);
    });
  }

  // Listes « Format de la date » et « Format de l'heure » (E44, E45) : chaque choix
  // s'affiche avec l'exemple d'aujourd'hui, « Automatique » compris.
  function showFormatChoices() {
    var Dates = window.RadastraDates;
    if (!Dates) return;
    [["date", Dates.DATE_CHOICES, texts.date_format], ["time", Dates.TIME_CHOICES, texts.time_format]].forEach(function (row) {
      var kind = row[0];
      document.getElementById(kind + "-format-label").textContent = row[2];
      var list = document.getElementById(kind + "-format");
      list.replaceChildren();
      row[1].forEach(function (which) {
        var shown = Dates.example(kind, which);
        if (which === "auto") shown = texts.format_auto + " (" + shown + ")";
        else if (kind === "time") shown = texts["time_" + which] + " (" + shown + ")";
        var option = el("option", "", shown);
        option.value = which;
        list.appendChild(option);
      });
      list.value = Dates.choice(kind);
      list.setAttribute("aria-label", row[2]);
    });
  }

  function showSettings() {
    var input = document.getElementById("spacing");
    input.min = String(SPACING_MIN);
    input.max = String(SPACING_MAX);
    input.step = "0.1";
    input.value = String(spacing);
    input.setAttribute("aria-label", texts.spacing);
    document.getElementById("spacing-label").textContent = texts.spacing;
    var range = document.getElementById("speed");
    range.min = String(SPEED_MIN);
    range.max = String(SPEED_MAX);
    range.step = "0.05";
    range.value = String(currentSpeed());
    range.setAttribute("aria-label", texts.speed);
    document.getElementById("speed-label").textContent = texts.speed;
    var bright = document.getElementById("bright");
    bright.min = String(BRIGHT_MIN);
    bright.max = String(BRIGHT_MAX);
    bright.step = "0.05";
    bright.value = String(brightness());
    bright.setAttribute("aria-label", texts.brightness);
    document.getElementById("bright-label").textContent = texts.brightness;
    document.getElementById("sky-fixed").checked = skyFixed;
    document.getElementById("sky-fixed-label").textContent = texts.sky_fixed;
    document.getElementById("flat").checked = flat;
    document.getElementById("flat-label").textContent = texts.flat;
    document.getElementById("comets").checked = comets;
    document.getElementById("comets-label").textContent = texts.comets;
    var pace = document.getElementById("comet-pace");
    pace.min = String(PACE_MIN);
    pace.max = String(PACE_MAX);
    pace.step = "0.05";
    pace.value = String(cometPace);
    pace.setAttribute("aria-label", texts.comet_pace);
    document.getElementById("comet-pace-label").textContent = texts.comet_pace;
    document.getElementById("links-shown").checked = showLinks;
    document.getElementById("links-shown-label").textContent = texts.show_links;
    document.getElementById("read-marks").checked = showReads;
    document.getElementById("read-marks-label").textContent = texts.read_marks;
    document.getElementById("twinkle").checked = twinkle;
    document.getElementById("twinkle-label").textContent = texts.twinkle;
    document.getElementById("shapes").checked = shapes;
    document.getElementById("shapes-label").textContent = texts.shapes;
    helpOnce("links-shown", "links");
    helpOnce("shapes", "type");
    document.getElementById("logo-opening").checked = logoOpening;
    document.getElementById("logo-opening-label").textContent = texts.logo_opening;
    document.getElementById("intro").checked = introFlight;
    document.getElementById("intro-label").textContent = texts.intro;
    document.getElementById("theme-label").textContent = texts.theme;
    var select = document.getElementById("theme");
    select.replaceChildren();
    Themes.THEMES.forEach(function (name) {
      var option = el("option", "", texts["theme_" + name]);
      option.value = name;
      select.appendChild(option);
    });
    select.value = theme;
    select.setAttribute("aria-label", texts.theme);
    showFormatChoices();
    showColorPickers();
    var toggle = document.getElementById("settings-toggle");
    toggle.textContent = texts.settings;
    // Version du programme en bas des Réglages (E57), pour signaler un bug ; absente de la démo.
    var appVersion = document.getElementById("app-version"); // absent de demo.html
    if (appVersion) {
      appVersion.textContent = data && data.version ? "Radastra " + data.version : "";
      appVersion.hidden = !(data && data.version);
      var whatsNew = document.getElementById("whats-new"); // page des versions, dans le navigateur (E61)
      whatsNew.textContent = texts.whats_new;
      whatsNew.title = texts.whats_new_hint;
      whatsNew.hidden = appVersion.hidden;
      whatsNew.onclick = function () { window.RadastraBridge.openReleases(); };
    }
  }

  function toggleSettings() {
    var panel = document.getElementById("settings");
    panel.hidden = !panel.hidden;
    document.getElementById("settings-toggle").setAttribute("aria-expanded", String(!panel.hidden));
  }

  // --- Dessin -------------------------------------------------------------------------------

  function draw(received) {
    data = received;
    texts = data.texts || {};
    if (window.RadastraHelp) window.RadastraHelp.init(texts); // bulles « c'est quoi ? » (E48)
    if (window.RadastraSession) window.RadastraSession.init(texts, data.session); // coffre d'exemple (K9 à K12)
    if (window.RadastraDates) window.RadastraDates.init(data.formats, texts); // formats de date (E44, E45)
    if (window.RadastraInbox) window.RadastraInbox.init(texts); // écran « À valider » (E36)
    window.RadastraGalaxy = { setReads: setReads, focusPath: focusPath, tour: tour };
    if (window.RadastraTour) window.RadastraTour.init(texts, data.session); // visite guidée (E49)
    if (window.RadastraReads) window.RadastraReads.init(texts, data.nodes); // « Ce que Claude a lu » (E38)
    if (window.RadastraReader) window.RadastraReader.init(texts, data.nodes); // lecture d'une note (E41)
    if (window.RadastraSearch) window.RadastraSearch.init(texts, data.nodes); // recherche (E62)
    if (window.RadastraConnect) window.RadastraConnect.init(texts, data.session); // branchement à Claude (section 30)
    document.title = texts.title || "Radastra";
    document.getElementById("help").textContent = texts.help || "";
    setCalm(calm);
    showSettings();
    if (!data.nodes.length) {
      setStatus(texts.empty);
      pageReady();
      return;
    }
    if (!webglAvailable()) { // E58 : comme un coffre vide, le reste de la fenêtre marche
      setStatus(texts.no_webgl);
      pageReady();
      return;
    }
    setStatus("");
    computeDomainColors();
    showLegend();
    hub = findHub(); // avant les places : la spirale met le cœur au centre
    findLeads();
    data.nodes.forEach(function (n) { domainOfId[n.id] = n.domain; });
    computeCenters();
    applyFlat();
    twinklers = claudeStars();
    twinklers.forEach(function (n) { n.__phase = phaseOf(n.id); });

    var light = typeof window.THREE !== "undefined";
    var container = document.getElementById("galaxy");
    graph = ForceGraph3D()(container)
      .backgroundColor("rgba(0,0,0,0)")
      .showNavInfo(false)
      .nodeId("id")
      .nodeLabel(function () { return ""; }) // la fiche remplace l'info-bulle par défaut
      .nodeColor(starColor)
      .nodeVal(function (n) { return 2 + n.links * 0.8; })
      .nodeRelSize(4)
      .nodeResolution(16)
      // Avec Three.js, l'étoile visible est faite de lumières (starLights) : la
      // boule de la bibliothèque devient invisible mais capte toujours la souris.
      .nodeOpacity(light ? 0 : 0.95)
      .linkColor(function () { return "rgba(150,170,255,0.22)"; })
      .linkOpacity(linkOpacity())
      .linkWidth(0)
      .linkCurvature(LINK_CURVE)
      .linkCurveRotation(curveRotation)
      .linkDirectionalParticles(0) // les comètes sont réglées plus bas (refreshComets)
      .linkDirectionalParticleWidth(1.4)
      .linkDirectionalParticleSpeed(cometSpeed)
      .linkDirectionalParticleColor(cometColor)
      .onNodeHover(function (node) {
        underMouse = node || null;
        showCard(nearestStar(node));
      })
      // La bibliothèque passe aussi l'événement de souris : focusOn ne doit recevoir
      // que l'étoile, sinon l'événement est pris pour une durée de vol et la caméra
      // part vers une position impossible (écran noir).
      .onNodeClick(function (node) { focusOn(nearestStar(node)); }) // E59 : l'étoile visée
      .onBackgroundClick(function () { if (!closeMenu() && (focused || domainFocus)) unfocus(); })
      // Après un glisser au clic-molette, la bibliothèque laisse l'étoile tenue
      // là où on l'a lâchée sur un axe déjà tenu : en vue à plat, retour au plan.
      .onNodeDragEnd(function (node) {
        if (flat) node.fy = 0;
        releasedAt = performance.now(); // retour en douceur (E21)
        releasing = true;
        graph.d3AlphaDecay(RELEASE_FADE);
      })
      .graphData({ nodes: data.nodes, links: data.links });

    if (window.RADASTRA_DEMO) window.RADASTRA_DEBUG = { graph: graph, focused: function () { return focused; }, hub: function () { return hub; }, targets: function () { return targets; }, targetOf: targetOf, angle: function () { return spinAngle; }, bloom: setBloom, domainFocus: function () { return domainFocus; }, brightness: brightness, framed: function () { return framed; } }; // démo seulement
    if (light) {
      graph.nodeThreeObject(starLights).nodeThreeObjectExtend(true);
      sky = buildSky();
      graph.scene().add(sky);
      bulgeGlow = buildBulge();
      graph.scene().add(bulgeGlow);
      selectMark = buildSelectMark();
      graph.scene().add(selectMark);
      buildDust();
      graph.scene().fog = new THREE.FogExp2(0x000000, 0.001); // densité réglée à chaque image
    }
    if (flat) tiltCamera(0);
    refreshComets();

    // Le calcul ne s'arrête jamais : la bibliothèque ne redessine les étoiles
    // que pendant qu'il tourne, et la galaxie tourne en continu (E20). Le
    // cadrage attend que les étoiles se soient posées (settled).
    graph.cooldownTicks(Infinity).cooldownTime(Infinity).d3AlphaMin(0);
    graph.d3Force("cluster", clusterForce());
    graph.d3Force("charge").strength(-28);
    // Pas de force de centrage : elle décalerait toutes les étoiles ensemble
    // (la moyenne vers l'origine), loin de leurs places et de la poussière.
    graph.d3Force("center", null);
    graph.d3Force("link").distance(linkDistance);
    // Les étoiles sont presque posées avant la première image : l'ouverture
    // en vol arrive sur la galaxie déjà formée.
    graph.warmupTicks(150);
    window.setTimeout(function () { pageReady(intro); }, 60);
    window.addEventListener("resize", function () {
      graph.width(window.innerWidth).height(window.innerHeight);
    });
    window.requestAnimationFrame(spin);
  }

  document.getElementById("calm").addEventListener("click", function () { setCalm(!calm); });
  document.getElementById("settings-toggle").addEventListener("click", toggleSettings);
  // Échap ferme les Réglages, comme les autres panneaux (E47) ; la visite garde sa propre touche.
  document.addEventListener("keydown", function (event) {
    var panel = document.getElementById("settings");
    if (event.key !== "Escape" || panel.hidden) return;
    var tour = document.getElementById("tour");
    if (tour && !tour.hidden) return;
    toggleSettings();
    document.getElementById("settings-toggle").focus();
  });
  document.getElementById("spacing").addEventListener("input", function (event) { setSpacing(event.target.value); });
  document.getElementById("speed").addEventListener("input", function (event) { setSpeed(event.target.value); });
  document.getElementById("bright").addEventListener("input", function (event) { setBright(event.target.value); });
  document.getElementById("sky-fixed").addEventListener("change", function (event) { setSkyFixed(event.target.checked); });
  document.getElementById("flat").addEventListener("change", function (event) { setFlat(event.target.checked); });
  document.getElementById("comets").addEventListener("change", function (event) { setComets(event.target.checked); });
  document.getElementById("comet-pace").addEventListener("input", function (event) { setCometPace(event.target.value); });
  document.getElementById("links-shown").addEventListener("change", function (event) { setShowLinks(event.target.checked); });
  document.getElementById("read-marks").addEventListener("change", function (event) { setShowReads(event.target.checked); });
  document.getElementById("twinkle").addEventListener("change", function (event) { setTwinkle(event.target.checked); });
  document.getElementById("shapes").addEventListener("change", function (event) { setShapes(event.target.checked); });
  document.getElementById("logo-opening").addEventListener("change", function (event) { setLogoOpening(event.target.checked); });
  document.getElementById("intro").addEventListener("change", function (event) { setIntro(event.target.checked); });
  document.getElementById("theme").addEventListener("change", function (event) { setTheme(event.target.value); });
  ["date", "time"].forEach(function (kind) {
    document.getElementById(kind + "-format").addEventListener("change", function (event) {
      if (window.RadastraDates) window.RadastraDates.setChoice(kind, event.target.value);
    });
  });
  document.getElementById("colors-reset").addEventListener("click", resetColors);
  setStatus("…");
  window.RadastraBridge.getGraph().then(draw, function (error) {
    setStatus(String(error && error.message ? error.message : error));
    pageReady();
  });
})();

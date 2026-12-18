// Couleurs de la galaxie (section 22, E22) : trois thèmes.
//
// - Réaliste : la couleur d'une étoile dit sa fraîcheur, comme la température
//   d'une vraie étoile (récente = chaude, bleu-blanc ; ancienne = naine
//   orangée). Le domaine est porté par la nébuleuse, aux teintes des vraies
//   nébuleuses (hydrogène rose-rouge, oxygène turquoise, poussière bleue…).
// - Contrastées : une couleur franche par domaine (palette Okabe-Ito, lisible
//   par les daltoniens, E6), étoile et nébuleuse de la même couleur.
// - Personnalisées : la couleur choisie pour chaque domaine dans les réglages.
//
// Le nom du domaine reste toujours écrit (légende, fiche) : l'information ne
// repose jamais sur la couleur seule.
"use strict";

window.RadastraThemes = (function () {
  // Couleurs d'étoiles selon la température, de la plus chaude à la plus
  // froide (classes O, B, A, F, G, K, M ; tableau de M. Charity, vendian.org).
  // Repères en jours depuis la dernière mise à jour de la note.
  var AGE_RAMP = [
    [0, "#9bb0ff"],
    [14, "#aabfff"],
    [45, "#cad7ff"],
    [90, "#f8f7ff"],
    [180, "#fff4ea"],
    [365, "#ffd2a1"],
    [730, "#ffb46b"],
  ];
  var NO_DATE = "#fff4ea"; // sans date : une étoile « comme le Soleil »

  // Teintes de nébuleuses réelles, dans l'ordre des domaines (alphabétique, E6).
  var NEBULA = [
    "#c8506a", // hydrogène : rose-rouge
    "#3ba59b", // oxygène : turquoise
    "#4c6fd6", // poussière qui reflète la lumière : bleu
    "#c9964a", // poussière éclairée : or
    "#8e5cc4", // mélange hydrogène et oxygène : violet
    "#b5463c", // soufre : rouge profond
    "#5aa6c9", // bleu-vert pâle
    "#d07a9a", // rose
  ];

  var THEMES = ["realistic", "contrast", "custom"];

  // Nébuleuses et couleurs contrastées adoucies : mêlées pour un tiers au gris
  // de même luminosité (moins saturées, la teinte reste). Les couleurs choisies
  // à la main restent telles quelles.
  var SOFTEN = 0.35;

  function hexToRgb(hex) {
    var h = hex.replace("#", "");
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }

  function rgbToHex(rgb) {
    return "#" + rgb.map(function (v) {
      var s = Math.round(Math.max(0, Math.min(255, v))).toString(16);
      return s.length === 1 ? "0" + s : s;
    }).join("");
  }

  function soften(hex, amount) {
    var c = hexToRgb(hex);
    var grey = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
    return rgbToHex(c.map(function (v) { return v + (grey - v) * amount; }));
  }

  function mix(a, b, t) {
    var x = hexToRgb(a), y = hexToRgb(b);
    return rgbToHex([x[0] + (y[0] - x[0]) * t, x[1] + (y[1] - x[1]) * t, x[2] + (y[2] - x[2]) * t]);
  }

  // Couleur d'une étoile selon son âge : interpolation sur une échelle
  // logarithmique (les premiers jours changent plus que les suivants).
  function ageColor(age) {
    if (age === null || age === undefined || !isFinite(age)) return NO_DATE;
    var days = Math.max(0, age);
    if (days >= AGE_RAMP[AGE_RAMP.length - 1][0]) return AGE_RAMP[AGE_RAMP.length - 1][1];
    for (var i = 1; i < AGE_RAMP.length; i++) {
      if (days <= AGE_RAMP[i][0]) {
        var lo = Math.log(1 + AGE_RAMP[i - 1][0]), hi = Math.log(1 + AGE_RAMP[i][0]);
        return mix(AGE_RAMP[i - 1][1], AGE_RAMP[i][1], (Math.log(1 + days) - lo) / (hi - lo));
      }
    }
    return NO_DATE;
  }

  function validHex(value) {
    return typeof value === "string" && /^#[0-9a-fA-F]{6}$/.test(value);
  }

  // Couleur d'un domaine (nébuleuse, légende) selon le thème.
  // `index` : rang du domaine dans l'ordre alphabétique ; `contrastColor` : la
  // couleur Okabe-Ito envoyée par Python ; `custom` : couleurs choisies.
  function domainColor(theme, domain, index, contrastColor, custom) {
    if (theme === "custom" && custom && validHex(custom[domain])) return custom[domain];
    if (theme === "realistic") return soften(NEBULA[index % NEBULA.length], SOFTEN);
    return validHex(contrastColor) ? soften(contrastColor, SOFTEN) : contrastColor;
  }

  // Couleur d'une étoile selon le thème : fraîcheur en réaliste, domaine sinon.
  function starColor(theme, node, domainHex) {
    return theme === "realistic" ? ageColor(node.age) : domainHex;
  }

  return {
    THEMES: THEMES,
    AGE_RAMP: AGE_RAMP,
    NEBULA: NEBULA,
    ageColor: ageColor,
    domainColor: domainColor,
    starColor: starColor,
    validHex: validHex,
    hexToRgb: hexToRgb,
    mix: mix,
    soften: soften,
    SOFTEN: SOFTEN,
  };
})();

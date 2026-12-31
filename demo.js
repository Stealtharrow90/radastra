{ // La démo joue seule quand elle est à l'écran, sauf si le visiteur a demandé moins d'animations.
const v = document.getElementById("demo");
if (!matchMedia("(prefers-reduced-motion: reduce)").matches) new IntersectionObserver(([e]) => { if (e.isIntersecting) v.play().catch(() => {}); else v.pause(); }, {threshold: .35}).observe(v);
}

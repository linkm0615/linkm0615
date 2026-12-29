// Deterministic timeline: render(t) sets every animated element's state for time t (seconds).
(function(){
  const ease = x => 1 - Math.pow(1 - x, 3);
  const clamp = x => Math.max(0, Math.min(1, x));
  const els = [...document.querySelectorAll('[data-in]')];
  els.forEach(e => { if (e.dataset.type !== undefined) { e._full = e.textContent; } });
  window.render = function(t){
    for (const e of els) {
      const tin = parseFloat(e.dataset.in), tout = e.dataset.out ? parseFloat(e.dataset.out) : 1e9;
      const dur = parseFloat(e.dataset.dur || 0.35), anim = e.dataset.anim || 'fade';
      let p = ease(clamp((t - tin) / dur));
      let o = clamp((tout - t) / parseFloat(e.dataset.fo || 0.2));
      let op = Math.min(p, o), tr = '';
      if (anim === 'up') tr = `translateY(${(1-p)*50}px)`;
      if (anim === 'pop') tr = `scale(${0.82 + 0.18*p})`;
      if (anim === 'left') tr = `translateX(${(1-p)*-80}px)`;
      if (anim === 'right') tr = `translateX(${(1-p)*80}px)`;
      if (anim === 'stamp') { tr = `scale(${1 + (1-p)*0.8}) rotate(-8deg)`; }
      if (anim === 'wipe') { e.style.clipPath = `inset(0 ${(1-p)*100}% 0 0)`; op = o; }
      if (e.dataset.zoom) { const z = parseFloat(e.dataset.zoom); const q = clamp((t - tin)/Math.max(0.01,(Math.min(tout,tin+8)-tin))); tr += ` scale(${1 + z*q})`; }
      e.style.opacity = t < tin ? 0 : op;
      e.style.transform = tr;
      if (e._full !== undefined) {
        const cps = parseFloat(e.dataset.type || 18);
        const n = Math.max(0, Math.floor((t - tin) * cps));
        e.textContent = e._full.slice(0, n);
        if (n < e._full.length && t >= tin) e.classList.add('caret'); else e.classList.remove('caret');
      }
    }
  };
  window.render(0);
})();

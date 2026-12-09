/* Dubon website: interface sounds and the custom cursor.

   Sounds are synthesised with Web Audio, so there are no audio files. Browsers only let a
   page make sound after a click or a key press, so nothing plays before that. The switch
   in the navigation turns them off and the choice is remembered.

   The cursor replaces the system one on devices with a mouse, unless the visitor asked
   for reduced motion. It wraps around whatever can be clicked and turns into a small
   "speaking" orb over the animations.

   Both follow the "voice" of the section under the pointer: each section has a colour,
   a pitch shift and a waveform, so the page changes voice as you move through it. */
(function () {
  "use strict";

  var VOICES = [
    { rgb: "255, 207, 138", shift: 0, wave: "sine" },      // amber
    { rgb: "255, 122, 61", shift: 2, wave: "triangle" },   // orange
    { rgb: "255, 95, 163", shift: 5, wave: "sine" },       // pink
    { rgb: "158, 140, 255", shift: 7, wave: "triangle" }   // violet
  ];
  var SECTION_VOICE = { features: 1, details: 2, inside: 3, install: 0, questions: 2, more: 3 };
  var SCALE = [0, 2, 4, 7, 9, 12, 14, 16];                 // major pentatonic, in semitones
  var CLICKABLE = "a, button, summary";
  var STAGES = ".flow, .art";                              // the large animations
  var PANELS = ".card, .term, .stage";

  var voice = VOICES[0];
  var listeners = [];                                      // called when the voice changes or a sound plays

  function voiceFor(target) {
    var s = target && target.closest ? target.closest("section, footer") : null;
    if (!s) return VOICES[0];
    var i = SECTION_VOICE[s.id];
    return VOICES[i === undefined ? 1 : i];
  }
  function setVoice(v) {
    if (v === voice) return;
    voice = v;
    listeners.forEach(function (fn) { fn("voice"); });
  }
  function indexIn(selector, node) {
    return Math.max(0, Array.prototype.indexOf.call(document.querySelectorAll(selector), node));
  }

  /* ---------- sound ---------- */

  var Ctx = window.AudioContext || window.webkitAudioContext;
  var ctx = null, out = null, noise = null, lastHover = 0;
  var soundOn = true;
  try { soundOn = localStorage.getItem("dubon:sound") !== "0"; } catch (e) { /* private mode */ }

  // call from a click or key press: that is when a browser allows audio to start
  function unlock() {
    if (!Ctx || !soundOn) return;
    if (!ctx) {
      ctx = new Ctx();
      out = ctx.createGain();
      out.gain.value = 0.6;
      out.connect(ctx.destination);
    }
    if (ctx.state === "suspended") ctx.resume();
  }

  function hz(step) { return 440 * Math.pow(2, (step + voice.shift) / 12); }

  function tone(freq, o) {
    var t = ctx.currentTime + (o.at || 0), d = o.dur || 0.12;
    var osc = ctx.createOscillator(), g = ctx.createGain();
    osc.type = o.wave || voice.wave;
    osc.frequency.setValueAtTime(freq, t);
    if (o.to) osc.frequency.exponentialRampToValueAtTime(o.to, t + d);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(o.vol || 0.04, t + 0.006);
    g.gain.exponentialRampToValueAtTime(0.0001, t + d);
    osc.connect(g); g.connect(out);
    osc.start(t); osc.stop(t + d + 0.03);
  }

  function whoosh() {
    if (!noise) {
      noise = ctx.createBuffer(1, Math.floor(ctx.sampleRate * 0.5), ctx.sampleRate);
      var data = noise.getChannelData(0);
      for (var i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    }
    var t = ctx.currentTime, src = ctx.createBufferSource(), band = ctx.createBiquadFilter(), g = ctx.createGain();
    src.buffer = noise;
    band.type = "bandpass"; band.Q.value = 1.2;
    band.frequency.setValueAtTime(500, t);
    band.frequency.exponentialRampToValueAtTime(2600, t + 0.32);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.05, t + 0.08);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.36);
    src.connect(band); band.connect(g); g.connect(out);
    src.start(t); src.stop(t + 0.4);
  }

  function run(steps, gap, o) {
    steps.forEach(function (s, i) {
      tone(hz(s), { at: i * gap, dur: o.dur, vol: o.vol, wave: o.wave });
    });
  }

  var SOUNDS = {
    hover: function (i) { tone(hz(SCALE[i % SCALE.length]), { dur: 0.11, vol: 0.034 }); },
    panel: function (i) { tone(hz(SCALE[i % SCALE.length] - 12), { dur: 0.24, vol: 0.02, wave: "sine" }); },
    down: function () { tone(150, { to: 62, dur: 0.1, vol: 0.085, wave: "sine" }); },
    pluck: function (i) { tone(hz(SCALE[i % SCALE.length]), { dur: 0.42, vol: 0.05 }); },
    tap: function () { run([12, 19], 0.05, { dur: 0.09, vol: 0.036 }); },
    go: whoosh,
    open: function () { run([0, 7, 12], 0.055, { dur: 0.13, vol: 0.04 }); },
    close: function () { run([12, 7, 0], 0.055, { dur: 0.13, vol: 0.036 }); },
    done: function () { run([0, 4, 7, 12], 0.07, { dur: 0.3, vol: 0.042, wave: "sine" }); },
    on: function () { run([0, 12], 0.08, { dur: 0.18, vol: 0.045, wave: "sine" }); }
  };

  function say(name, arg) {
    if (!soundOn || !ctx || ctx.state !== "running") return;
    if (name === "hover" || name === "panel") {             // crossing a row of links must not machine-gun
      var now = performance.now();
      if (now - lastHover < 45) return;
      lastHover = now;
    }
    SOUNDS[name](arg || 0);
    listeners.forEach(function (fn) { fn("sound"); });
  }

  /* ---------- the sound switch in the navigation ---------- */

  var toggle = null;
  if (Ctx) {
    var nav = document.querySelector(".nav nav");
    if (nav) {
      toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "snd";
      toggle.setAttribute("aria-label", "Sound effects");
      toggle.innerHTML = '<span aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span>';
      nav.insertBefore(toggle, nav.querySelector(".btn"));
      var paint = function () {
        toggle.setAttribute("aria-pressed", soundOn ? "true" : "false");
        toggle.title = soundOn ? "Sound effects: on" : "Sound effects: off";
      };
      paint();
      toggle.addEventListener("click", function () {
        soundOn = !soundOn;
        try { localStorage.setItem("dubon:sound", soundOn ? "1" : "0"); } catch (e) { /* private mode */ }
        paint();
        if (soundOn) { unlock(); say("on"); }
      });
      var bounce = 0;
      listeners.push(function (what) {
        if (what !== "sound") return;
        toggle.classList.add("say");
        clearTimeout(bounce);
        bounce = setTimeout(function () { toggle.classList.remove("say"); }, 240);
      });
    }
  }

  /* ---------- what the pointer is over, shared by the sounds and the cursor ---------- */

  var hot = null, hotMode = "", panel = null;
  var cursor = null;                                       // set below when the custom cursor is in use

  function over(target, mouse) {
    setVoice(voiceFor(target));
    var el = target.closest ? target.closest(CLICKABLE) : null, mode = el ? "wrap" : "";
    if (!el && target.closest) { el = target.closest(STAGES); mode = el ? "orb" : ""; }
    var p = target.closest ? target.closest(PANELS) : null;
    if (p !== panel) {
      panel = p;
      if (p && mouse && mode !== "wrap") say("panel", indexIn(PANELS, p));
    }
    if (el === hot) return;
    hot = el; hotMode = mode;
    if (el && mouse && mode === "wrap") say("hover", indexIn(CLICKABLE, el));
    if (cursor) cursor.aim(el, mode);
  }

  document.addEventListener("pointerover", function (e) {
    over(e.target, e.pointerType === "mouse");
  });

  document.addEventListener("pointerdown", function (e) {
    unlock();
    if (e.pointerType !== "mouse") { hot = null; hotMode = ""; over(e.target, false); }
    if (hotMode === "orb" && hot) {                         // the animations play a note: left is low, right is high
      var b = hot.getBoundingClientRect();
      say("pluck", Math.min(SCALE.length - 1, Math.floor((e.clientX - b.left) / b.width * SCALE.length)));
    } else if (hotMode === "wrap") {
      say("down");
    }
  });
  document.addEventListener("keydown", unlock);

  document.addEventListener("click", function (e) {
    var el = e.target.closest ? e.target.closest(CLICKABLE) : null;
    if (!el || el === toggle) return;
    setVoice(voiceFor(el));
    if (el.tagName === "SUMMARY") say(el.parentNode.open ? "close" : "open");
    else if (el.id === "copy") say("done");
    else if ((el.getAttribute("href") || "").charAt(0) === "#") say("go");
    else say("tap");
  });

  /* ---------- cursor ---------- */

  var fine = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!fine || calm || !window.requestAnimationFrame) return;

  cursor = (function () {
    var root = document.documentElement;
    var el = document.createElement("div");
    el.className = "cur";
    el.setAttribute("aria-hidden", "true");
    el.innerHTML = '<div class="cur-halo"><div class="cur-ring"><span class="cur-bars"><i></i><i></i><i></i><i></i><i></i></span></div></div><div class="cur-dot"></div>';
    document.body.appendChild(el);
    var halo = el.firstChild, ring = halo.firstChild, dot = el.lastChild;   // the halo leaves room for the glow around the ring

    var REST = 36;                                         // ring diameter when over nothing
    var px = 0, py = 0;                                    // the pointer
    var x = 0, y = 0, w = REST, h = REST, r = REST / 2;    // the ring as drawn
    var target = null, mode = "", padX = 0, padY = 0, corner = 0, clip = null, cut = "";
    var down = false, kick = 0, raf = 0, last = 0, active = false;

    function show(on) {
      if (on === active) return;
      active = on;
      root.classList.toggle("fx-cursor", on);
      el.classList.toggle("show", on);
    }

    // a link that wraps over two lines has one box per line: use the one under the pointer
    function box(node) {
      var list = node.getClientRects();
      for (var i = 0; list.length > 1 && i < list.length; i++) {
        var b = list[i];
        if (px >= b.left - 2 && px <= b.right + 2 && py >= b.top - 2 && py <= b.bottom + 2) return b;
      }
      return node.getBoundingClientRect();
    }

    // the nearest ancestor that hides what overflows it, such as a row of cards that scrolls sideways
    function clipper(node) {
      for (var n = node.parentElement; n && n !== document.body; n = n.parentElement) {
        if (getComputedStyle(n).overflowX !== "visible") return n;
      }
      return null;
    }
    function setCut(left, right) {
      var c = (left ? "l" : "") + (right ? "r" : "");
      if (c === cut) return;
      cut = c;
      el.classList.toggle("cut-l", left);
      el.classList.toggle("cut-r", right);
    }

    function aim(node, m) {
      target = node; mode = node ? m : "";
      clip = mode === "wrap" ? clipper(node) : null;
      if (!clip) setCut(false, false);
      el.classList.toggle("wrap", mode === "wrap");
      el.classList.toggle("orb", mode === "orb");
      if (mode === "wrap") {
        var cs = getComputedStyle(node), boxed = parseFloat(cs.paddingLeft) > 3;
        corner = parseFloat(cs.borderTopLeftRadius) || 0;
        if (node.tagName === "SUMMARY") { padX = 16; padY = -5; corner = 16; }
        else if (boxed) { padX = 5; padY = 5; corner += 5; }
        else { padX = 10; padY = 6; corner = 10; }           // a bare text link
        el.classList.toggle("wide", node.getBoundingClientRect().width > 260);
      } else {
        el.classList.remove("wide");
      }
      wake();
    }

    function frame(now) {
      var dt = Math.min(now - last, 50) || 16.7; last = now;
      var move = 1 - Math.pow(0.76, dt / 16.7), grow = 1 - Math.pow(0.72, dt / 16.7);
      var tx = px, ty = py, tw = REST, th = REST, tr = REST / 2;

      if (target) {
        var b = box(target), l = b.left, r2 = b.right, t = b.top, bt = b.bottom, cutL = false, cutR = false;
        if (clip) {                                          // wrap only the part that can be seen
          var c = clip.getBoundingClientRect();
          if (l < c.left - 1) { l = c.left; cutL = true; }
          if (r2 > c.right + 1) { r2 = c.right; cutR = true; }
          t = Math.max(t, c.top); bt = Math.min(bt, c.bottom);
        }
        if (px < l - 10 || px > r2 + 10 || py < t - 10 || py > bt + 10) {
          hot = null; hotMode = ""; aim(null, "");           // it scrolled away from under the pointer
        } else if (mode === "wrap") {
          var x0 = cutL ? l : l - padX, x1 = cutR ? r2 : r2 + padX, y0 = t - padY, y1 = bt + padY;
          var cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
          // lean a little towards the pointer, never enough to uncover the element
          tx = cx + (cutL || cutR ? 0 : Math.max(-4, Math.min(4, (px - cx) * 0.08)));
          ty = cy + Math.max(-3, Math.min(3, (py - cy) * 0.14));
          tw = x1 - x0; th = y1 - y0; tr = Math.min(th / 2, corner);
          setCut(cutL, cutR);                                // the cut side fades out instead of ending in a hard edge
        } else {
          tw = th = 62; tr = 31;
        }
      }
      if (down) { tw -= 6; th -= 6; }
      tw += kick; th += kick;
      kick *= Math.pow(0.8, dt / 16.7); if (kick < 0.05) kick = 0;

      var ox = x, oy = y;
      x += (tx - x) * move; y += (ty - y) * move;
      w += (tw - w) * grow; h += (th - h) * grow; r += (tr - r) * grow;

      // at rest the ring stretches along the direction it is travelling
      var vx = x - ox, vy = y - oy, stretch = mode ? 0 : Math.min(Math.sqrt(vx * vx + vy * vy) / 70, 0.28);
      ring.style.width = w.toFixed(1) + "px";
      ring.style.height = h.toFixed(1) + "px";
      ring.style.borderRadius = r.toFixed(1) + "px";
      halo.style.transform = "translate3d(" + (x - w / 2).toFixed(1) + "px," + (y - h / 2).toFixed(1) + "px,0)" +
        (stretch > 0.01 ? " rotate(" + Math.atan2(vy, vx).toFixed(3) + "rad) scale(" + (1 + stretch).toFixed(3) + "," + (1 - stretch * 0.5).toFixed(3) + ")" : "");
      dot.style.transform = "translate3d(" + px + "px," + py + "px,0)";

      var settled = !target && !kick && Math.abs(tx - x) < 0.1 && Math.abs(ty - y) < 0.1 && Math.abs(tw - w) < 0.1 && Math.abs(th - h) < 0.1;
      raf = settled ? 0 : requestAnimationFrame(frame);
    }
    function wake() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } }

    function wave(strong) {
      var s = document.createElement("span");
      s.className = "cur-wave" + (strong ? " strong" : "");
      s.style.left = px + "px"; s.style.top = py + "px";
      el.appendChild(s);
      setTimeout(function () { el.removeChild(s); }, 800);
    }

    document.addEventListener("pointermove", function (e) {
      if (e.pointerType !== "mouse") return;
      px = e.clientX; py = e.clientY;
      if (!active) { x = px; y = py; show(true); }
      wake();
    }, { passive: true });
    document.addEventListener("pointerdown", function (e) {
      if (e.pointerType !== "mouse") { show(false); return; }  // a touch on a laptop with both
      down = true; wave(!!mode); wake();
    });
    document.addEventListener("pointerup", function () { down = false; wake(); });
    root.addEventListener("mouseleave", function () { show(false); });
    window.addEventListener("scroll", wake, { passive: true });

    function tint() { el.style.setProperty("--v", voice.rgb); }
    tint();
    listeners.push(function (what) {
      if (what === "voice") tint();
      else { kick = 9; wake(); }                              // the ring pulses with every sound
    });

    return { aim: aim };
  })();
})();

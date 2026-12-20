(function () {
  // Days since the last check-in, with the defaults: due at 300, reminders a week apart, contacts asked at 330,
  // both confirm on 335, 14-day cooling-off. The slider squeezes days 0–300 into its first half.
  var DUE = 300, REMIND = [300, 307, 314], ASK = 330, ATTEST = 335, PUBLISH = 349, END = 365, HALF = 500, STOP = 355;
  var TEXT = "Pay Tomas back first. The blue ledger is in the bottom drawer. I was never angry about the boat.";
  var ALPH = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var seed = 20260;
  function rnd() { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }
  var CT = Array.prototype.map.call(TEXT, function () { return ALPH[Math.floor(rnd() * ALPH.length)]; }).join("");

  var $ = function (id) { return document.getElementById(id); };
  var seal = $("seal"), note = $("note"), state = $("state"), range = $("days"), out = $("dayOut"),
      stage = $("stage"), flash = $("flash"), timer = null, open = false, raf = null;
  if (!seal) return;

  function day(v) { return v <= HALF ? Math.round(v * DUE / HALF) : Math.round(DUE + (v - HALF) * (END - DUE) / HALF); }
  function pos(d) { return d <= DUE ? d * HALF / DUE : HALF + (d - DUE) * HALF / (END - DUE); }
  function plural(n, w) { return n + " " + w + (n === 1 ? "" : "s"); }
  function say(msg) { flash.textContent = msg || ""; }

  function describe(d) {
    if (d < DUE) return "Sealed. Next check-in due in " + plural(DUE - d, "day") + ".";
    if (d < ASK) {
      var k = REMIND.filter(function (r) { return d >= r; }).length;
      return "Overdue. " + k + " of 3 reminders sent to you. One tap on Still here cancels everything.";
    }
    if (d < ATTEST) return "Your contacts have been asked whether anyone has heard from you.";
    if (d < PUBLISH) return "Both contacts confirmed. Cooling-off ends in " + plural(PUBLISH - d, "day") + ". A check-in still cancels it.";
    return "Published to the Necropolis. It can't be recalled.";
  }

  function setOpen(next) {
    if (next === open) return;
    open = next;
    seal.setAttribute("data-open", String(open));
    state.textContent = open ? "Published" : "Sealed";
    note.setAttribute("aria-label", open ? "Example note, published" : "Example note, sealed");
    if (raf) cancelAnimationFrame(raf);
    if (!open || reduce) { note.textContent = open ? TEXT : CT; return; }
    var start = performance.now(), dur = 1100;
    (function frame(now) {
      var p = Math.min(1, (now - start) / dur), n = Math.floor(p * TEXT.length), s = TEXT.slice(0, n);
      for (var i = n; i < TEXT.length; i++) s += TEXT[i] === " " ? " " : ALPH[Math.floor(Math.random() * ALPH.length)];
      note.textContent = s;
      if (p < 1) raf = requestAnimationFrame(frame);
    })(start);
  }

  function render() {
    var d = day(+range.value);
    out.textContent = "Day " + d + " without a check-in";
    range.setAttribute("aria-valuetext", "Day " + d);
    stage.textContent = describe(d);
    setOpen(d >= PUBLISH);
  }

  function stop() { if (timer) { clearInterval(timer); timer = null; } }

  range.addEventListener("input", function () { stop(); say(""); render(); });

  $("silent").addEventListener("click", function () {
    stop(); say("");
    if (reduce) { range.value = pos(STOP); render(); return; }
    if (day(+range.value) >= PUBLISH) range.value = 0;
    timer = setInterval(function () {
      var v = +range.value;
      range.value = v + (v < HALF ? 10 : 4); render();   // the quiet months pass quickly
      if (day(+range.value) >= STOP) stop();
    }, 24);
  });

  $("still").addEventListener("click", function () {
    stop();
    var d = day(+range.value);
    if (d >= PUBLISH) { say("Too late. Published notes can't be recalled."); return; }
    range.value = 0; render();
    say(d >= ATTEST ? "Check-in received. Release cancelled. It stays sealed." : "Check-in received. Back to day 0.");
  });

  note.textContent = CT;
  render();
})();

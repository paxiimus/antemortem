(function () {
  var MAX = 160, DUE = 90, REMIND = [90, 97, 104], ASK = 120, ATTEST = 125, PUBLISH = 139;
  var TEXT = "Mara, the blue ledger is in the bottom drawer. Pay Tomas back first. I was never angry about the boat. Take the good knife.";
  var ALPH = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var seed = 20260;
  function rnd() { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }
  var CT = Array.prototype.map.call(TEXT, function () { return ALPH[Math.floor(rnd() * ALPH.length)]; }).join("");

  var $ = function (id) { return document.getElementById(id); };
  var seal = $("seal"), note = $("note"), state = $("state"), range = $("days"), out = $("dayOut"),
      stage = $("stage"), flash = $("flash"), timer = null, open = false, raf = null;

  function say(msg) { flash.textContent = msg || ""; }

  function describe(d) {
    if (d < DUE) return "Sealed. Next check-in due in " + (DUE - d) + " day" + (DUE - d === 1 ? "" : "s") + ".";
    if (d < ASK) {
      var k = REMIND.filter(function (r) { return d >= r; }).length;
      return "Overdue. " + k + " of 3 reminders sent to you. One tap on Still here cancels everything.";
    }
    if (d < ATTEST) return "Your contacts have been asked whether anyone has heard from you.";
    if (d < PUBLISH) return "Both contacts confirmed. Cooling-off ends in " + (PUBLISH - d) + " day" + (PUBLISH - d === 1 ? "" : "s") + ". You can still cancel by checking in.";
    return "Published. The note is public and can't be recalled.";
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
    var d = +range.value;
    out.textContent = "Day " + d + " without a check-in";
    stage.textContent = describe(d);
    setOpen(d >= PUBLISH);
  }

  function stop() { if (timer) { clearInterval(timer); timer = null; } }

  range.addEventListener("input", function () { stop(); say(""); render(); });

  $("silent").addEventListener("click", function () {
    stop(); say("");
    if (reduce) { range.value = 145; render(); return; }
    if (+range.value >= PUBLISH) range.value = 0;
    timer = setInterval(function () {
      range.value = +range.value + 1; render();
      if (+range.value >= 145) stop();
    }, 28);
  });

  $("still").addEventListener("click", function () {
    stop();
    var d = +range.value;
    if (d >= PUBLISH) { say("Too late. Published notes can't be recalled."); return; }
    range.value = 0; render();
    say(d >= ATTEST ? "Check-in received. Release cancelled. The note stays sealed." : "Check-in received. The clock restarts.");
  });

  note.textContent = CT;
  render();
})();

/* Trace landing page: copy buttons, nav, tabs and the terminal replay. No dependencies. */
(() => {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------------------------------------------------------------- nav
  const nav = document.getElementById("nav");
  const onScroll = () => nav.classList.toggle("is-scrolled", window.scrollY > 8);
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  const toggle = document.querySelector(".nav__toggle");
  const menu = document.getElementById("mobile-menu");
  const setMenu = (open) => {
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    menu.hidden = !open;
  };
  toggle.addEventListener("click", () => setMenu(menu.hidden));
  menu.addEventListener("click", (e) => { if (e.target.tagName === "A") setMenu(false); });

  // ---------------------------------------------------------------- copy
  const toast = document.getElementById("toast");
  let toastTimer;
  const showToast = (text) => {
    toast.textContent = text;
    toast.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("is-visible"), 1800);
  };
  document.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", async () => {
      const text = button.getAttribute("data-copy");
      try {
        await navigator.clipboard.writeText(text);
        showToast("Copied to clipboard");
      } catch {
        showToast("Copy failed: select the command manually");
      }
    });
  });

  // ---------------------------------------------------------------- tabs (WAI-ARIA tabs pattern)
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  const select = (tab) => {
    tabs.forEach((t) => {
      const selected = t === tab;
      t.setAttribute("aria-selected", String(selected));
      t.tabIndex = selected ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = !selected;
    });
  };
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => select(tab));
    tab.addEventListener("keydown", (e) => {
      const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!delta) return;
      const next = tabs[(i + delta + tabs.length) % tabs.length];
      select(next);
      next.focus();
    });
  });

  // ---------------------------------------------------------------- terminal replay
  // Condensed from a recorded run (docs/BUILD_LOG.md, Build 004). Each entry: [delay ms, html].
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const y = (s) => `<span class="t-y">${esc(s)}</span>`;
  const dim = (s) => `<span class="t-dim">${esc(s)}</span>`;
  const ok = (s) => `<span class="t-ok">${esc(s)}</span>`;
  const bad = (s) => `<span class="t-bad">${esc(s)}</span>`;
  const b = (s) => `<span class="t-b">${esc(s)}</span>`;

  const PROMPT = "Checkout fails for gold customers with 'ValueError: order total cannot be negative'. Fix it.";
  const script = [
    [0, y(" _") + "\n" + y("| |_ _ __ __ _  ___ ___") + dim("    v0.1.0") + "\n" + y("| __| '__/ _` |/ __/ _ \\") + dim("   project  ~/buggy-shop") + "\n" +
        y("| |_| | | (_| | (_|  __/") + dim("   model    gemini-3.5-flash-lite") + "\n" + y(" \\__|_|  \\__,_|\\___\\___|") + dim("   mode     auto") + "\n\n"],
    [500, "TYPE"],
    [700, dim("Context: Python | tests: python -m pytest | error text found at shop/checkout.py:7") + "\n\n"],
    [700, b("Step 1") + "  " + y("->") + " run_tests()                    " + bad("tests failed: 1 failed") + "\n"],
    [400, "        " + y("->") + " read_file(shop/checkout.py)    " + ok("ok") + "\n"],
    [400, "        " + y("->") + " search_code(\"gold\")            " + ok("ok") + dim(" 3 matches") + "\n"],
    [600, b("Step 3") + "  " + y("->") + " read_file(shop/pricing.py)     " + ok("ok") + "\n"],
    [350, "        " + y("->") + " read_file(shop/discounts.py)   " + ok("ok") + "\n"],
    [700, b("Step 5") + "  " + y("hypothesis #1 supported:") + " TIER_DISCOUNTS stores 20, not 0.20,\n" +
          "          so subtotal * (1 - 20) goes negative\n"],
    [800, b("Step 6") + "  " + y("->") + " edit_file(shop/discounts.py)   " + ok("modified +3/-3") + "\n" +
          dim("            -    \"gold\": 20,") + "\n" + ok("            +    \"gold\": 0.20,") + "\n"],
    [800, b("Step 7") + "  " + y("->") + " run_tests()                    " + ok("tests passed: 1 passed") + "\n"],
    [800, b("Step 8") + "  " + y("Trace is verifying independently:") + " python -m pytest  " + ok("passed") + "\n\n"],
    [600, ok("Status: completed (verified_fix)") + "\n" + dim("Files changed: shop/discounts.py") + "\n" +
          dim("Originals are backed up. Undo all changes: trace undo df16d42a") + "\n\n" + y("trace") + dim(" > ") + '<span class="caret"></span>'],
  ];

  const term = document.getElementById("terminal");
  const replay = document.querySelector(".terminal__replay");
  let run = 0;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  async function play() {
    const id = ++run;
    term.innerHTML = "";
    if (reduceMotion) {
      term.innerHTML = script.map(([, h]) => (h === "TYPE" ? y("trace") + dim(" > ") + esc(PROMPT) + "\n\n" : h)).join("");
      return;
    }
    for (const [delay, html] of script) {
      await sleep(delay);
      if (id !== run) return;
      if (html === "TYPE") {
        term.insertAdjacentHTML("beforeend", y("trace") + dim(" > "));
        for (const ch of PROMPT) {
          if (id !== run) return;
          term.insertAdjacentHTML("beforeend", esc(ch));
          await sleep(14);
        }
        term.insertAdjacentHTML("beforeend", "\n\n");
      } else {
        term.insertAdjacentHTML("beforeend", html);
      }
    }
  }

  replay.addEventListener("click", play);
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) { play(); io.disconnect(); }
    }, { threshold: 0.35 });
    io.observe(term);
  } else {
    play();
  }
})();

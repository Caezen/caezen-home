/* Caezen Home "Claude Code is missing" banner: shown under the top bar when the app says claude can't be found
   (data.claude.found === false, rechecked on every data poll), because nothing can be opened or started without it.
   "Get Claude Code" opens the setup page (data.claude.url) in the browser; Dismiss hides it until Claude Code has been
   found and goes missing again. It goes by itself once Claude Code is installed. Follows the page data about once a
   second and repaints only when what it shows changes. */
const CZClaudeNote = (() => {
  const $ = (id) => document.getElementById(id);
  let painted = "";
  let dismissed = false;

  const info = () => { const d = window.CZ && CZ.getData(); return d && d.claude ? d.claude : null; };

  function paint() {
    const host = $("claudebanner");
    if (!host) return;
    const c = info();
    if (c && c.found) dismissed = false;  // fixed: a later loss shows the banner again
    const on = !!c && c.found === false && !dismissed;
    if (String(on) === painted) return;
    painted = String(on);
    host.hidden = !on;
    host.innerHTML = on ? `<div class="fmt warn" role="status">
      <svg class="i fmt-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-alert"/></svg>
      <div class="fmt-body"><p class="fmt-head" data-claude-head>Claude Code isn't installed yet, so chats and tasks can't start.</p>
        <p class="fmt-sub">Install Claude Code and sign in (run <code>claude</code> once). This goes away by itself once it's found.</p></div>
      <div class="fmt-actions">
        <button class="btn sm" type="button" data-claudebar="get">Get Claude Code</button>
        <button class="btn sm ghost" type="button" data-claudebar="dismiss">Dismiss</button>
      </div></div>` : "";
  }

  function onClick(ev) {
    const b = ev.target.closest("[data-claudebar]");
    if (!b) return;
    if (b.dataset.claudebar === "get") CZ.run(CZ.api.openUrl((info() || {}).url || "https://docs.claude.com/en/docs/claude-code/setup"));
    else { dismissed = true; paint(); }
  }

  const start = () => {
    $("claudebanner").addEventListener("click", onClick);
    paint();
    setInterval(paint, 1000);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
  return { paint };
})();

/* Caezen Home "no Projects folder" banner: shown once under the top bar when the app says no Projects folder is chosen
   (data.folder_known === false: no Projects folder setting and no %USERPROFILE%\Projects), because folder suggestions and
   project sharing stay off until one is. "Set Projects folder" opens Settings at Projects & Git; Dismiss hides it for good
   (kept in ui-state.json as folder_banner_off). It goes by itself once a folder is chosen, and is not shown on the Settings page
   itself. It follows the page data about once a second and repaints only when what it shows changes. */
const CZFolderNote = (() => {
  const $ = (id) => document.getElementById(id);
  let painted = "";

  const wanted = () => {
    const d = window.CZ && CZ.getData();
    return !!d && d.folder_known === false && !CZPrefs.get("folder_banner_off") && CZ.getView() !== "settings";
  };

  function paint() {
    const host = $("folderbanner");
    if (!host) return;
    const on = wanted();
    if (String(on) === painted) return;
    painted = String(on);
    host.hidden = !on;
    host.innerHTML = on ? `<div class="fmt" role="status">
      <svg class="i fmt-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-folder"/></svg>
      <div class="fmt-body"><p class="fmt-head" data-folder-head>No Projects folder is set, so folder suggestions and project sharing are off.</p></div>
      <div class="fmt-actions">
        <button class="btn sm" type="button" data-folderbar="set">Set Projects folder</button>
        <button class="btn sm ghost" type="button" data-folderbar="dismiss">Dismiss</button>
      </div></div>` : "";
  }

  function onClick(ev) {
    const b = ev.target.closest("[data-folderbar]");
    if (!b) return;
    if (b.dataset.folderbar === "set") CZ.settings.goTo("Projects & Git");
    else { CZPrefs.set("folder_banner_off", true); paint(); }
  }

  const start = () => {
    $("folderbanner").addEventListener("click", onClick);
    CZPrefs.ready().then(() => { paint(); setInterval(paint, 1000); });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
  return { paint };
})();

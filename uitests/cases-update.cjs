/* UI behaviour cases for the automatic update: the Update automatically setting with its Check for updates now button,
   and the "can't be applied automatically" banner. Same shape as cases.cjs. The preview stands in for the app:
   CAEZEN_SNAPSHOT.update is the update_status answer, CAEZEN_SNAPSHOT.update_check is what the button's call returns. */
const { ok, same } = require("./case-helpers.cjs");

const REASON = "this copy is on the sample-branch branch, not main";
const BLOCKED = { updated: false, from: "a", to: "a", blocked: true, reason: REASON };
const seed = (page, extra) => page.addInitScript((x) => { Object.assign(window.CAEZEN_SNAPSHOT, x); }, extra);
const banner = (page) => page.$eval("#updbanner", (e) => ({ hidden: e.hidden, text: e.textContent.replace(/\s+/g, " ").trim() }));

const cases = [
  { name: "update: Update automatically is a General switch, on by default, and saves", async run({ page }) {
    await page.click("#gear");
    await page.waitForSelector('input[data-setting="auto_update"]');
    ok(await page.isChecked('input[data-setting="auto_update"]'), "on by default");
    same((await page.textContent('[data-setting-row="auto_update"] label')).trim(), "Update automatically from GitHub", "label");
    same((await page.textContent('[data-setting-row="auto_update"] #set-auto_update-h')).trim(),
      "Checks every 15 minutes and pulls new versions of Caezen Home when it's safe. You still choose when to restart.", "help");
    await page.uncheck('input[data-setting="auto_update"]');
    await page.waitForFunction(() => document.getElementById("set-status").textContent === "Saved");
    same(await page.evaluate(() => window.CAEZEN_SNAPSHOT.auto_update), false, "saved");
  } },
  { name: "update: Check for updates now reports the outcome beside the setting", async run({ page }) {
    await page.click("#gear");
    await page.waitForSelector("[data-sset-update]");
    await page.click("[data-sset-update]");
    await page.waitForFunction(() => document.querySelector(".supd").textContent === "Up to date");
    ok(!(await page.isDisabled("[data-sset-update]")), "button is usable again");
    for (const [result, text, bad] of [
      [{ ok: true, state: "updated", message: "Updated — restart to use it" }, "Updated — restart to use it", false],
      [{ ok: false, state: "failed", message: "Couldn't check: fatal: Could not resolve host: example.invalid" }, "Couldn't check: fatal: Could not resolve host: example.invalid", true],
      [{ ok: true, state: "blocked", message: `An update is waiting, but it can't be applied automatically: ${REASON}.` }, `An update is waiting, but it can't be applied automatically: ${REASON}.`, false],
    ]) {
      await page.evaluate((r) => { window.CAEZEN_SNAPSHOT.update_check = r; }, result);
      await page.click("[data-sset-update]");
      await page.waitForFunction((t) => document.querySelector(".supd").textContent === t, text);
      same(await page.$eval(".supd", (e) => e.classList.contains("serr")), bad, "error colour only for a failed check");
    }
  } },
  { name: "update: a can't-apply update shows its own banner with the reason and a Dismiss", async run({ page }) {
    await seed(page, { update: BLOCKED });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    same((await banner(page)).text, `An update for Caezen Home is waiting, but it can't be applied automatically: ${REASON}. Dismiss`, "text");
    same(await page.$$eval('#updbanner [data-upd="restart"]', (e) => e.length), 0, "no Restart: nothing was pulled");
    await page.click('#updbanner [data-upd="dismiss"]');
    ok((await banner(page)).hidden, "hidden after Dismiss");
    await page.evaluate(() => CZUpdate.refresh());
    ok((await banner(page)).hidden, "stays hidden for this session on the next poll");
  } },
  { name: "update: a re-point command sits on its own line in a code element with a Copy button", async run({ page }) {
    const cmd = "git fetch origin && git checkout main && git reset --hard origin/main";
    await seed(page, { update: { updated: false, from: "a", to: "a", blocked: true, reason: "this copy has the old history; re-point it by running this in the app folder", command: cmd } });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    same((await page.textContent("#updbanner [data-upd-blocked]")).trim(), "An update for Caezen Home is waiting, but it can't be applied automatically: this copy has the old history; re-point it by running this in the app folder:", "ends with a colon, not a stop");
    same((await page.textContent("#updbanner code[data-upd-cmd]")).trim(), cmd, "command in code");
    await page.evaluate(() => { window.__copied = null; Object.defineProperty(navigator, "clipboard", { value: { writeText: (t) => { window.__copied = t; return Promise.resolve(); } }, configurable: true }); });
    await page.click('#updbanner [data-upd="copy"]');
    same(await page.evaluate(() => window.__copied), cmd, "copied");
  } },
  { name: "update: a new reason after Dismiss shows the banner again, and a pulled update wins over it", async run({ page }) {
    await seed(page, { update: BLOCKED });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    await page.click('#updbanner [data-upd="dismiss"]');
    await page.evaluate(() => { window.CAEZEN_SNAPSHOT.update = { updated: false, blocked: true, reason: "there are local changes to the app's files", from: "a", to: "a" }; return CZUpdate.refresh(); });
    ok(/local changes to the app's files\./.test((await banner(page)).text), "a different reason is shown");
    await page.evaluate(() => { window.CAEZEN_SNAPSHOT.update = { updated: true, blocked: true, reason: "x", from: "a", to: "b" }; return CZUpdate.refresh(); });
    const b = await banner(page);
    ok(b.text.startsWith("Caezen Home was updated") && !b.text.includes("can't be applied"), "the restart banner takes over");
    await page.evaluate(() => { window.CAEZEN_SNAPSHOT.update = { updated: false, blocked: false, reason: "", from: "a", to: "a" }; return CZUpdate.refresh(); });
    ok((await banner(page)).hidden, "nothing waiting: no banner");
  } },
  { name: "update: a failed package install names them, shows the command apart with Copy, and Dismiss hides it", async run({ page }) {
    const cmd = 'uv pip install --python "C:\\sample\\venv\\Scripts\\python.exe" -r requirements.txt';
    const message = "Couldn't install sample-pkg (ERROR: no matching distribution); run this in the app folder";
    await seed(page, { update: { updated: false, from: "a", to: "a", blocked: false, reason: "", command: "", deps: { state: "failed", packages: ["sample-pkg"], message, command: cmd } } });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    same((await page.textContent("#updbanner [data-upd-deps]")).trim(), message + ":", "message ends with a colon before the command");
    same((await page.textContent("#updbanner code[data-upd-cmd]")).trim(), cmd, "command in code");
    same(await page.$$eval('#updbanner [data-upd="restart"]', (e) => e.length), 0, "no Restart for a failed install");
    await page.evaluate(() => { window.__copied = null; Object.defineProperty(navigator, "clipboard", { value: { writeText: (t) => { window.__copied = t; return Promise.resolve(); } }, configurable: true }); });
    await page.click('#updbanner [data-upd="copy"]');
    same(await page.evaluate(() => window.__copied), cmd, "copied");
    await page.click('#updbanner [data-upd="dismiss"]');
    ok((await banner(page)).hidden, "hidden after Dismiss");
  } },
  { name: "update: a package changed under the running app reuses the restart banner; a quiet install shows nothing", async run({ page }) {
    await seed(page, { update: { updated: false, from: "a", to: "a", blocked: false, reason: "", command: "", deps: { state: "restart", packages: ["sample-pkg"], message: "Restart Caezen Home to install sample-pkg 1.0", command: "", install_on_restart: true } } });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    same((await banner(page)).text, "Restart Caezen Home to install sample-pkg 1.0. Restart Later", "text with Restart and Later");
    await page.click('#updbanner [data-upd="later"]');
    ok((await banner(page)).hidden, "hidden after Later");
    await page.evaluate(() => { window.CAEZEN_SNAPSHOT.update.deps = { state: "installed", packages: ["sample-pkg"], message: "Installed sample-pkg", command: "" }; return CZUpdate.refresh(); });
    ok((await banner(page)).hidden, "installed is quiet");
  } },
  { name: "update: while packages are being installed there is no Restart, and it comes back when the install ends", async run({ page }) {
    await seed(page, { update: { updated: true, from: "a", to: "b", blocked: false, reason: "", command: "", deps: null, installing: true } });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    same((await banner(page)).text, "Installing new packages…", "text");
    same(await page.$$eval('#updbanner [data-upd="restart"]', (e) => e.length), 0, "no Restart while installing");
    await page.evaluate(() => { window.CAEZEN_SNAPSHOT.update.installing = false; return CZUpdate.refresh(); });
    same(await page.$$eval('#updbanner [data-upd="restart"]', (e) => e.length), 1, "Restart is back");
  } },
  { name: "update: a new release shows Update now, Later and What's new; Later hides it for that version only", async run({ page }) {
    const rel = (o) => ({ updated: false, from: "installed", to: "installed", blocked: false, reason: "", command: "", deps: null, installing: false,
      release: Object.assign({ version: "1.1.0", html_url: "https://github.com/Caezen/caezen-home/releases/tag/v1.1.0", state: "available", percent: 0, message: "" }, o) });
    await seed(page, { update: rel({}) });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    same((await banner(page)).text, "Caezen Home 1.1.0 is available Update now What's new Later", "available");
    await page.evaluate(() => { window.__opened = null; CZ.api.openUrl = async (u) => { window.__opened = u; return { ok: true }; }; });
    await page.click('#updbanner [data-upd="whatsnew"]');
    same(await page.evaluate(() => window.__opened), "https://github.com/Caezen/caezen-home/releases/tag/v1.1.0", "release page");
    await page.click('#updbanner [data-upd="later"]');
    ok((await banner(page)).hidden, "hidden after Later");
    await page.evaluate((u) => { window.CAEZEN_SNAPSHOT.update = u; return CZUpdate.refresh(); }, rel({}));
    ok((await banner(page)).hidden, "stays hidden for the same version");
    await page.evaluate((u) => { window.CAEZEN_SNAPSHOT.update = u; return CZUpdate.refresh(); }, rel({ version: "1.2.0" }));
    same((await banner(page)).text.slice(0, 31), "Caezen Home 1.2.0 is available ", "a newer version shows again");
  } },
  { name: "update: downloading shows the percentage with no buttons, and an error shows Try again and Download manually", async run({ page }) {
    const rel = (o) => ({ updated: false, from: "installed", to: "installed", blocked: false, reason: "", command: "", deps: null, installing: false,
      release: Object.assign({ version: "1.1.0", html_url: "https://github.com/Caezen/caezen-home/releases/tag/v1.1.0", state: "available", percent: 0, message: "" }, o) });
    await seed(page, { update: rel({ state: "downloading", percent: 42 }) });
    await page.reload();
    await page.waitForFunction(() => !document.getElementById("updbanner").hidden);
    same((await banner(page)).text, "Downloading Caezen Home 1.1.0… 42%", "progress");
    same(await page.$$eval("#updbanner button", (e) => e.length), 0, "no buttons while downloading");
    await page.evaluate((u) => { window.CAEZEN_SNAPSHOT.update = u; return CZUpdate.refresh(); }, rel({ state: "downloading", percent: 77 }));
    same((await banner(page)).text, "Downloading Caezen Home 1.1.0… 77%", "progress moves");
    await page.evaluate((u) => { window.CAEZEN_SNAPSHOT.update = u; return CZUpdate.refresh(); }, rel({ state: "error", message: "The download was interrupted." }));
    same((await banner(page)).text, "Couldn't update to Caezen Home 1.1.0. The download was interrupted. Try again Download manually Later", "error");
    await page.evaluate((u) => { window.CAEZEN_SNAPSHOT.update = u; return CZUpdate.refresh(); }, rel({ state: "starting", percent: 100 }));
    same((await banner(page)).text, "Installing Caezen Home 1.1.0… it will reopen by itself.", "starting");
  } },
  { name: "update: an installed copy's Settings says Check for new versions and shows the version and channel", async run({ page }) {
    await page.addInitScript(() => {
      const p = window.CAEZEN_SNAPSHOT.settings_page;
      p.about.version = "1.0.0"; p.about.mode = "installed"; p.about.channel = "stable";
      const row = p.sections.flatMap((s) => s.entries).find((e) => e.key === "auto_update");
      row.label = "Check for new versions"; row.help = "Looks for a new version of Caezen Home every 6 hours and shows a banner. Nothing is installed until you click Update now.";
    });
    await page.reload();
    await page.click("#gear");
    await page.waitForSelector("[data-sset-update]");
    same((await page.textContent('[data-setting-row="auto_update"] label')).trim(), "Check for new versions", "label");
    same((await page.textContent("[data-sset-update]")).trim(), "Check for updates now", "button");
    ok(await page.isEnabled('input[data-setting="auto_update"]'), "the switch works");
    same((await page.textContent('[data-about="version"]')).trim(), "Version 1.0.0 (stable channel)", "version and channel");
    await page.evaluate(() => { window.CAEZEN_SNAPSHOT.update_check = { ok: true, state: "uptodate", message: "You're up to date (1.0.0)" }; });
    await page.click("[data-sset-update]");
    await page.waitForFunction(() => document.querySelector(".supd").textContent === "You're up to date (1.0.0)");
  } },
];

module.exports = cases;

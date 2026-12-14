/* UI behaviour cases for the "Claude Code is missing" banner (ui/claudenote.js) and for installed mode on the Settings
   page. Same shape as cases.cjs: the preview stands in for the app, CAEZEN_SNAPSHOT.claude is what the data poll carries. */
const { ok, same } = require("./case-helpers.cjs");

const URL = "https://docs.claude.com/en/docs/claude-code/setup";
const MISSING = { found: false, message: "x", url: URL };
const seed = (page, change) => page.addInitScript((src) => { new Function("s", src)(window.CAEZEN_SNAPSHOT); }, change);
const banner = (page) => page.$eval("#claudebanner", (e) => ({ hidden: e.hidden, text: e.textContent.replace(/\s+/g, " ").trim() }));
const shown = (page) => page.waitForFunction(() => !document.getElementById("claudebanner").hidden);

const cases = [
  { name: "claude: no banner when Claude Code is found", async run({ page }) {
    await seed(page, `s.claude = { found: true, message: "", url: "${URL}" };`);
    await page.reload();
    await page.waitForSelector("#rail");
    await page.waitForTimeout(1300);
    ok((await banner(page)).hidden, "hidden");
  } },
  { name: "claude: a banner says Claude Code must be installed and signed in, with a link, and goes by itself once found", async run({ page }) {
    await seed(page, `s.claude = ${JSON.stringify(MISSING)};`);
    await page.reload();
    await shown(page);
    const text = (await banner(page)).text;
    ok(text.includes("Claude Code isn't installed yet") && text.includes("sign in"), "wording: " + text);
    await page.evaluate(() => { window.__opened = null; CZ.api.openUrl = async (u) => { window.__opened = u; return { ok: true }; }; });
    await page.click('#claudebanner [data-claudebar="get"]');
    same(await page.evaluate(() => window.__opened), URL, "opens the setup page");
    await page.evaluate(() => { CZ.getData().claude = { found: true, message: "", url: "" }; });
    await page.waitForFunction(() => document.getElementById("claudebanner").hidden, null, { timeout: 3000 });
  } },
  { name: "claude: Dismiss hides it until Claude Code is found and lost again", async run({ page }) {
    await seed(page, `s.claude = ${JSON.stringify(MISSING)};`);
    await page.reload();
    await shown(page);
    await page.click('#claudebanner [data-claudebar="dismiss"]');
    ok((await banner(page)).hidden, "hidden after Dismiss");
    await page.waitForTimeout(1300);
    ok((await banner(page)).hidden, "stays hidden while still missing");
    await page.evaluate(() => { CZ.getData().claude = { found: true, message: "", url: URL }; });
    await page.waitForTimeout(1300);
    await page.evaluate((u) => { CZ.getData().claude = { found: false, message: "x", url: u }; }, URL);
    await shown(page);
  } },
  { name: "installed: Settings shows the version and has no update check; the switch is off with the reason", async run({ page }) {
    const REASON = "This copy was installed with the installer, so new versions come as a new installer, not from GitHub.";
    await seed(page, `const p = s.settings_page; p.about.version = "1.0.0"; p.about.mode = "installed";
      for (const sec of p.sections) for (const e of sec.entries) if (e.key === "auto_update") Object.assign(e, { value: false, no_check: true, disabled_reason: ${JSON.stringify(REASON)} });`);
    await page.reload();
    await page.click("#gear");
    await page.waitForSelector('[data-setting-row="auto_update"]');
    same((await page.textContent('[data-about="version"]')).trim(), "Version 1.0.0", "version");
    ok(await page.isDisabled('input[data-setting="auto_update"]'), "switch disabled");
    ok(!(await page.isChecked('input[data-setting="auto_update"]')), "switch off");
    same((await page.textContent('[data-setting-row="auto_update"] .swhy')).trim(), REASON, "reason");
    same(await page.$$eval("[data-sset-update]", (e) => e.length), 0, "no Check for updates button");
  } },
];
module.exports = cases;

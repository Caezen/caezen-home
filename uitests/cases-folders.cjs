/* UI behaviour cases for projects whose folder is not on this computer yet (the quiet tag in the rail) and the
   "no Projects folder is set" banner (ui/foldernote.js): shown once, dismissible for good, gone by itself once a
   folder is chosen, and its button opens Settings at Projects & Git. Same shape as cases.cjs. */
const { ok, same } = require("./case-helpers.cjs");

const TIP = "Not on this computer yet — the folder is made when you start a chat";
const seed = (page, change) => page.addInitScript((src) => {
  const s = window.CAEZEN_SNAPSHOT;
  new Function("s", src)(s);
}, change);
const banner = (page) => page.$eval("#folderbanner", (e) => ({ hidden: e.hidden, text: e.textContent.replace(/\s+/g, " ").trim() }));
const visible = (page) => page.waitForFunction(() => !document.getElementById("folderbanner").hidden);

const cases = [
  { name: "folders: a project whose folder is missing here gets a quiet tag with a tooltip, in the rail and on its page", async run({ page }) {
    await seed(page, `s.projects.find((p) => p.key === "mid-site").folder_missing = true; s.projects.find((p) => p.key === "mid-site").folder_auto = true;`);
    await page.reload();
    await page.waitForSelector('#rail [data-view="mid-site"]');
    const tag = await page.$$eval('#rail [data-view="mid-site"] .folderoff', (e) => e.map((x) => ({ title: x.title, label: x.getAttribute("aria-label"), role: x.getAttribute("role") })));
    same(tag, [{ title: TIP, label: TIP, role: "img" }], "one tag with the tooltip");
    same(await page.$$eval('#rail [data-view="zeta-works"] .folderoff', (e) => e.length), 0, "no tag when the folder is here");
    await page.click('#rail [data-view="mid-site"]');
    same((await page.textContent("#main .folderoff")).trim(), "Not on this computer yet", "words on the project page");
  } },
  { name: "folders: a missing folder that will not be made automatically says it was not found", async run({ page }) {
    await seed(page, `s.projects.find((p) => p.key === "mid-site").folder_missing = true;`);
    await page.reload();
    await page.waitForSelector('#rail [data-view="mid-site"] .folderoff');
    same(await page.$eval('#rail [data-view="mid-site"] .folderoff', (e) => e.title), "Folder not found on this computer", "plain tooltip");
    await page.click('#rail [data-view="mid-site"]');
    same((await page.textContent("#main .folderoff")).trim(), "Folder not found", "words");
  } },
  { name: "folders: the tag uses theme colours, so it reads in light and dark", async run({ page }) {
    await seed(page, `s.projects.find((p) => p.key === "mid-site").folder_missing = true; s.projects.find((p) => p.key === "mid-site").folder_auto = true;`);
    await page.reload();
    await page.waitForSelector("#rail .folderoff");
    for (const theme of ["light", "dark"]) {
      await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
      const c = await page.$eval("#rail .folderoff", (e) => getComputedStyle(e).color);
      ok(/^rgb/.test(c) && c !== "rgba(0, 0, 0, 0)", `${theme}: a real colour, got ${c}`);
    }
    const css = await page.$eval("#rail .folderoff", (e) => e.outerHTML);
    ok(!/#[0-9a-f]{3,6}/i.test(css), "no hard-coded colour in the markup");
  } },
  { name: "folders: the banner shows when no Projects folder is set, and Dismiss keeps it away", async run({ page }) {
    await seed(page, `s.folder_known = false;`);
    await page.reload();
    await visible(page);
    same((await banner(page)).text, "No Projects folder is set, so folder suggestions and project sharing are off. Set Projects folder Dismiss", "text");
    await page.click('#folderbanner [data-folderbar="dismiss"]');
    ok((await banner(page)).hidden, "hidden after Dismiss");
    same(await page.evaluate(() => window.CAEZEN_SNAPSHOT.ui_state.folder_banner_off), true, "dismissal saved");
    await page.waitForTimeout(1300);
    ok((await banner(page)).hidden, "stays hidden");
  } },
  { name: "folders: a dismissed banner is not shown on the next start", async run({ page }) {
    await seed(page, `s.folder_known = false; s.ui_state = { folder_banner_off: true };`);
    await page.reload();
    await page.waitForSelector("#rail");
    await page.waitForTimeout(1300);
    ok((await banner(page)).hidden, "hidden");
  } },
  { name: "folders: the banner goes by itself once a folder is chosen, and never shows when one is set", async run({ page }) {
    await seed(page, `s.folder_known = false;`);
    await page.reload();
    await visible(page);
    await page.evaluate(() => { CZ.getData().folder_known = true; });
    await page.waitForFunction(() => document.getElementById("folderbanner").hidden, null, { timeout: 3000 });
    await page.evaluate(() => { CZ.getData().folder_known = true; });
    await page.waitForTimeout(1300);
    ok((await banner(page)).hidden, "still hidden with a folder set");
  } },
  { name: "folders: Set Projects folder opens Settings at Projects & Git, and the banner steps aside there", async run({ page }) {
    await seed(page, `s.folder_known = false;`);
    await page.reload();
    await visible(page);
    await page.click('#folderbanner [data-folderbar="set"]');
    await page.waitForSelector("#set-sec-projects-git");
    await page.waitForFunction(() => document.querySelector('[data-sset-nav="projects-git"]').getAttribute("aria-current") === "true");
    ok(await page.evaluate(() => { const r = document.getElementById("set-sec-projects-git").getBoundingClientRect(); return r.top < innerHeight; }), "the section is on screen");
    await page.waitForFunction(() => document.getElementById("folderbanner").hidden, null, { timeout: 3000 });
    await page.keyboard.press("Escape");
    await visible(page);
  } },
];

module.exports = cases;

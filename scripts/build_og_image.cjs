// Render scripts/og-image.html to assets/og-image.png (1200x630) with Playwright.
// Needs the Inter font installed locally. Run: node scripts/build_og_image.cjs
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.join(__dirname, 'og-image.html'));
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(__dirname, '..', 'assets', 'og-image.png') });
  await browser.close();
  console.log('wrote assets/og-image.png');
})();

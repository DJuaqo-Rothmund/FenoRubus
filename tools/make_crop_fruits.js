// Frutos dibujados de cada cultivo (selector del inicio): tools/crop_fruits.json → assets/crops_fruit/<id>.png
// Uso: node tools/make_crop_fruits.js   (con Playwright instalado)
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
const root = path.join(__dirname, '..'); const F = JSON.parse(fs.readFileSync(path.join(__dirname, 'crop_fruits.json'), 'utf8'));
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 256, height: 256 } });
  fs.mkdirSync(path.join(root, 'assets', 'crops_fruit'), { recursive: true });
  for (const [k, svg] of Object.entries(F)) {
    await p.setContent(`<html><body style="margin:0;background:transparent"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" width="256" height="256">${svg}</svg></body></html>`);
    await p.screenshot({ path: path.join(root, 'assets', 'crops_fruit', `${k}.png`), omitBackground: true });
  }
  await b.close();
})();

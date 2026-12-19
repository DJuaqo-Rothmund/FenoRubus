const { chromium } = require('playwright'); const fs=require('fs');
const [svgPath,out,h]=process.argv.slice(2);
(async()=>{const b=await chromium.launch();
const svg=fs.readFileSync(svgPath,'utf8'); const vb=svg.match(/viewBox="([^"]+)"/)[1].split(/\s+/).map(Number);
const H=+h, Wd=Math.round(H*vb[2]/vb[3]);
const p=await b.newPage({viewport:{width:Wd,height:H}});
await p.setContent(`<html><body style="margin:0;background:transparent">${svg.replace(/<svg /,`<svg width="${Wd}" height="${H}" `)}</body></html>`);
await p.screenshot({path:out,omitBackground:true});await b.close();})();

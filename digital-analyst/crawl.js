// Crawl every page in firstnaz.net's sitemaps and print an SEO/content table as JSON.
// Usage: node crawl.js > out.json   (Playwright is preinstalled in cloud sessions)
const { chromium } = require('playwright');
const SITE = 'https://www.firstnaz.net';
(async () => {
  const idx = await (await fetch(`${SITE}/sitemap-index.xml`)).text();
  const maps = [...idx.matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1]);
  const urls = [];
  for (const m of maps) urls.push(...[...(await (await fetch(m)).text()).matchAll(/<loc>([^<]+)<\/loc>/g)].map(x => x[1]));
  const b = await chromium.launch();
  const out = [];
  for (const u of urls) {
    const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
    const blocked = new Set(); p.on('requestfailed', r => blocked.add(new URL(r.url()).host));
    let status = 0; const t0 = Date.now();
    try { status = (await p.goto(u, { waitUntil: 'networkidle', timeout: 60000 })).status(); } catch (e) {}
    await p.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 100)); } });
    await p.waitForTimeout(1000);
    const d = await p.evaluate(() => {
      const m = n => document.querySelector(`meta[name="${n}"],meta[property="${n}"]`)?.content || null;
      const body = document.body.innerText, a = body.indexOf('PLAN A VISIT'), z = body.indexOf('Email\nchurchoffice');
      const imgs = [...document.images];
      return {
        title: document.title, desc: m('description'), ogImage: m('og:image'), canonical: document.querySelector('link[rel=canonical]')?.href || null,
        h1: [...document.querySelectorAll('h1')].map(h => h.innerText.trim()),
        schema: [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => { try { return [].concat(JSON.parse(s.textContent)).map(x => x['@type']).join(',') } catch (e) { return 'invalid' } }),
        imgs: imgs.length, imgNoAlt: imgs.filter(i => !i.alt?.trim()).length,
        links: [...new Set([...document.querySelectorAll('a[href]')].map(a => a.href))],
        text: body.slice(a > 0 ? a + 12 : 0, z > 0 ? z : undefined).trim()
      };
    });
    d.words = d.text.split(/\s+/).filter(Boolean).length;
    out.push({ url: u, status, ms: Date.now() - t0, blocked: [...blocked], ...d });
    console.error(status, u);
    await p.close();
  }
  console.log(JSON.stringify(out, null, 1));
  await b.close();
})();

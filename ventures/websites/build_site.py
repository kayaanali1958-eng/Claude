#!/usr/bin/env python3
"""Build a one-page local-business website from a JSON config.

Usage: python3 build_site.py business.json --out site/
Produces site/index.html (self-contained, mobile-first, no external scripts),
ready for free hosting on Netlify, Cloudflare Pages or GitHub Pages.

Rules baked in: no invented reviews, ratings, awards or license numbers.
Only put facts in the config that the business confirmed or that are on its public listing.
"""
import argparse, html, json, os

E = html.escape

CSS = """
:root{--brand:%(brand)s;--brand-ink:%(brand_ink)s;--ink:#1d232b;--muted:#5b6672;--bg:#fff;--soft:#f4f6f8;--line:#e3e7eb}
@media (prefers-color-scheme:dark){:root{--ink:#eef1f4;--muted:#a9b3bd;--bg:#12161b;--soft:#1a2027;--line:#2a323b}}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font:17px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--bg)}
a{color:inherit}.wrap{max-width:1080px;margin:0 auto;padding:0 20px}
header{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 92%%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
header .wrap{display:flex;align-items:center;justify-content:space-between;height:64px;gap:12px}
.logo{font-weight:800;font-size:19px;text-decoration:none;letter-spacing:-.01em}
nav a{margin-left:20px;text-decoration:none;color:var(--muted);font-size:15px}nav a:hover{color:var(--ink)}
.btn{display:inline-block;background:var(--brand);color:var(--brand-ink);padding:13px 22px;border-radius:10px;font-weight:700;text-decoration:none;white-space:nowrap}
.btn.ghost{background:transparent;color:var(--ink);border:1.5px solid var(--line)}
.hero{padding:72px 0 56px;background:linear-gradient(180deg,var(--soft),var(--bg))}
.hero h1{font-size:clamp(32px,5vw,52px);line-height:1.1;margin:0 0 16px;letter-spacing:-.02em;max-width:16ch}
.hero p{font-size:19px;color:var(--muted);max-width:56ch;margin:0 0 28px}
.cta{display:flex;gap:12px;flex-wrap:wrap}
.facts{display:flex;gap:28px;flex-wrap:wrap;margin-top:32px;color:var(--muted);font-size:15px}.facts b{color:var(--ink)}
section{padding:64px 0}section h2{font-size:30px;margin:0 0 8px;letter-spacing:-.01em}.lead{color:var(--muted);margin:0 0 32px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px}
.card{border:1px solid var(--line);border-radius:14px;padding:22px;background:var(--bg)}
.card h3{margin:0 0 6px;font-size:18px}.card p{margin:0;color:var(--muted);font-size:15px}
.price{margin-top:10px;font-weight:700;color:var(--ink)}
.alt{background:var(--soft)}
.two{display:grid;grid-template-columns:1.2fr 1fr;gap:40px;align-items:start}
table{border-collapse:collapse;width:100%%}td{padding:8px 0;border-bottom:1px solid var(--line)}td:last-child{text-align:right;color:var(--muted)}
.areas{display:flex;flex-wrap:wrap;gap:8px}.areas span{border:1px solid var(--line);border-radius:99px;padding:6px 12px;font-size:14px}
footer{padding:32px 0 96px;color:var(--muted);font-size:14px;border-top:1px solid var(--line)}
.callbar{display:none}
@media (max-width:760px){nav{display:none}header .btn{display:none}.two{grid-template-columns:1fr}.hero{padding:48px 0 40px}
.callbar{display:flex;position:fixed;bottom:0;left:0;right:0;gap:8px;padding:10px 12px;background:var(--bg);border-top:1px solid var(--line);z-index:9}
.callbar a{flex:1;text-align:center}}
"""


def build(c):
    name, phone = c["name"], c.get("phone", "")
    tel = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    addr = c.get("address", "")
    maps = "https://www.google.com/maps/search/?api=1&query=" + "+".join((name + " " + addr).split())
    services = "".join(
        f'<div class="card"><h3>{E(s["name"])}</h3><p>{E(s.get("desc",""))}</p>'
        + (f'<div class="price">{E(s["price"])}</div>' if s.get("price") else "") + "</div>"
        for s in c.get("services", []))
    hours = "".join(f"<tr><td>{E(d)}</td><td>{E(h)}</td></tr>" for d, h in c.get("hours", {}).items())
    areas = "".join(f"<span>{E(a)}</span>" for a in c.get("areas", []))
    facts = "".join(f"<div><b>{E(k)}</b> {E(v)}</div>" for k, v in c.get("facts", {}).items())
    schema = {"@context": "https://schema.org", "@type": c.get("schema_type", "LocalBusiness"), "name": name,
              "telephone": phone, "address": addr, "areaServed": c.get("areas", []), "url": c.get("url", "")}
    css = CSS % {"brand": c.get("brand", "#1f6feb"), "brand_ink": c.get("brand_ink", "#ffffff")}
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(name)} | {E(c.get('tagline_short', c.get('trade','')))} in {E(c.get('city',''))}</title>
<meta name="description" content="{E(c.get('meta', c.get('subhead','')))}">
<script type="application/ld+json">{json.dumps(schema)}</script>
<style>{css}</style></head><body>
<header><div class="wrap"><a class="logo" href="#">{E(name)}</a>
<nav><a href="#services">Services</a><a href="#about">About</a><a href="#contact">Contact</a></nav>
{f'<a class="btn" href="tel:{tel}">Call {E(phone)}</a>' if tel else ''}</div></header>
<main>
<div class="hero"><div class="wrap"><h1>{E(c['headline'])}</h1><p>{E(c.get('subhead',''))}</p>
<div class="cta">{f'<a class="btn" href="tel:{tel}">Call now</a>' if tel else ''}<a class="btn ghost" href="#services">See services</a></div>
{f'<div class="facts">{facts}</div>' if facts else ''}</div></div>
<section id="services"><div class="wrap"><h2>Services</h2><p class="lead">{E(c.get('services_lead',''))}</p><div class="grid">{services}</div></div></section>
<section id="about" class="alt"><div class="wrap two"><div><h2>About {E(name)}</h2><p>{E(c.get('about',''))}</p>
{f'<h3>Areas we serve</h3><div class="areas">{areas}</div>' if areas else ''}</div>
{f'<div class="card"><h3>Hours</h3><table>{hours}</table></div>' if hours else ''}</div></section>
<section id="contact"><div class="wrap two"><div><h2>Get in touch</h2><p class="lead">{E(c.get('contact_lead','Call or stop by.'))}</p>
<div class="cta">{f'<a class="btn" href="tel:{tel}">Call {E(phone)}</a>' if tel else ''}{f'<a class="btn ghost" href="mailto:{E(c["email"])}">Email us</a>' if c.get('email') else ''}</div></div>
<div class="card"><h3>Find us</h3><p>{E(addr)}</p><p style="margin-top:10px"><a href="{E(maps)}" target="_blank" rel="noopener">Open in Google Maps</a></p></div></div></section>
</main>
<footer><div class="wrap">&copy; {E(name)} · {E(addr)}</div></footer>
{f'<div class="callbar"><a class="btn" href="tel:{tel}">Call</a><a class="btn ghost" href="{E(maps)}">Directions</a></div>' if tel else ''}
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--out", default="site")
    a = ap.parse_args()
    c = json.load(open(a.config))
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "index.html"), "w").write(build(c))
    print(os.path.join(a.out, "index.html"))


if __name__ == "__main__":
    main()

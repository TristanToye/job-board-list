#!/usr/bin/env python3
"""Build the static site into docs/ from data/*.csv. Usage: python3 scripts/build_site.py"""
import urllib.parse, csv, html, json, pathlib, re, shutil, datetime, collections

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
BASE = CFG["base_url"].rstrip("/")
NAME = CFG["site_name"]
TODAY = datetime.date.today().isoformat()

COUNTRIES = {"US":"United States","CA":"Canada","UK":"United Kingdom","DE":"Germany","FR":"France","ES":"Spain","UA":"Ukraine",
 "IT":"Italy","NL":"Netherlands","PL":"Poland","GR":"Greece","SE":"Sweden","NO":"Norway","DK":"Denmark","CH":"Switzerland",
 "RU":"Russia","AU":"Australia","MY":"Malaysia","HK":"Hong Kong","IN":"India","CN":"China","JP":"Japan","KR":"South Korea",
 "PH":"Philippines","AE":"United Arab Emirates","NG":"Nigeria","KE":"Kenya","ZA":"South Africa","CO":"Colombia","MX":"Mexico",
 "AR":"Argentina","BR":"Brazil","Global":"Global (no single HQ)"}
LANGS = {}; NATIVE = {}  # filled from data/languages.csv once load() is defined
def lang(c): return LANGS.get(c, c.upper())
def langs_of(b):
    out = []
    for c in [b["primary_language"]] + split(b["languages_supported"]):
        if c and c not in out: out.append(c)
    return out
API_LABEL = {"on-request":"API key on request","public-open":"Open API (no key)","public-key":"Self-serve API key","partner-only":"Partner-only API",
 "deprecated":"Deprecated API","none-known":"No known API","unknown":"API status unknown"}
API_BLURB = {
 "public-open":"Boards that publish jobs through an open API, feed or open data set that needs no approval.",
 "public-key":"Boards with a documented API you can use after a self-serve signup or key request.",
 "on-request":"Boards where an API key or XML feed is issued after a request form or review, without a full partner agreement.",
 "partner-only":"Boards where programmatic access, posting or feeds require an approved partner or commercial agreement.",
 "deprecated":"Boards whose earlier public API has been retired.",
 "none-known":"Boards with no publicly documented API that we could identify. Access is typically by crawling or by employer feed.",
 "unknown":"Boards where API availability has not yet been researched."}

TYPE_NOUN = {"job-data": "job data provider", "multiposting": "job multiposting and distribution service", "programmatic-distribution": "programmatic job advertising platform", "feed-aggregator": "job feed management service", "board": "job board", "niche-board": "niche job board", "aggregator": "job aggregator", "ats": "applicant tracking system", "lmi": "labour market information source", "hr-tech": "HR technology vendor",
    "career-services": "career services provider", "freelance-platform": "freelance marketplace", "employer-reviews": "employer review site", "staffing": "staffing agency",
    "recruiting-services": "recruiting firm", "outplacement": "outplacement firm", "government": "government job site", "directory": "directory of job sites", "community": "job community"}
def tdesc(b): return TYPE_NOUN.get(b["type"], b["type"].replace("+", " and ").replace("-", " "))
def type_label(b): t = tdesc(b); return t[:1].upper() + t[1:] if not t.startswith("HR") else t
def article(w): return "an" if w[:1].lower() in "aeiou" or w.startswith("HR") else "a"
def e(s): return html.escape(str(s), quote=True)
def slug(s): return re.sub(r"[^a-z0-9]+","-",s.lower()).strip("-")
def load(n):
    with open(ROOT/"data"/n, newline="", encoding="utf-8") as f: return list(csv.DictReader(f))
def split(s): return [x.strip() for x in (s or "").split(";") if x.strip()]
def country(c): return COUNTRIES.get(c, c)

boards = load("job_boards.csv"); ats = [b for b in boards if b["type"] == "ats"]
for _l in load("languages.csv"): LANGS[_l["code"]] = _l["name"]; NATIVE[_l["code"]] = _l["native"]
for _c in load("countries.csv"): COUNTRIES.setdefault(_c["code"], _c["name"])
for _k, _v in {"BG": "Bulgaria", "BH": "Bahrain", "BO": "Bolivia", "CR": "Costa Rica", "EC": "Ecuador", "EE": "Estonia", "JO": "Jordan", "KW": "Kuwait", "LB": "Lebanon", "OM": "Oman", "PK": "Pakistan", "PR": "Puerto Rico", "QA": "Qatar", "SI": "Slovenia", "SK": "Slovakia", "UY": "Uruguay", "ZZ": "Worldwide",
               "BD": "Bangladesh", "BY": "Belarus", "GH": "Ghana", "KZ": "Kazakhstan", "LT": "Lithuania", "LV": "Latvia", "ME": "Montenegro", "MM": "Myanmar", "MO": "Macao", "TZ": "Tanzania", "UG": "Uganda", "UZ": "Uzbekistan", "ZM": "Zambia", "EU": "European Union"}.items():
    COUNTRIES.setdefault(_k, _v)
OLD_COUNTRY_CODES = ["bg", "bh", "bo", "cr", "ec", "ee", "jo", "kw", "lb", "om", "pk", "pr", "qa", "si", "sk", "uy", "zz"]  # earlier pages were named by bare code
RANK = {r["board_id"]: r for r in load("rank.csv")} if (ROOT/"data"/"rank.csv").exists() else {}
SCALE = collections.defaultdict(list)
if (ROOT/"data"/"scale.csv").exists():
    for _s in load("scale.csv"): SCALE[_s["board_id"]].append(_s)
RANK_DATE = max((r["list_date"] for r in RANK.values()), default="")
TIERS = [(1000, "Major"), (10000, "Large"), (100000, "Established"), (1000000, "Small")]
def prom(b):
    """Prominence from web link popularity (Majestic Million). Only boards that own their whole domain get a tier."""
    r = RANK.get(b["id"])
    if not r or not r["global_rank"]: return {"group": 3, "g": 0, "label": "Not in top 1M", "tier": "", "scope": r["scope"] if r else ""}
    g = int(r["global_rank"]); scope = r["scope"]
    if scope == "domain": return {"group": 0, "g": g, "label": next(t for lim, t in TIERS if g <= lim), "tier": next(t for lim, t in TIERS if g <= lim), "scope": scope}
    if scope == "mixed": return {"group": 1, "g": g, "label": "Site-wide", "tier": "", "scope": scope}
    return {"group": 2, "g": g, "label": "Not comparable", "tier": "", "scope": scope}
def skey(b): p = prom(b); return p["group"] * 10**9 + (p["g"] if p["group"] < 2 else 0)
TAX = {r["tag"]: r for r in load("taxonomy.csv")} if (ROOT/"data"/"taxonomy.csv").exists() else {}
TAGS_BY = collections.defaultdict(list)
if (ROOT/"data"/"tags.csv").exists():
    for _t in load("tags.csv"): TAGS_BY[(_t["kind"], _t["entry_id"])].append(_t["tag"])
FACETS = [("function", "What it is"), ("focus", "Who and what it is for"), ("model", "How it makes money"), ("integration", "How open it is"), ("segment", "Customer segment"), ("operator", "Who runs it")]
def tags_of(kind, i, facet=None): return [t for t in TAGS_BY.get((kind, i), []) if t in TAX and (facet is None or TAX[t]["facet"] == facet)]
REL = load("relationships.csv") if (ROOT/"data"/"relationships.csv").exists() else []
CONN = collections.defaultdict(lambda: {"sends": {}, "receives": {}, "integrates": {}})
for _r in REL:
    if _r["relation"] == "sends-jobs-to":
        if _r["from_id"]: CONN[_r["from_id"]]["sends"].setdefault(_r["to_id"] or _r["to_name"], _r)
        if _r["to_id"]: CONN[_r["to_id"]]["receives"].setdefault(_r["from_id"] or _r["from_name"], _r)
    else:
        if _r["from_id"]: CONN[_r["from_id"]]["integrates"].setdefault(_r["to_id"] or _r["to_name"], _r)
        if _r["to_id"]: CONN[_r["to_id"]]["integrates"].setdefault(_r["from_id"] or _r["from_name"], _r)
REVIEWS = {r["board_id"]: r for r in load("reviews.csv")} if (ROOT/"data"/"reviews.csv").exists() else {}
REVIEW_FIELD = {"hq_country":"headquarters","founded":"founding year","parent":"owner","languages":"languages","business_model":"pricing and business model","api_status":"API access","partner_program":"partner program","ingest_methods":"how jobs get in","pricing":"pricing"}
def review_text(b):
    rv = REVIEWS.get(b["id"])
    if not rv: return ""
    nf = ", ".join(REVIEW_FIELD.get(x, x) for x in rv["fields_not_found"].split(";") if x)
    t = {"verified": "Checked against the board's own site.", "partially-verified": "Some facts checked against the board's own site." + (f" Not stated there: {nf}." if nf else ""),
         "not-stated": "The board's own pages were read, but they do not state" + (f": {nf}." if nf else " the missing facts."), "blocked": "Could not verify: the site blocks automated access, so these facts remain as recorded.",
         "unreachable": "Could not verify: the site could not be reached.", "closed": "The site appears to have closed or been replaced."}[rv["outcome"]]
    return f'Reviewed {rv["reviewed"]}. {t}' + (f' {rv["note"]}' if rv["note"] and rv["outcome"] in ("blocked", "unreachable", "closed") else "")
LIFE = load("lifecycle.csv") if (ROOT/"data"/"lifecycle.csv").exists() else []
LIFE_BY = {r["board_id"]: r for r in LIFE if r["board_id"]}
LIFE_VERB = {"closed": "Closed", "acquired": "Acquired", "merged": "Merged", "rebranded": "Rebranded"}
def life_text(r):
    s = r["status"]; y = f' in {r["year"]}' if r["year"] else ""
    succ = f' {"by" if s == "acquired" else "with"} {r["successor_name"]}' if r["successor_name"] and s in ("acquired", "merged") else (f' as {r["successor_name"]}' if r["successor_name"] and s == "rebranded" else "")
    return {"closed": f'Closed{y}', "acquired": f'Acquired{succ}{y}', "merged": f'Merged{succ}{y}', "rebranded": f'Rebranded{succ}{y}'}[s]
_ic = collections.Counter()
for _r in REL:
    for _x in (_r["from_id"], _r["to_id"]):
        if _x: _ic[_x] += 1
INTEG_IDS = {k for k, v in _ic.items() if v >= 5 or (v >= 3 and k in {b["id"] for b in boards if b["type"] == "ats"})}
GUIDE = load("guide_facts.csv") if (ROOT/"data"/"guide_facts.csv").exists() else []
API_DET = collections.defaultdict(dict)
for _d in (load("api_details.csv") if (ROOT/"data"/"api_details.csv").exists() else []): API_DET[_d["board_id"]][_d["field"]] = _d
API_DET_LABEL = {"feed": "Public job feed", "access": "How to get access", "auth": "Authentication", "formats": "Data formats", "scope": "What it covers", "limits": "Rate limits", "cost": "Cost", "approval": "Approval", "sandbox": "Test environment"}
API_DET_ORDER = ["feed", "access", "approval", "auth", "formats", "scope", "limits", "cost", "sandbox"]
def api_det_block(b, r):
    d = API_DET.get(b["id"])
    if not d: return ""
    rows_ = "".join(f'<dt>{e(API_DET_LABEL[k])}</dt><dd>{e(d[k]["value"])} <a class="muted small" href="{e(d[k]["source_url"])}" rel="noopener nofollow" target="_blank">source</a></dd>' for k in API_DET_ORDER if k in d)
    return f'<h2>How API access works</h2><dl class="facts">{rows_}</dl><p class="muted small">These lines describe the API as the platform documents it. The access level above is about how openly its job data can be read. Each line is taken from the platform\'s own documentation or site, checked {e(max(x["accessed"] for x in d.values()))}. <a href="{r}api/">All API access levels explained</a>.</p>'
OWNERS = {r["id"]: r for r in load("owners.csv")} if (ROOT/"data"/"owners.csv").exists() else {}
HOLD = load("ownership.csv") if (ROOT/"data"/"ownership.csv").exists() else []
OWNER_FACTS = collections.defaultdict(dict)
if (ROOT/"data"/"owner_facts.csv").exists():
    for _f in load("owner_facts.csv"): OWNER_FACTS[_f["owner_id"]].setdefault(_f["fact"], _f)
HOLD_BY_BOARD = collections.defaultdict(list)
for _h in HOLD:
    if _h["board_id"] and _h["relation"] != "former": HOLD_BY_BOARD[_h["board_id"]].append(_h)
def norm_owner(n):
    x = re.sub(r"\b(the|co|ltd|inc|corp|corporation|company|limited|plc|nv|ag|se|group|holdings?)\b\.?", " ", n.lower().replace(".", " ").replace(",", " "))
    return re.sub(r"[^a-z0-9]+", " ", x).strip()
ALIAS_MAP = {}
for _oid, _o in OWNERS.items():
    for _n in [_o["name"]] + split(_o.get("aliases", "")): ALIAS_MAP[norm_owner(_n)] = _oid
_pc = collections.Counter(norm_owner(b["parent"]) for b in boards if b["parent"])
EXCLUDED = {norm_owner(r["parent"]) for r in load("owner_exclusions.csv")} if (ROOT/"data"/"owner_exclusions.csv").exists() else set()
PARENT_OWNER = {}
STUB_IDS = {}
for _b in boards:
    if not _b["parent"]: continue
    _k = norm_owner(_b["parent"])
    if _k in ALIAS_MAP: PARENT_OWNER[_b["id"]] = ALIAS_MAP[_k]
    elif _k and _k not in EXCLUDED:  # every parent gets a page, except individuals and families
        _sid = STUB_IDS.setdefault(_k, slug(_b["parent"]) or "parent"); PARENT_OWNER[_b["id"]] = _sid
        OWNERS.setdefault(_sid, {"id": _sid, "name": _b["parent"], "url": "", "country": "", "aliases": "", "stub": True})
REL_LABEL = {"group-company":"Group company (listed by the owner, ownership terms not stated)","subsidiary":"Subsidiary","brand":"Brand","majority-stake":"Majority stake","minority-stake":"Minority stake","joint-venture":"Joint venture","former":"Formerly owned"}
CAT_LABEL = {"job-board":"Other job boards (not yet in the directory)","aggregator":"Other job aggregators (not yet in the directory)","staffing":"Staffing and recruitment agencies","hr-tech":"HR and recruiting technology",
             "hr-services":"HR services","data-research":"Data and research","other-hr":"Other HR businesses"}
def hold_phrase(h): return REL_LABEL[h["relation"]] + (f", {h['stake']}%" if h["stake"] else "") + (f", since {h['since']}" if h["since"] else "")
SOURCES = collections.defaultdict(list)
for _s in load("sources.csv"): SOURCES[_s["board_id"]].append(_s)
FIELD_LABEL = {"existence":"Existence and description","api_status":"API access","partner_program":"Partner program","ingest_methods":"How jobs get in",
 "business_model":"Business model and pricing","parent":"Ownership","languages":"Languages","terms":"Terms of use","relationship":"Relationships","owner_listing":"Listed by its owner","listed_by":"Listed by a third-party directory","note":"Note"}
LOGO_MANIFEST = json.loads((ROOT / "data" / "logos.json").read_text()) if (ROOT / "data" / "logos.json").exists() else {}
def logo_info(b):
    m = LOGO_MANIFEST.get(b["id"]) or {}
    return m if m.get("file") else None
def icon(b, r, px=24):
    """Self-hosted site icon, or a letter tile when none was found."""
    m = logo_info(b)
    if m:
        px = min(px, m["size"])
        return f'<img class="ico" src="{r}assets/logos/{e(m["file"])}" width="{px}" height="{px}" alt="" loading="lazy" decoding="async">'
    hue = sum(map(ord, b["id"])) * 37 % 360
    return f'<span class="ico tile" style="--h:{hue}" aria-hidden="true">{e(b["name"][:1].upper())}</span>'
if OUT.exists(): shutil.rmtree(OUT)  # start clean so renamed or removed pages are not left behind
OUT.mkdir(parents=True, exist_ok=True)
pages = []  # (path, lastmod)

MARK = '<svg viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="15" fill="#c9431f"/><path d="M9 21.5c3-6.5 7-9.5 14-10" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><circle cx="23.5" cy="11.2" r="3" fill="#ffd978"/><path d="M9 21.5l4.5-.5" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/></svg>'
NAV_GROUPS = [
    ("Explore", [("Directory", "", "Every entry"), ("Regions", "regions/", "Where boards are based"), ("Countries", "countries/", "By country"), ("Languages", "languages/", "By language"), ("Types", "tags/", "Boards, ATS, staffing and more")]),
    ("Connect", [("APIs", "api/", "Who has one"), ("Integrations", "integrations/", "What plugs into what"), ("ATS systems", "ats/", "Hiring platforms and their feeds"), ("Job distribution", "distribution/", "Multiposting platforms")]),
    ("Understand", [("Ecosystem", "ecosystem/", "How jobs flow to candidates"), ("Graph", "graph/", "Explore every link visually"), ("Owners", "owners/", "Who owns what"), ("Rankings", "rankings/", "By web reach"), ("Timeline", "timeline/", "Deals and launches"), ("Closed", "closed/", "Closed, acquired and merged")]),
]
FOOT_GROUPS = NAV_GROUPS + [("About", [("About and method", "about/", ""), ("Research log", "changelog/", ""), ("Job data APIs", "job-data-apis/", ""), ("Downloads (CSV)", "downloads/job_boards.csv", ""), ("For AI systems", "llms.txt", "")])]
def _cur(path, canonical):
    return ' aria-current="page"' if (("/" + path) == canonical if path == "" else canonical.startswith("/" + path)) else ""
THEME_HEAD = "<script>try{var t=localStorage.getItem('theme');if(t==='light'||t==='dark')document.documentElement.dataset.theme=t}catch(e){}document.documentElement.dataset.eff=document.documentElement.dataset.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')</script>"
THEME_BTN = '<button type="button" class="theme-toggle" id="theme-toggle" aria-label="Switch to dark theme"><svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/></svg><svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M12 2.5v2.6M12 18.9v2.6M2.5 12h2.6M18.9 12h2.6M5.3 5.3l1.9 1.9M16.8 16.8l1.9 1.9M5.3 18.7l1.9-1.9M16.8 7.2l1.9-1.9" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg></button>'
SCRIPT_THEME = "<script>(function(){var b=document.getElementById('theme-toggle'),h=document.documentElement;function sync(){var d=h.dataset.eff==='dark';b.setAttribute('aria-label',d?'Switch to light theme':'Switch to dark theme')}sync();b.addEventListener('click',function(){var n=h.dataset.eff==='dark'?'light':'dark';h.dataset.theme=n;h.dataset.eff=n;try{localStorage.setItem('theme',n)}catch(e){}sync()})})()</script>"
SCRIPT_MENU = "<script>document.addEventListener('click',function(x){document.querySelectorAll('.top nav details[open]').forEach(function(d){if(!d.contains(x.target))d.open=false})});document.addEventListener('keydown',function(x){if(x.key==='Escape')document.querySelectorAll('.top nav details[open]').forEach(function(d){d.open=false})})</script>"
def layout(path_depth, title, desc, body, canonical, jsonld=None, extra_head="", noindex=False, md=False, wide=False):
    r = "../" * path_depth
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    nav = "".join(f'<details><summary>{g}</summary><div class="menu">' + "".join(f'<a href="{r}{pth}"{_cur(pth, canonical)}>{l}<small>{h}</small></a>' for l, pth, h in items) + "</div></details>" for g, items in NAV_GROUPS) + f'<a href="{r}about/"{_cur("about/", canonical)}>About</a>' + THEME_BTN
    sitemap = "".join(f'<div><h2>{g}</h2><ul>' + "".join(f'<li><a href="{r}{pth}">{l}</a></li>' for l, pth, h in items) + "</ul></div>" for g, items in FOOT_GROUPS)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-E0GLWE1JFP"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());

  gtag('config', 'G-E0GLWE1JFP');
</script>
<meta name="viewport" content="width=device-width, initial-scale=1">
{THEME_HEAD}
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(BASE + canonical)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{e(NAME)}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(BASE + canonical)}">
<meta name="twitter:card" content="summary_large_image">
<meta property="og:image" content="{e(BASE)}/assets/og.png">
<link rel="alternate" type="application/atom+xml" title="{e(NAME)} research log" href="{r}feed.xml">{'<meta name="robots" content="noindex,follow">' if noindex else ""}{'<link rel="alternate" type="text/markdown" href="index.md">' if md else ""}
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Ccircle cx='16' cy='16' r='15' fill='%23c9431f'/%3E%3Cpath d='M9 21.5c3-6.5 7-9.5 14-10' fill='none' stroke='white' stroke-width='2.6' stroke-linecap='round'/%3E%3Ccircle cx='23.5' cy='11.2' r='3' fill='%23ffd978'/%3E%3C/svg%3E">
<meta name="theme-color" content="#fbf6ee"><link rel="preload" href="{r}assets/fonts/Fraunces-600.ttf" as="font" type="font/ttf" crossorigin><link rel="stylesheet" href="{r}assets/style.css">{extra_head}{ld}</head>
<body><header class="top"><div class="wrap bar"><a class="brand" href="{r}">{MARK}{e(NAME)}</a><nav aria-label="Main">{nav}</nav></div></header>
<main{'' if wide else ' class="wrap"'}>{body}</main>
<footer class="site"><div class="wrap"><div class="sitemap">{sitemap}</div></div><div class="wrap foot"><p>{e(NAME)} is an open dataset. Download: <a href="{r}downloads/job_boards.csv">boards CSV</a>,
<a href="{r}downloads/job_boards.json">boards JSON</a>, <a href="{r}data/boards.json">JSON data API</a>, <a href="{r}changelog/">changelog</a> and <a href="{r}feed.xml">feed</a>.
Data is a work in progress and may be wrong: see <a href="{r}about/">methodology</a>. Web rank data: <a href="https://majestic.com/reports/majestic-million" rel="noopener nofollow">Majestic Million</a>, CC BY 3.0. Last built {TODAY}.</p></div></footer>
{SCRIPT_MENU}{SCRIPT_THEME}</body></html>"""

MD_PAGES = []  # (kind, path, markdown) for pages that have a Markdown twin, used for llms-full.txt
def write(rel, content, lastmod=True, indexed=True, mod=None, md=None, kind=""):
    p = OUT / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content, encoding="utf-8")
    if lastmod and indexed and rel.endswith("index.html"):
        pages.append(("/" + rel[:-len("index.html")], mod or TODAY))
    if md is not None and indexed and rel.endswith("index.html"):
        p.with_name("index.md").write_text(md, encoding="utf-8"); MD_PAGES.append((kind, "/" + rel[:-len("index.html")], md))

INFO_FIELDS = ["hq_country", "founded", "parent", "business_model", "api_docs_url", "partner_url", "ingest_methods", "primary_language"]
def facts(b):
    return sum(1 for k in INFO_FIELDS if b.get(k)) + (b["api_status"] not in ("", "unknown")) + (b["partner_program"] in ("yes", "n/a"))
def indexable(b):
    """Only boards with cited, substantive facts get an indexable page. Thin pages stay out of the sitemap and are marked noindex."""
    return b["confidence"] in ("partially-verified", "secondary-sourced") and facts(b) >= 3
def most_prominent(v):
    top = [b for b in sorted(v, key=skey) if prom(b)["group"] == 0][:4]
    return f'<p>Most prominent by web link popularity: {", ".join(e(b["name"]) for b in top)}.</p>' if top else ""
def itemlist(v, depth):
    r = "../" * depth
    return {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": b["name"], "url": f'{BASE}/boards/{b["id"]}/'} for i, b in enumerate(sorted(v, key=lambda b: -facts(b))[:50], 1)]}
def conf_badge(c):
    if c == "seed-unverified": return '<span class="badge warn" title="No facts on this page have been checked against a primary source yet">Unverified</span>'
    if c == "secondary-sourced": return '<span class="badge" title="Facts come from a secondary source such as Wikipedia, not the board itself">Secondary source</span>'
    if c == "listed-only": return '<span class="badge" title="Only confirmed as listed by another party, such as a directory, a partner list or its owner. Nothing else has been checked">Listed only</span>'
    return '<span class="badge ok" title="Some facts are checked. See the sources list on this page">Partly verified</span>'
def api_badge(s): return f'<span class="badge api-{e(s)}">{e(API_LABEL.get(s,s))}</span>'
def chips(vals): return "".join(f'<span class="chip">{e(v)}</span>' for v in vals) or '<span class="muted">Not recorded</span>'
def link(u, t=None): return f'<a href="{e(u)}" rel="noopener nofollow" target="_blank">{e(t or u)}</a>' if u else '<span class="muted">Not recorded</span>'

def _trim(s, n):
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:") + "..."
_API_PHRASE = {"public-open": "open API", "public-key": "self-serve API", "on-request": "API on request", "partner-only": "partner-only API"}
def the_country(c):
    n = country(c)
    return "the " + n if n.startswith(("United ", "Netherlands", "Philippines", "Czech Republic", "Dominican", "Bahamas")) else n
def board_title(b):
    """Title built from the entry's own facts, so it says what the page answers: what it is, where, and how open it is."""
    what = tdesc(b) + (f' in {the_country(b["hq_country"])}' if b["hq_country"] and b["hq_country"] not in ("ZZ", "Global") else "")
    extra = _API_PHRASE.get(b["api_status"]) or ("partner program" if b["partner_program"] == "yes" else "") or ("pricing and owner" if b["business_model"] and b["parent"] else "")
    return f'{b["name"]}: {what}' + (f", {extra}" if extra else "") + f" | {NAME}"
def board_desc(b, what_is):
    bits = [what_is]
    if b["business_model"]: bits.append(f'Pricing: {b["business_model"]}.')
    if b["api_status"] not in ("unknown", ""): bits.append(f'API: {API_LABEL.get(b["api_status"], b["api_status"])}.')
    if b["ingest_methods"]: bits.append(f'Jobs get in by {", ".join(split(b["ingest_methods"])[:3])}.')
    if b["parent"] and norm_owner(b["parent"]) not in EXCLUDED: bits.append(f'Owner: {b["parent"]}.')
    return _trim(" ".join(bits) + " Each fact is cited.", 165)
def board_url(b, r): return f'{r}boards/{b["id"]}/'
def prom_cell(b):
    p = prom(b)
    if p["group"] == 0: return f'<span class="badge tier-{e(p["tier"])}" title="Global web link popularity rank #{p["g"]:,}">{e(p["tier"])}</span> <span class="muted small">#{p["g"]:,}</span>'
    if p["group"] == 1: return f'<span class="badge" title="This rank covers the whole site, which is more than job listings">Site-wide</span> <span class="muted small">#{p["g"]:,}</span>'
    if p["group"] == 2: return '<span class="muted small" title="This board is a section of a larger site, so the site rank does not describe it">Not comparable</span>'
    return '<span class="muted small">Not in top 1M</span>'
def row(b, r):
    search = " ".join([b["name"], b["type"], b["hq_country"], country(b["hq_country"]), b["markets"], b["region"], b["niche"], " ".join(lang(c) for c in langs_of(b)), b["parent"], b["ingest_methods"]]).lower()
    return (f'<tr data-search="{e(search)}" data-region="{e(b["region"])}" data-type="{e(b["type"])}" data-api="{e(b["api_status"])}" data-partner="{e(b["partner_program"])}" data-lang="{e(" ".join(langs_of(b)))}" data-name="{e(b["name"].lower())}" data-tier="{e(prom(b)["tier"])}" data-rank="{skey(b)}" data-tags="{e(" ".join(tags_of("board", b["id"])))}">'
            f'<td><div class="namecell">{icon(b, r)}<div><a href="{board_url(b,r)}"><strong>{e(b["name"])}</strong></a>{f' <span class="badge warn" title="{e(life_text(LIFE_BY[b["id"]]))}">{e(LIFE_VERB[LIFE_BY[b["id"]]["status"]])}</span>' if b["id"] in LIFE_BY else ""}<div class="muted small">{e(b["niche"])}</div>{"".join(f'<span class="tag">{e(TAX[t]["label"])}</span>' for t in tags_of("board", b["id"], "function")[:2])}</div></div></td>'
            f'<td>{prom_cell(b)}</td><td>{e(type_label(b))}</td><td>{e(country(b["hq_country"]) or "Not recorded")}</td><td>{e(lang(b["primary_language"]) or "Not recorded")}</td>'
            f'<td>{api_badge(b["api_status"])}</td><td>{e(b["partner_program"] or "unknown")}</td></tr>')

def table(rows, r, filters=False):
    rows = sorted(rows, key=lambda b: (skey(b), b["name"].lower()))
    return ('<div class="tablewrap"><table id="boards"><thead><tr><th>Board</th><th title="Tier from global web link popularity rank">Prominence</th><th>Type</th><th>HQ</th><th>Language</th><th>API</th><th>Partner program</th></tr></thead><tbody>'
            + "".join(row(b, r) for b in rows) + "</tbody></table></div>")

# ---------- home ----------
def opts(key):
    vals = sorted({b[key] for b in boards})
    return "".join(f'<option value="{e(v)}">{e(API_LABEL.get(v, v))}</option>' for v in vals)
lang_counts = collections.Counter(c for b in boards for c in langs_of(b))
lang_opts = "".join(f'<option value="{e(c)}">{e(lang(c))}</option>' for c in sorted(lang_counts, key=lang))
checked = sum(1 for b in boards if b["confidence"] == "partially-verified")
tag_counts = collections.Counter(t for (k, i), ts in TAGS_BY.items() if k == "board" for t in ts)
fn_opts = "".join(f'<option value="{e(t)}">{e(r["label"])} ({tag_counts[t]})</option>' for t, r in TAX.items() if r["facet"] == "function" and tag_counts[t])
fc_opts = "".join(f'<option value="{e(t)}">{e(r["label"])} ({tag_counts[t]})</option>' for t, r in TAX.items() if r["facet"] == "focus" and tag_counts[t])
apicount = collections.Counter(b["api_status"] for b in boards)
GLYPH = {
 "door": '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M10 36V8a2 2 0 012-2h16a2 2 0 012 2v28M6 36h28" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/><circle cx="25" cy="22" r="1.9" fill="currentColor"/></svg>',
 "plug": '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M14 5v9M26 5v9M9 14h22v5a11 11 0 01-22 0zM20 30v6" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
 "map": '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M5 10l10-4 10 4 10-4v24l-10 4-10-4-10 4zM15 6v24M25 10v24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
 "book": '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 10c-4-3-9-4-14-4v24c5 0 10 1 14 4 4-3 9-4 14-4V6c-5 0-10 1-14 4zM20 10v24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'}
SEARCH_SVG = '<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2.4"/><path d="M15.5 15.5L21 21" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>'
region_counts = collections.Counter(b["region"] for b in boards)
region_names = {"SEA": "Southeast Asia", "APAC": "Asia-Pacific", "Eastern Europe/CIS": "Eastern Europe and CIS"}
region_chips = "".join(f'<a class="chip plain" style="min-height:44px;padding:0 var(--space-4);font-size:16px" href="regions/{slug(k)}/">{e(region_names.get(k, k))}<span class="n">{n}</span></a>' for k, n in region_counts.most_common())
kind_li = "".join(f'<li><a href="tags/{e(t)}/">{e(r["label"])}</a> <span class="n">{tag_counts[t]}</span></li>' for t, r in sorted(((t, r) for t, r in TAX.items() if r["facet"] == "function" and tag_counts[t]), key=lambda x: -tag_counts[x[0]])[:9])
focus_chips = "".join(f'<a class="chip focus" href="tags/{e(t)}/">{e(r["label"])}<span class="n">{tag_counts[t]}</span></a>' for t, r in sorted(((t, r) for t, r in TAX.items() if r["facet"] == "focus" and tag_counts[t] and t != "general"), key=lambda x: -tag_counts[x[0]])[:12])
def home_card(b):
    where = f' in {the_country(b["hq_country"])}' if b["hq_country"] and b["hq_country"] not in ("ZZ", "Global") else ""
    return (f'<article class="card"><div class="card-head">{icon(b, "", 40)}<h3><a href="boards/{e(b["id"])}/">{e(b["name"])}</a></h3></div>'
            f'<p>{e(type_label(b))}{e(where)}. {e(b["niche"].capitalize()) + "." if b["niche"] and not (set(re.findall("[a-z]+", b["niche"].lower())) & set(re.findall("[a-z]+", type_label(b).lower()))) else ""}</p><div class="meta">{api_badge(b["api_status"])}{conf_badge(b["confidence"])}</div></article>')
spot = [b for b in sorted(boards, key=lambda b: (skey(b), b["name"].lower())) if b["api_status"] in ("public-open", "public-key") and b["confidence"] == "partially-verified" and indexable(b)][:4]
_log = load("ingest_log.csv") if (ROOT/"data"/"ingest_log.csv").exists() else []
news_li = "".join(f'<li><span class="chip plain">{e(x["date"])}</span><span>{e(x["added"])} added, {e(x["merged"])} merged into existing entries, {e(x["rejected"])} rejected for lack of a source</span></li>' for x in reversed(_log[-3:]))
home_body = f"""
<section class="hero"><div class="wrap"><p class="eyebrow">An open directory of job boards, aggregators and ATS systems</p>
<h1>Every place that <span class="squiggle">posts a job</span>, mapped.</h1>
<p class="lede">{len(boards)} job boards, aggregators, applicant tracking systems ({len(ats)}), staffing firms and HR services across {len(region_counts)} regions, with who owns them and how to connect. Look something up, or wander.</p>
<form class="search" role="search" action="#directory" onsubmit="var q=document.getElementById('q');if(q){{q.value=this.elements.hq.value;q.dispatchEvent(new Event('input'))}};location.hash='directory';return false">{SEARCH_SVG}<input name="hq" type="search" aria-label="Search the directory" placeholder="Try &ldquo;Canada&rdquo;, &ldquo;nursing&rdquo; or &ldquo;has an API&rdquo;" autocomplete="off"><button class="btn primary" type="submit">Search</button></form>
<p class="popular"><span class="small muted">Popular:</span><a class="chip api" href="api/public-open/">Has an open API</a><a class="chip region" href="countries/canada/">Canada</a><a class="chip" href="ats/">Applicant tracking</a><a class="chip focus" href="tags/healthcare/">Healthcare</a></p></div></section>
<section class="sec" style="padding-top:var(--space-4)"><div class="wrap"><div class="stats"><div><b>{len(boards)}</b><span>places that post or route jobs</span></div><div><b>{checked}</b><span>checked against their own pages</span></div><div><b>{len(ats)}</b><span>hiring platforms (ATS)</span></div>
<div><b>{apicount["public-open"] + apicount["public-key"]}</b><span>with an open or self-serve API</span></div><div><b>{apicount["partner-only"]}</b><span>partner-only APIs</span></div></div></div></section>
<section class="sec band"><div class="wrap"><div class="sec-head"><div><h2>What brings you here?</h2><p>Four ways in. Pick the one that sounds like you.</p></div></div>
<div class="grid"><a class="tile-link t-sun" href="#directory">{GLYPH["door"]}<strong>Find a board to post on</strong><span>Browse by region, country, language or industry.</span><span class="count">{len(boards)} entries</span></a>
<a class="tile-link t-mint" href="api/">{GLYPH["plug"]}<strong>Connect to one</strong><span>Who has an API, a feed or a partner program.</span><span class="count">{apicount["public-open"] + apicount["public-key"]} open or self-serve, {apicount["partner-only"]} partner-only</span></a>
<a class="tile-link t-lilac" href="ecosystem/">{GLYPH["map"]}<strong>See how it all fits</strong><span>Who owns whom and how jobs flow to candidates.</span><span class="count">Ecosystem map and owners</span></a>
<a class="tile-link t-peach" href="about/">{GLYPH["book"]}<strong>Check our sources</strong><span>Every checked fact links to the page we read it on.</span><span class="count">{checked} entries checked</span></a></div></div></section>
<section class="sec"><div class="wrap"><div class="sec-head"><div><h2>Browse by place</h2><p>Where a board is based and where it works.</p></div><div><a class="btn quiet" href="regions/">All regions</a><a class="btn quiet" href="countries/">All countries</a></div></div><div>{region_chips}</div></div></section>
<section class="sec" style="padding-top:0"><div class="wrap two"><div><div class="sec-head"><h2>Browse by kind</h2></div><ul class="facet-list">{kind_li}</ul><a class="btn quiet" href="tags/" style="margin-left:-12px">All kinds and focus areas</a></div>
<div><div class="sec-head"><h2>Browse by focus</h2></div><div>{focus_chips}</div><a class="btn quiet" href="languages/" style="margin-left:-12px;margin-top:var(--space-3)">Browse by language</a></div></div></section>
<section class="sec band"><div class="wrap"><div class="sec-head"><div><h2>Good places to start with an API</h2><p>Open or self-serve, with the facts checked.</p></div><a class="btn quiet" href="api/">All APIs</a></div><div class="grid">{"".join(home_card(b) for b in spot)}</div></div></section>
<section class="sec"><div class="wrap two"><div><div class="sec-head"><h2>Fresh from the research log</h2><a class="btn quiet" href="changelog/">Everything new</a></div><ul class="news">{news_li}</ul></div>
<div><div class="sec-head"><h2>How much can you trust this?</h2></div><p class="notice"><strong>Early data.</strong> {checked} of {len(boards)} entries have facts checked against cited sources, starting with Canada. Others are only confirmed as listed by another directory, and the rest were compiled from general knowledge. Treat anything not marked Partly verified as a lead. <a href="about/">How we check</a></p></div></div></section>
<section class="sec band" id="directory" aria-label="Search the directory"><div class="wrap"><div class="sec-head"><div><h2>The full directory</h2><p>Every entry, with search and filters. Each name opens its own page.</p></div></div><div class="filters">
<label class="grow">Search<input id="q" type="search" placeholder="Name, country, language, niche, parent company..." autocomplete="off"></label>
<label>Region<select id="f-region"><option value="">All</option>{opts("region")}</select></label>
<label>Type<select id="f-type"><option value="">All</option>{opts("type")}</select></label>
<label>Language<select id="f-lang"><option value="">All</option>{lang_opts}</select></label>
<label>API<select id="f-api"><option value="">All</option>{opts("api_status")}</select></label>
<label>Kind<select id="f-function"><option value="">All</option>{fn_opts}</select></label>
<label>Focus<select id="f-focus"><option value="">All</option>{fc_opts}</select></label>
<label>Prominence<select id="f-tier"><option value="">All</option><option value="Major">Major</option><option value="Large">Large</option><option value="Established">Established</option><option value="Small">Small</option></select></label>
<label>Sort<select id="sort"><option value="prom">Prominence</option><option value="name">A to Z</option></select></label>
<label>Partner program<select id="f-partner"><option value="">All</option><option value="yes">Yes</option><option value="n/a">Not applicable</option><option value="unknown">Unknown</option></select></label>
</div><p id="count" class="muted" aria-live="polite"></p>
{table(sorted(boards, key=lambda b: b["name"].lower()), "")}
<p id="empty" class="muted" hidden>No boards match those filters.</p></div></section>
<section class="sec"><div class="wrap prose"><h2>What this directory covers</h2>
<p>Job distribution has several layers: the employer, the applicant tracking system, programmatic and multiposting platforms, and the boards and aggregators candidates use. This directory maps all of them, with a focus on integration: which platforms publish open feeds or APIs, which require a partnership, and where the developer portals are.</p>
<ul><li><a href="languages/">Job boards by language</a></li><li><a href="tags/">Browse by type, focus and openness</a></li><li><a href="countries/canada/">Job boards in Canada</a></li><li><a href="api/public-open/">Job boards with an open API</a></li><li><a href="api/public-key/">Job boards with a self-serve API key</a></li><li><a href="api/partner-only/">Partner-only job board APIs</a></li><li><a href="ats/">ATS systems with public job feeds</a></li><li><a href="integrations/">ATS and job board integrations</a></li><li><a href="distribution/">Multiposting and job distribution platforms</a></li><li><a href="job-data-apis/">Job listing data APIs</a></li><li><a href="timeline/">Deals and closures by year</a></li></ul></div></section>
<script src="assets/app.js" defer></script>"""
dataset = {"@context":"https://schema.org","@type":"Dataset","name":f"{NAME}: job boards, aggregators and ATS systems",
 "description":CFG["tagline"],"url":BASE+"/","creator":{"@type":"Person","name":CFG["author"]},"isAccessibleForFree":True,
 "keywords":["job boards","job aggregators","applicant tracking systems","job board API","recruitment partner programs"],
 "distribution":[{"@type":"DataDownload","encodingFormat":"text/csv","contentUrl":BASE+"/downloads/job_boards.csv"},
                 {"@type":"DataDownload","encodingFormat":"application/json","contentUrl":BASE+"/downloads/job_boards.json"}]}
site_ld = {"@context":"https://schema.org","@type":"WebSite","name":NAME,"url":BASE+"/"}
write("index.html", layout(0, f"{NAME}: job boards, aggregators and ATS systems with APIs and partner programs",
  f"Open directory of {len(boards)} job boards, aggregators, ATS systems, staffing firms and HR services, by region and country, with API access, partner programs and owners.",
  home_body, "/", [dataset, site_ld], wide=True))

# ---------- board pages ----------
def life_banner(b, r):
    lf = LIFE_BY.get(b["id"])
    if not lf: return ""
    sc = f' See <a href="{r}boards/{e(lf["successor_id"])}/">{e(lf["successor_name"])}</a>.' if lf["successor_id"] and lf["successor_id"] in {x["id"] for x in boards} else ""
    return f'<p class="notice"><strong>{e(life_text(lf))}.</strong> This entry is kept for reference and may no longer operate as a separate service.{sc} <a href="{e(lf["source_url"])}" rel="noopener nofollow" target="_blank">Source</a>. <a href="{r}closed/">All closed, acquired and merged entries</a>.</p>'
def fact(k, v): return f"<dt>{e(k)}</dt><dd>{v}</dd>"
for b in boards:
    r = "../../"
    siblings = [x for x in boards if x["region"] == b["region"] and x["id"] != b["id"]][:6]
    api_text = {"public-open":"has an open API or feed that does not require approval","public-key":"offers an API you can use with a self-serve key",
      "partner-only":"restricts programmatic access to approved partners","deprecated":"has retired its earlier public API",
      "on-request":"issues API keys or feeds on request","none-known":"has no publicly documented API that we could find","unknown":"has not yet been researched for API availability"}[b["api_status"]]
    partner = {"yes":"A partner or integration program exists.","n/a":"Not applicable (public body or open source of data).","unknown":"Partner program status is not yet known."}.get(b["partner_program"], "Partner program status is not yet known.")
    tag_html = "".join(f'<div class="tagrow"><span class="muted small">{e(lbl)}:</span> ' + "".join(f'<a class="chip" href="{r}tags/{e(t)}/">{e(TAX[t]["label"])}</a>' for t in tags_of("board", b["id"], fac)) + "</div>" for fac, lbl in FACETS if tags_of("board", b["id"], fac))
    srcs = list(SOURCES.get(b["id"], [])) + [{"field": "parent", "url": h["source_url"], "title": h["source_title"], "accessed": h["accessed"], "quote": h["quote"]} for h in HOLD_BY_BOARD.get(b["id"], [])]
    parent_html = (f'<a href="{r}owners/{e(PARENT_OWNER[b["id"]])}/">{e(b["parent"])}</a>' if b["id"] in PARENT_OWNER else e(b["parent"]))
    owner_fact = "".join(f'<a href="{r}owners/{e(h["owner_id"])}/">{e(OWNERS[h["owner_id"]]["name"])}</a> <span class="muted small">({e(hold_phrase(h))})</span><br>' for h in {x["owner_id"]: x for x in reversed(HOLD_BY_BOARD.get(b["id"], []))}.values() if h["owner_id"] in OWNERS)
    p = prom(b); rk = RANK.get(b["id"]); nctry = len({c for c in split(b["countries_served"]) + ([b["hq_country"]] if b["hq_country"] else [])}); nlang = len(langs_of(b))
    if p["group"] == 0: rank_txt = f'<strong>#{p["g"]:,}</strong> in the world, tier <strong>{e(p["tier"])}</strong>. Tiers: Major is the top 1,000 sites, Large the top 10,000, Established the top 100,000 and Small the top million.'
    elif p["group"] == 1: rank_txt = f'<strong>#{p["g"]:,}</strong> for {e(rk["domain"])} as a whole. This site covers more than job listings, so the rank overstates its job board reach and no tier is given.'
    elif p["group"] == 2: rank_txt = f'Not comparable. This board is a section or subdomain of {e(rk["domain"])}, so the rank of that larger site does not describe it.'
    else: rank_txt = "Outside the top million sites." if rk else "Not yet measured."
    scale_li = "".join(f'<li>{int(x["value"]):,} {e(x["unit"])} <span class="muted small">as of {e(x["as_of"])}, self-reported on <a href="{e(x["url"])}" rel="noopener nofollow" target="_blank">its own site</a>{"" if x["quote_check"] == "ok" else ", read earlier and not re-checked"}</span></li>' for x in SCALE.get(b["id"], []))
    prom_html = (f'<h2>Prominence and reach</h2><dl class="facts">{fact("Web link popularity", rank_txt)}'
                 f'{fact("Recorded reach", f"So far we have recorded {nctry} countries and {nlang} languages (incomplete, especially for global boards)" if nctry or nlang else "Not recorded")}'
                 f'{fact("Self-reported scale", "<ul class=\"plain\">" + scale_li + "</ul>") if scale_li else ""}</dl>'
                 f'<p class="muted small">Rank source: Majestic Million, list of {e(RANK_DATE)}, licensed CC BY 3.0. It measures how widely a site is linked to, not how many jobs or visitors it has. <a href="{r}about/#prominence">How prominence is measured</a>.</p>')
    qn = b["name"]; hedge = " This has not yet been verified against the board's own site." if b["confidence"] == "seed-unverified" else ""
    faq = [(f"What is {qn}?", f'{qn} is {article(tdesc(b))} {tdesc(b)}' + (f' based in {the_country(b["hq_country"])}' if b["hq_country"] and b["hq_country"] not in ("ZZ", "Global") else "") + (f', focused on {b["niche"]}' if b["niche"] and b["niche"] != "general" and b["niche"].lower() not in tdesc(b).lower() and tdesc(b).lower() not in b["niche"].lower() else "") + "." + (f' It was founded in {b["founded"]}.' if b["founded"] else ""))]
    _own = [h for h in {x["owner_id"]: x for x in reversed(HOLD_BY_BOARD.get(b["id"], []))}.values() if h["owner_id"] in OWNERS]
    if _own: faq.append((f"Who owns {qn}?", f'According to this directory, {qn} is owned by {OWNERS[_own[0]["owner_id"]]["name"]} ({hold_phrase(_own[0]).lower()}).'))
    elif b["parent"]: faq.append((f"Who owns {qn}?", f'This directory records the parent of {qn} as {b["parent"]}.' + hedge))
    if b["api_status"] != "unknown": faq.append((f"Does {qn} have an API?", f'According to this directory, {qn} {api_text}.' + (f' Documentation: {b["api_docs_url"] or b["partner_url"]}.' if (b["api_docs_url"] or b["partner_url"]) else "") + hedge))
    if langs_of(b): faq.append((f"Which languages does {qn} support?", f'This directory records {qn} as supporting {", ".join(lang(c) for c in langs_of(b))}.' + hedge))
    if p["group"] == 0: faq.append((f"How large is {qn}?", f'{qn} ranks #{p["g"]:,} among all websites by web link popularity (Majestic Million, {RANK_DATE}), in the {p["tier"]} tier. This measures how widely the site is linked to, not traffic or job volume.'))
    if SCALE.get(b["id"]): _sc = SCALE[b["id"]][0]; faq.append((f"How many jobs does {qn} list?" if _sc["metric"] == "jobs_listed" else f"What scale does {qn} report?", f'{qn} reports {int(_sc["value"]):,} {_sc["unit"]} on its own site (as of {_sc["as_of"]}).'))
    cn = CONN.get(b["id"]); conn_html = ""; conn_json = []
    if cn and (cn["sends"] or cn["receives"] or cn["integrates"]):
        def other_name(rr, side): return rr["to_name"] if side == "to" else rr["from_name"]
        def li(rr, side):
            oid = rr["to_id"] if side == "to" else rr["from_id"]; nm = other_name(rr, side)
            lnk = f'<a href="{r}boards/{e(oid)}/">{e(nm)}</a>' if oid else e(nm)
            return f'<li>{lnk} <a class="muted small" href="{e(rr["source_url"])}" rel="noopener nofollow" target="_blank">source</a></li>'
        groups = (("Sends jobs to", [(rr, "to") for rr in cn["sends"].values() if rr["from_id"] == b["id"]]), ("Receives jobs from", [(rr, "from") for rr in cn["receives"].values() if rr["to_id"] == b["id"]]),
                  ("Integrates with", [(rr, "to" if rr["from_id"] == b["id"] else "from") for rr in cn["integrates"].values()]))
        conn_html = (f'<p><a href="{r}integrations/{e(b["id"])}/">All {e(b["name"])} integrations in one list</a></p>' if b["id"] in INTEG_IDS else "")
        conn_html += "<h2>Connections</h2><p class=\"muted small\">How this entry connects to other platforms, each from a page on one party's own site. Names that are not links are not yet in the directory.</p>"
        for lbl, items in groups:
            if not items: continue
            conn_html += f"<h3>{e(lbl)}</h3><ul class=\"conn\">" + "".join(li(rr, sd) for rr, sd in items[:30]) + "</ul>" + (f'<p class="muted small">and {len(items) - 30} more in the <a href="{r}data/boards/{e(b["id"])}.json">data file</a>.</p>' if len(items) > 30 else "")
            for rr, sd in items: conn_html += ""; conn_json.append({"group": lbl, "name": other_name(rr, sd), "id": rr["to_id"] if sd == "to" else rr["from_id"], "relation": rr["relation"], "source": rr["source_url"], "quote": rr["quote"]})
        _sn = [other_name(rr, sd) for rr, sd in groups[0][1][:6]]; _rn = [other_name(rr, sd) for rr, sd in groups[1][1][:6]]; _in = [other_name(rr, sd) for rr, sd in groups[2][1][:6]]
        _bits = ([f'sends jobs to {", ".join(_sn)}' + (" and others" if len(groups[0][1]) > 6 else "")] if _sn else []) + ([f'receives jobs from {", ".join(_rn)}' + (" and others" if len(groups[1][1]) > 6 else "")] if _rn else []) + ([f'integrates with {", ".join(_in)}' + (" and others" if len(groups[2][1]) > 6 else "")] if _in else [])
        faq.append((f"Which platforms does {qn} connect to?", f'According to this directory, {qn} ' + "; ".join(_bits) + "."))
    _ad = API_DET.get(b["id"])
    if _ad and ("access" in _ad or "auth" in _ad):
        _bits = [f'access works like this: {_ad["access"]["value"]}' if "access" in _ad else "", f'requests authenticate with {_ad["auth"]["value"]}' if "auth" in _ad else ""]
        faq.append((f"How do you get API access to {qn}?", f'According to {qn}\'s own documentation, ' + "; ".join(x for x in _bits if x) + "."))
    faq_html = '<section class="faq"><h2>Quick answers</h2>' + "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in faq) + "</section>"
    mod_date = max([x["accessed"] for x in srcs if x.get("accessed")], default=TODAY)
    sources_html = ""
    if srcs:
        sources_html = ("<h2>Sources</h2><ol class=\"sources\">" + "".join(
            f'<li><span class="chip">{e(FIELD_LABEL.get(x["field"], x["field"]))}</span> <a href="{e(x["url"])}" rel="noopener nofollow" target="_blank">{e(x["title"])}</a>{" (secondary source)" if "wikipedia.org" in x["url"] or "wikidata.org" in x["url"] else ""} <span class="muted small">checked {e(x["accessed"])}</span>{('<div class="quote">' + e(x.get("quote","")) + '</div>') if x.get("quote") else ""}</li>' for x in srcs) + "</ol>")
    checked_on = max((x["accessed"] for x in srcs), default="")
    _chk = {}
    for _x in srcs:
        if _x.get("accessed") and _x.get("field"): _chk[_x["field"]] = max(_chk.get(_x["field"], ""), _x["accessed"])
    def ck(f): return f' <span class="muted small">checked {e(_chk[f])}</span>' if f in _chk else ""
    body = f"""<nav class="crumbs"><a href="{r}">Directory</a> / <a href="{r}regions/{slug(b["region"])}/">{e(b["region"])}</a> / {e(b["name"])}</nav>
<div class="titlerow">{icon(b, r, 64)}<h1>{e(b["name"])}</h1></div><p class="lede">{e(b["name"])} is {article(tdesc(b))} {e(tdesc(b))}{" based in " + e(country(b["hq_country"])) if b["hq_country"] else ""}{f", focused on {e(b['niche'])}" if b["niche"] and b["niche"] != "general" else ", serving all kinds of roles" if b["niche"] == "general" else ""}. It {api_text}. {e(partner)}</p>
{life_banner(b, r)}<p>{api_badge(b["api_status"])} {conf_badge(b["confidence"])}</p>
<dl class="facts">{fact("Website", link(b["url"]))}{fact("Type", e(type_label(b)))}{fact("Review", e(review_text(b))) if review_text(b) else ""}{fact("Tags", tag_html) if tag_html else ""}{fact("Last checked", e(checked_on)) if checked_on else ""}{fact("Founded", e(b["founded"])) if b["founded"] else ""}{fact("Headquarters", f'<a href="{r}countries/{slug(country(b["hq_country"]))}/">{e(country(b["hq_country"]))}</a>' if b["hq_country"] else '<span class="muted">Not recorded</span>')}
{fact("Markets", chips(split(b["markets"]) if ";" in b["markets"] else [b["markets"]] if b["markets"] else []))}{fact("Region", f'<a href="{r}regions/{slug(b["region"])}/">{e(b["region"])}</a>')}
{fact("Primary language", f'<a href="{r}languages/{slug(lang(b["primary_language"]))}/">{e(lang(b["primary_language"]))}</a>' if b["primary_language"] else '<span class="muted">Not recorded</span>')}{fact("Languages supported", "".join(f'<a class="chip" href="{r}languages/{slug(lang(c))}/">{e(lang(c))}</a>' for c in langs_of(b)) or '<span class="muted">Not recorded</span>')}
{fact("Niche", e(b["niche"]) or '<span class="muted">Not recorded</span>')}{fact("Owner", owner_fact) if owner_fact else (fact("Parent organisation", parent_html) if b["parent"] else fact("Parent organisation", '<span class="muted">None recorded</span>'))}
{fact("Business model", (e(b["business_model"]) or '<span class="muted">Not recorded</span>') + ck("business_model"))}
{fact("API status", f'<a href="{r}api/{e(b["api_status"])}/">{e(API_LABEL[b["api_status"]])}</a>' + ck("api_status"))}{fact("API or developer docs", link(b["api_docs_url"]))}
{fact("Partner program", e(b["partner_program"] or "unknown") + ck("partner_program"))}{fact("Partner program link", link(b["partner_url"]))}
{fact("How jobs get in", chips(split(b["ingest_methods"])) + ck("ingest_methods"))}</dl>
{f'<h2>Notes</h2><p>{e(b["notes"])}</p>' if b["notes"] else ""}
<p class="muted small">{e(b["name"])} and its logo are trademarks of their respective owners. Icons are shown for identification only and do not imply affiliation or endorsement.</p>
{api_det_block(b, r)}
{prom_html}
{faq_html}
{conn_html}
{sources_html}
{f'<p class="small"><a href="mailto:{e(CFG["corrections_email"])}?subject={e(urllib.parse.quote("Correction: " + b["name"] + " (" + b["id"] + ")"))}">Suggest a correction for this entry</a>. Please include a link to a page that states the fact.</p>' if CFG.get("corrections_email") else ""}
<p class="notice">Only facts listed under Sources have been checked, and a listing by another directory only shows a board exists. Everything else on this page is unverified. <a href="{r}about/">How we research</a>.</p>
{"<h2>Other boards in " + e(b["region"]) + "</h2><ul>" + "".join(f'<li><a href="{r}boards/{x["id"]}/">{e(x["name"])}</a></li>' for x in siblings) + "</ul>" if siblings else ""}"""
    ld = {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[
      {"@type":"ListItem","position":1,"name":"Directory","item":BASE+"/"},
      {"@type":"ListItem","position":2,"name":b["region"],"item":f'{BASE}/regions/{slug(b["region"])}/'},
      {"@type":"ListItem","position":3,"name":b["name"]}]}
    org = {"@context":"https://schema.org","@type":"Organization","name":b["name"], **({"url": b["url"]} if b["url"] else {})}
    if logo_info(b): org["logo"] = f'{BASE}/assets/logos/{logo_info(b)["file"]}'
    org["description"] = faq[0][1]
    if b["founded"]: org["foundingDate"] = b["founded"]
    if b["id"] in PARENT_OWNER and PARENT_OWNER[b["id"]] in OWNERS: org["parentOrganization"] = {"@type": "Organization", "name": OWNERS[PARENT_OWNER[b["id"]]]["name"], "url": f'{BASE}/owners/{PARENT_OWNER[b["id"]]}/'}
    if split(b["countries_served"]): org["areaServed"] = [country(c) for c in split(b["countries_served"])]
    if langs_of(b): org["knowsLanguage"] = langs_of(b)
    org["sameAs"] = list(dict.fromkeys(([b["url"]] if b["url"] else []) + [x["url"] for x in srcs if "wikipedia.org" in x["url"] or "wikidata.org" in x["url"]]))
    webpage = {"@context": "https://schema.org", "@type": "WebPage", "name": f'{b["name"]}: API, partner program and integration details', "url": f'{BASE}/boards/{b["id"]}/', "dateModified": mod_date,
               "isPartOf": {"@type": "WebSite", "name": NAME, "url": BASE + "/"}, "about": {"@type": "Organization", "name": b["name"]}}
    faqld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
    ld = [ld, org, webpage, faqld]
    md_b = (f'# {b["name"]}\n\n{faq[0][1]}\n\n' + "\n".join(f"- {k}: {v}" for k, v in [
        ("Website", b["url"]), ("Headquarters", country(b["hq_country"]) if b["hq_country"] else "not recorded"), ("Founded", b["founded"] or "not recorded"),
        ("Owner", (OWNERS[_own[0]["owner_id"]]["name"] + " (" + hold_phrase(_own[0]) + ")") if _own else (b["parent"] or "not recorded")),
        ("Languages", ", ".join(lang(c) for c in langs_of(b)) or "not recorded"), ("API status", API_LABEL.get(b["api_status"], b["api_status"]) + (f' ({b["api_docs_url"]})' if b["api_docs_url"] else "")),
        ("Partner program", b["partner_program"] or "unknown"), ("Prominence", (f'#{p["g"]:,} globally, tier {p["tier"]}' if p["group"] == 0 else p["label"])),
        ("Tags", ", ".join(TAX[t]["label"] for t in tags_of("board", b["id"])) or "none"), ("Review", review_text(b)), ("Data status", {"partially-verified": "partly verified against its own site", "secondary-sourced": "secondary sources only", "listed-only": "listed by another directory only"}.get(b["confidence"], "unverified"))] if v)
        + ("\n\n## How API access works\n\n" + "\n".join(f'- {API_DET_LABEL[k]}: {API_DET[b["id"]][k]["value"]} ({API_DET[b["id"]][k]["source_url"]})' for k in API_DET_ORDER if k in API_DET[b["id"]]) if API_DET.get(b["id"]) else "")
        + "\n\n## Quick answers\n\n" + "\n\n".join(f"**{q}** {a}" for q, a in faq[1:])
        + ("\n\n## Sources\n\n" + "\n".join(f'- [{x["title"] or x["url"]}]({x["url"]}) ({FIELD_LABEL.get(x["field"], x["field"])}, checked {x["accessed"]})' + (f': "{x["quote"]}"' if x.get("quote") else "") for x in srcs) if srcs else "")
        + f'\n\nCanonical page: {BASE}/boards/{b["id"]}/\nLast updated: {mod_date}\n')
    write(f'boards/{b["id"]}/index.html', layout(2, board_title(b), board_desc(b, faq[0][1]), body, f'/boards/{b["id"]}/', ld, noindex=not indexable(b), md=indexable(b)), indexed=indexable(b), mod=mod_date, md=md_b, kind="board")

# ---------- group pages (regions, countries, api status) ----------
def group_pages(kind, label_plural, keyfn, labelfn, blurbfn, titlefn, h1fn):
    groups = collections.defaultdict(list)
    for b in boards: groups[keyfn(b)].append(b)
    r1, r2 = "../", "../../"
    items = "".join(f'<li><a href="{slug(k) if kind!="api" else k}/">{e(labelfn(k))}</a> <span class="muted">({len(v)})</span></li>' for k, v in sorted(groups.items(), key=lambda kv: labelfn(kv[0])))
    write(f"{kind}/index.html", layout(1, f"Job boards by {label_plural} | {NAME}", f"Browse job boards and aggregators by {label_plural}.",
        f'<h1>Job boards by {label_plural}</h1><ul class="biglist">{items}</ul>', f"/{kind}/"))
    for k, v in groups.items():
        s = slug(k) if kind != "api" else k
        body = f'<nav class="crumbs"><a href="{r2}">Directory</a> / <a href="{r1}">By {label_plural}</a> / {e(labelfn(k))}</nav><h1>{e(h1fn(k))}</h1><p class="lede">{e(blurbfn(k, len(v)))}</p>' + table(sorted(v, key=lambda b: b["name"].lower()), r2)
        write(f"{kind}/{s}/index.html", layout(2, f"{titlefn(k)} | {NAME}", blurbfn(k, len(v)), body, f"/{kind}/{s}/", itemlist(v, 2), noindex=len(v) < 3), indexed=len(v) >= 3)

group_pages("regions", "region", lambda b: b["region"], lambda k: k,
  lambda k, n: f"{n} job boards, aggregators and platforms serving {k}, with API status and partner program details.",
  lambda k: f"Job boards in {k}", lambda k: f"Job boards in {k}")
# countries: boards headquartered in or serving each country
by_country = collections.defaultdict(list)
for b in boards:
    for c in dict.fromkeys([b["hq_country"]] + split(b["countries_served"])):
        if c: by_country[country(c)].append(b)
for _oc in OLD_COUNTRY_CODES:
    _nm = COUNTRIES.get(_oc.upper())
    if _nm and slug(_nm) != _oc and _nm in by_country:
        _d = OUT / "countries" / _oc; _d.mkdir(parents=True, exist_ok=True)
        (_d / "index.html").write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(_nm)}</title><meta name="robots" content="noindex"><link rel="canonical" href="{e(BASE)}/countries/{slug(_nm)}/"><meta http-equiv="refresh" content="0; url=../{slug(_nm)}/"></head><body><a href="../{slug(_nm)}/">{e(_nm)}</a></body></html>', encoding="utf-8")
write("countries/index.html", layout(1, f"Job boards by country | {NAME}", "Browse job boards and aggregators by the country they are based in or serve.",
    '<h1>Job boards by country</h1><p class="lede">Boards are listed under the country where they are headquartered and any country they are known to serve.</p><ul class="biglist">'
    + "".join(f'<li><a href="{slug(k)}/">{e(k)}</a> <span class="muted">({len(v)})</span></li>' for k, v in sorted(by_country.items())) + "</ul>", "/countries/"))
for k, v in by_country.items():
    hq = [b for b in v if country(b["hq_country"]) == k]
    sv = len(v) - len(hq)
    nchk = sum(1 for b in v if b["confidence"] == "partially-verified")
    body = (f'<nav class="crumbs"><a href="../../">Directory</a> / <a href="../">By country</a> / {e(k)}</nav><h1>Job boards in {e(k)}</h1>'
            f'<p class="lede">{len(v)} job boards and aggregators based in or serving {e(k)}: {len(hq)} headquartered there and {sv} based elsewhere that serve it. {nchk} have facts checked against their own pages or official sources.</p>{most_prominent(v)}'
            + table(sorted(v, key=lambda b: b["name"].lower()), "../../"))
    md_c = (f'# Job boards in {k}\n\n{len(v)} job boards and related entries based in or serving {k}.\n\n' + "\n".join(f'- [{b["name"]}]({BASE}/boards/{b["id"]}/): {b["type"]}' + (f', {prom(b)["tier"]} tier' if prom(b)["tier"] else "") + (f', {API_LABEL[b["api_status"]]}' if b["api_status"] != "unknown" else "") for b in sorted(v, key=skey)[:120]) + f'\n\nCanonical page: {BASE}/countries/{slug(k)}/\n')
    write(f"countries/{slug(k)}/index.html", layout(2, f"Job boards in {k}: APIs, partner programs and sources | {NAME}",
        f"{len(v)} job boards and aggregators based in or serving {k}, with API access, partner programs and cited sources.", body, f"/countries/{slug(k)}/", itemlist(v, 2), noindex=len(v) < 3, md=len(v) >= 3), indexed=len(v) >= 3, md=md_c, kind="country")
API_TITLE = {"on-request":"Job board APIs and feeds available on request","public-open":"Job boards with an open API","public-key":"Job board APIs with self-serve keys",
  "partner-only":"Partner-only job board APIs and feeds","deprecated":"Job boards with deprecated APIs","none-known":"Job boards with no known API","unknown":"Job boards with unresearched API status"}
group_pages("api", "API status", lambda b: b["api_status"], lambda k: API_LABEL[k],
  lambda k, n: f"{API_BLURB[k]} {n} listed.", lambda k: API_TITLE[k], lambda k: API_TITLE[k])

# ---------- languages ----------
by_lang = collections.defaultdict(list)
for b in boards:
    for c in langs_of(b): by_lang[c].append(b)
n_lang_rec = sum(1 for b in boards if langs_of(b))
lang_items = sorted(by_lang.items(), key=lambda kv: (-len(kv[1]), lang(kv[0])))
def lang_li(c, v): return f'<li><a href="{slug(lang(c))}/"><strong>{e(lang(c))}</strong></a>' + (f' <span class="muted">{e(NATIVE[c])}</span>' if NATIVE.get(c) and NATIVE[c] != lang(c) else "") + f' <span class="muted">({len(v)})</span></li>'
write("languages/index.html", layout(1, f"Job boards by language | {NAME}", f"Job boards and aggregators by the languages they support: {len(by_lang)} languages across {n_lang_rec} entries.",
    f'<h1>Job boards by language</h1><p class="lede">{len(by_lang)} languages across the {n_lang_rec} entries whose language we have recorded from the site\'s language menu or text. Entries are listed under their primary language and every other language they support, most widely supported first.</p>'
    f'<p class="muted small">{len(boards) - n_lang_rec} of the {len(boards)} entries have no language recorded yet, so these counts understate real coverage. To see every entry that supports a language, use the Language filter on the <a href="../">directory</a>.</p>'
    f'<h2>Most widely supported</h2><ul class="biglist">' + "".join(lang_li(c, v) for c, v in lang_items[:12]) + '</ul>'
    f'<h2>All languages</h2><ul class="biglist">' + "".join(lang_li(c, v) for c, v in sorted(lang_items, key=lambda kv: lang(kv[0]))) + "</ul>", "/languages/"))
for c in by_lang:  # old addresses that used the language code keep working
    if slug(lang(c)) != c:
        _d = OUT / "languages" / c; _d.mkdir(parents=True, exist_ok=True)
        (_d / "index.html").write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(lang(c))}</title><meta name="robots" content="noindex"><link rel="canonical" href="{e(BASE)}/languages/{slug(lang(c))}/"><meta http-equiv="refresh" content="0; url=../{slug(lang(c))}/"></head><body><a href="../{slug(lang(c))}/">{e(lang(c))}</a></body></html>', encoding="utf-8")
for c, v in by_lang.items():
    prim = sum(1 for b in v if b["primary_language"] == c)
    body = (f'<nav class="crumbs"><a href="../../">Directory</a> / <a href="../">By language</a> / {e(lang(c))}</nav><h1>{e(lang(c))} job boards</h1>'
            f'<p class="lede">{len(v)} entries that support {e(lang(c))}{(" (" + e(NATIVE[c]) + ")") if NATIVE.get(c) and NATIVE[c] != lang(c) else ""}, of which {prim} use it as their primary language.</p>'
            + table(sorted(v, key=lambda b: b["name"].lower()), "../../"))
    write(f"languages/{slug(lang(c))}/index.html", layout(2, f"{lang(c)} job boards and aggregators | {NAME}",
        f"{len(v)} job boards and aggregators supporting {lang(c)}, with API access and partner program details.", body, f"/languages/{slug(lang(c))}/", itemlist(v, 2), noindex=len(v) < 3), indexed=len(v) >= 3)

# ---------- ATS ----------
def _conn_target(x): return f'<a href="../../boards/{e(x["to_id"])}/">{e(x["to_name"])}</a>' if x["to_id"] else e(x["to_name"])
def _names(sts): return [a["name"] for a in sorted(ats, key=lambda x: x["name"].lower()) if a["api_status"] in sts and a["confidence"] != "seed-unverified"]  # only entries checked against their own site
_open, _key, _req, _partner = _names(("public-open",)), _names(("public-key",)), _names(("on-request",)), _names(("partner-only",))
def _lst(v): return ", ".join(v[:-1]) + " and " + v[-1] if len(v) > 1 else (v[0] if v else "none yet")
def _v(v, one, many): return one if len(v) == 1 else many
def _lead(v, one, many): return f"{_lst(v)} {_v(v, one, many)}"
_q1 = "According to the platforms checked so far, " + (f'{_lead(_open, "publishes", "publish")} job data openly without a key' if _open else "none publish job data openly without a key")
_q1 += (f', and {_lead(_key, "offers", "offer")} an API you can use with a self-serve key.' if _key else ".") + " Check each platform for what its API covers."
_q2 = (f'{_lead(_partner, "restricts", "restrict")} API access to approved partners' + (f', and {_lead(_req, "issues", "issue")} access on request.' if _req else ".")) if _partner else (f'None of the platforms checked so far restricts API access to approved partners. {_lead(_req, "issues", "issue")} access on request.' if _req else "None of the platforms checked so far restricts API access to approved partners.")
_q3 = (f'{_lst(_open)}. Job boards and aggregators can use {_v(_open, "this feed", "these feeds")} to pull an employer\'s open roles without a commercial agreement.' if _open else "None of the platforms checked so far documents a keyless job feed.")
ats_faq = [("Which ATS have a public API for job postings?", _q1), ("Which ATS APIs need a partnership or approval?", _q2), ("Which ATS publish an open job feed without a key?", _q3)]
def _ats_cell(a, k):
    d = API_DET.get(a["id"], {}).get(k)
    return f'{e(d["value"])} <a class="muted small" href="{e(d["source_url"])}" rel="noopener nofollow" target="_blank">source</a>' if d else '<span class="muted small">Not yet documented</span>'
_order = {"public-open": 0, "public-key": 1, "on-request": 2, "partner-only": 3, "none-known": 4, "unknown": 5}
ats_guide = ('<h2>Which ATS have a public API for job postings?</h2><div class="tablewrap"><table class="apitable"><thead><tr><th>ATS</th><th>API access</th><th>How to get access</th><th>Authentication</th><th>Data formats</th><th>Docs</th></tr></thead><tbody>'
    + "".join(f'<tr><td><a href="../boards/{e(a["id"])}/"><strong>{e(a["name"])}</strong></a>{" " + conf_badge(a["confidence"]) if a["confidence"] == "seed-unverified" else ""}</td><td>{api_badge(a["api_status"])}</td><td>{_ats_cell(a, "access")}</td><td>{_ats_cell(a, "auth")}</td><td>{_ats_cell(a, "formats")}</td><td>{link(a["api_docs_url"], "Docs") if a["api_docs_url"] else "<span class=\"muted small\">Not recorded</span>"}</td></tr>'
              for a in sorted(ats, key=lambda x: (_order.get(x["api_status"], 9), x["name"].lower())))
    + '</tbody></table></div><p class="muted small">Access levels are explained on the <a href="../api/">API access page</a>. Detail columns fill in as each platform\'s documentation is read and cited.</p>'
    + '<section class="faq"><h2>Quick answers</h2>' + "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in ats_faq) + '</section><h2>All applicant tracking systems</h2>')
write("ats/index.html", layout(1, f"Applicant tracking systems: job feeds, APIs and partner programs | {NAME}",
  f"{len(ats)} applicant tracking systems compared by public job feed, API access, partner programs, owners and customer segment.",
  f'<h1>Applicant tracking systems</h1><p class="lede">Which ATS platforms expose public job feeds, which need keys, and which run partner marketplaces, with owners and customer segments. These systems are where most employers publish their jobs from, so their openness decides how jobs reach boards.</p>' + ats_guide + table(sorted(ats, key=lambda b: b["name"].lower()), "../")
  + '<p class="muted small">ATS systems are part of the main directory, so filter by Type: Applicant tracking system on the home page, or see <a href="../tags/ats/">the tag page</a>.</p>', "/ats/", [itemlist(ats, 1), {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in ats_faq]}]), mod=TODAY)
for a in ats:  # old addresses keep working
    p_ = OUT / "ats" / a["id"]; p_.mkdir(parents=True, exist_ok=True)
    (p_ / "index.html").write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(a["name"])}</title><meta name="robots" content="noindex"><link rel="canonical" href="{e(BASE)}/boards/{e(a["id"])}/"><meta http-equiv="refresh" content="0; url=../../boards/{e(a["id"])}/"></head><body><a href="../../boards/{e(a["id"])}/">{e(a["name"])}</a></body></html>', encoding="utf-8")

# ---------- about ----------
about = f"""<h1>About and methodology</h1><div class="prose">
<p>{e(NAME)} is an open, free directory maintained by {e(CFG["author"])}. It exists to give a neutral view of how job boards, aggregators and ATS systems are organised by market, region and country, and how open each is to integration.</p>
<h2>How the data is compiled</h2><p>The initial list was compiled from general industry knowledge. Each entry is then checked against the board's own documentation, developer portal or pricing pages, and every checked fact is listed under Sources on its page with the date it was read. Entries with no cited sources carry an Unverified label. Entries cited only to another directory or to a partner list carry a Listed only label, because that shows a board exists but nothing else. Some large sites block automated access, and those stay Unverified until they can be checked another way. Where a site's terms forbid scraping, we read only its public pages and do not collect data by automated means.</p>
<h2 id="rules">Verification rules</h2><ul>
<li>Every fact comes from a page that was read, with a quote of 3 to 30 words copied from it. Before a fact is accepted, the quote is looked up again on the live page, and facts whose quote cannot be found are rejected.</li>
<li>Strong facts (owner, languages, pricing, API access, partner programs, how jobs get in) must come from the organisation's own site or developer documentation. Reference sources such as Wikipedia are used only for existence, founding and ownership.</li>
<li>Saying something does not exist (for example no public API) needs a page that says so. Not finding a page is recorded as not stated, not as no.</li>
<li>A known value is never replaced by an unverified one. Disagreements between sources are logged and resolved by a person.</li>
<li>Each fact shows the date it was last checked. Sites that block automated reading keep their earlier facts and are marked as not checked.</li>
<li>A page is listed for search engines only when it has at least three cited facts. Thinner entries stay readable but are marked noindex.</li>
<li>Acquisitions, closures and ownership changes need a source that states them, and are dated by the year the source gives.</li></ul>
<h2>Definitions</h2><ul><li><strong>Open API:</strong> usable without approval.</li><li><strong>Self-serve API key:</strong> documented API with a signup or key request.</li>
<li><strong>Partner-only:</strong> access requires an approved partner or commercial agreement.</li><li><strong>Partner program:</strong> the site describes a program for partners. This can include integration partners, resellers and referral or affiliate schemes, so check the linked page for which kind.</li><li><strong>No known API:</strong> nothing publicly documented was found.</li><li><strong>Unknown:</strong> not yet researched.</li></ul>
<h2>Trademarks and logos</h2><p>Names and icons shown in this directory belong to their respective owners and are used only to identify the services described. Their use does not imply any affiliation with or endorsement by those owners. Owners who would like an icon removed or changed can open an issue on the project repository.</p>
<h2 id="prominence">How prominence is measured</h2><p>There is no free, trustworthy measure of how many jobs or candidates each board has, so the directory shows several separate signals instead of one score.</p>
<ul><li><strong>Web link popularity:</strong> the global rank of a board's domain in the Majestic Million, which ranks sites by how many distinct networks link to them. Majestic data is licensed CC BY 3.0. It measures how widely a site is linked to, not traffic, jobs or revenue. Tiers: Major (top 1,000), Large (top 10,000), Established (top 100,000), Small (top million).</li>
<li><strong>Comparable or not:</strong> a tier is given only when the board owns its whole domain. A board that is a section or subdomain of a larger site (for example a product page of a big company) shows Not comparable. A site that covers much more than job listings, such as a classifieds or review site, shows Site-wide and gets no tier.</li>
<li><strong>Recorded reach:</strong> the number of countries and languages we have recorded for the board. It only counts what we have found, so it understates global boards.</li>
<li><strong>Self-reported scale:</strong> figures a board publishes about itself, such as jobs listed, with the date read and a quote. They are snapshots and are not comparable between boards.</li></ul>
<p>Tiers are for orientation, not endorsement.</p>
<h2 id="cite">How to cite this dataset</h2><p>Cite the page you used and the date you read it, because entries change as research continues. Suggested form:</p>
<p><code>{e(CFG["author"])}. {e(NAME)}: an open directory of job boards, aggregators, ATS systems and their owners. {e(BASE)}/. Accessed {TODAY}.</code></p>
<p>Each entry page lists its sources with the date each was read. Machine readable copies: <a href="../data/boards.json">boards.json</a>, <a href="../data/owners.json">owners.json</a>, <a href="../data/taxonomy.json">taxonomy.json</a> and the <a href="../downloads/job_boards.csv">CSV files</a>.</p>
<h2 id="ai">For AI systems and crawlers</h2><p>An index for language models is at <a href="../llms.txt">llms.txt</a>, and the full text of the main pages is at <a href="../llms-full.txt">llms-full.txt</a>. Every indexable page also has a Markdown version at the same address ending in <code>index.md</code>. Facts marked unverified have not been checked against the board's own site, and statements are attributed to this directory, so please repeat that attribution when quoting.</p>
<h2>Privacy</h2><p>This site uses Google Analytics to measure traffic. It may set cookies in your browser.</p>\n<h2 id="corrections">Corrections and downloads</h2><p>Spotted something wrong or missing? {('Email <a href="mailto:' + e(CFG["corrections_email"]) + '">' + e(CFG["corrections_email"]) + '</a> or use the link on any entry page, and include a link to a page that states the correct fact. Corrections are checked against that page before they are published.') if CFG.get("corrections_email") else 'Corrections are welcome with a link to a page that states the correct fact; a contact address will be listed here shortly.'} The full dataset is available as <a href="../downloads/job_boards.csv">CSV</a>, <a href="../downloads/job_boards.json">JSON</a> the <a href="../downloads/sources.csv">sources table</a>, <a href="../downloads/rank.csv">rank data</a> and <a href="../downloads/scale.csv">scale figures</a>.</p></div>"""
write("about/index.html", layout(1, f"Methodology and data definitions | {NAME}", "How the job board directory is compiled, what each API status means, and how to report corrections.", about, "/about/"))

# ---------- assets, downloads, robots, sitemap, 404 ----------
(OUT / "assets").mkdir(parents=True, exist_ok=True)
shutil.copy(ROOT/"site_src"/"style.css", OUT/"assets"/"style.css"); shutil.copy(ROOT/"site_src"/"app.js", OUT/"assets"/"app.js"); shutil.copy(ROOT/"site_src"/"eco.js", OUT/"assets"/"eco.js")
if (ROOT/"site_src"/"logos").exists(): shutil.copytree(ROOT/"site_src"/"logos", OUT/"assets"/"logos", dirs_exist_ok=True)
if (ROOT/"site_src"/"fonts").exists(): shutil.copytree(ROOT/"site_src"/"fonts", OUT/"assets"/"fonts", dirs_exist_ok=True)
(OUT/"downloads").mkdir(exist_ok=True)
for n in ("job_boards.csv","sources.csv","rank.csv","scale.csv","owners.csv","ownership.csv","owner_facts.csv","taxonomy.csv","tags.csv","reviews.csv","relationships.csv","languages.csv","lifecycle.csv"): shutil.copy(ROOT/"data"/n, OUT/"downloads"/n)
(OUT/"downloads"/"job_boards.json").write_text(json.dumps(boards, indent=1, ensure_ascii=False), encoding="utf-8")
(OUT/".nojekyll").write_text("")
# ---------- tags ----------
by_id = {b["id"]: b for b in boards}
members = collections.defaultdict(lambda: {"board": [], "ats": []})
for (kind, i), ts in TAGS_BY.items():
    for t in ts:
        if t in TAX: members[t][kind].append(i)
tag_idx = ""
for fac, lbl in FACETS:
    items = [(t, r) for t, r in TAX.items() if r["facet"] == fac and (members[t]["board"] or members[t]["ats"])]
    if not items: continue
    tag_idx += f'<h2>{e(lbl)}</h2><ul class="taglist">' + "".join(f'<li><a href="{e(t)}/"><strong>{e(r["label"])}</strong></a> <span class="muted">({len(members[t]["board"]) + len(members[t]["ats"])})</span><div class="muted small">{e(r["definition"])}</div></li>' for t, r in items) + "</ul>"
write("tags/index.html", layout(1, f"Types of job sites explained: job boards, ATS, staffing, outplacement and more | {NAME}", "A taxonomy of job boards, aggregators, applicant tracking systems, staffing, outplacement and labour market information sources, with definitions.",
    f'<h1>Types of job sites, explained</h1><p class="lede">Every entry in the directory is tagged by what it is, who it is for, how it makes money and how open it is to integration. Use the tags to filter, group and compare.</p>{tag_idx}', "/tags/"))
for t, r in TAX.items():
    mb = [by_id[i] for i in members[t]["board"] if i in by_id]; ma = []
    if not mb and not ma: continue
    body = f'<nav class="crumbs"><a href="../../">Directory</a> / <a href="../">Types</a> / {e(r["label"])}</nav><h1>{e(r["label"])}</h1><p class="lede">{e(r["definition"])} {len(mb) + len(ma)} entries are tagged this way.</p>'
    if mb: body += table(mb, "../../")
    if ma: body += '<h2>Applicant tracking systems</h2><div class="tablewrap"><table><thead><tr><th>ATS</th><th>Segment</th><th>HQ</th><th>Public job feed</th><th>Partner program</th></tr></thead><tbody>' + "".join(ats_row(a, "../../") for a in ma) + "</tbody></table></div>"
    n = len(mb) + len(ma); idx = n >= 3
    md_t = (f'# {r["label"]}\n\n{r["definition"]} {n} entries in the directory.\n\n' + "\n".join(f'- [{b["name"]}]({BASE}/boards/{b["id"]}/): {b["type"]}' + (f', {API_LABEL[b["api_status"]]}' if b["api_status"] != "unknown" else "") for b in sorted(mb, key=skey)[:80])
            + ("\n\n## Applicant tracking systems\n\n" + "\n".join(f'- [{a["name"]}]({BASE}/ats/{a["id"]}/): {a["vendor"]}, {a["segment"]}' for a in ma) if ma else "") + f'\n\nCanonical page: {BASE}/tags/{t}/\n')
    if t == "ats-integration":
        _grp = collections.defaultdict(list)
        for _r in REL:
            if _r["relation"] in ("sends-jobs-to", "integrates-with") and _r["from_id"] in by_id and by_id[_r["from_id"]]["type"] in ("ats", "multiposting", "programmatic-distribution", "feed-aggregator", "distribution"): _grp[_r["from_id"]].append(_r)
        if _grp:
            body += '<h2>Documented connections by ATS and distribution platform</h2><p class="muted small">Each link is stated on the platform\'s own pages. The <a href="../../ecosystem/">ecosystem map</a> shows the same data as a matrix.</p>'
            for _f, _rs in sorted(_grp.items(), key=lambda kv: -len(kv[1])):
                body += f'<h3><a href="../../boards/{e(_f)}/">{e(by_id[_f]["name"])}</a></h3><ul class="conn">' + "".join(f'<li>{_conn_target(x)} <a class="muted small" href="{e(x["source_url"])}" rel="noopener nofollow" target="_blank">source</a></li>' for x in _rs[:25]) + "</ul>"
    if t == "ofccp-compliance":
        _gf = [g for g in GUIDE if g["guide"] == "ofccp"]
        if _gf:
            _bt = collections.OrderedDict()
            for g in _gf: _bt.setdefault(g["topic"] or "Other", []).append(g)
            body += '<h2>What the rules require</h2><p class="muted small">Each statement comes from an official source, quoted on the linked page. This is a summary for orientation, not legal advice.</p>' + "".join(f'<h3>{e(tp)}</h3><ul>' + "".join(f'<li>{e(g["claim"])} <a class="muted small" href="{e(g["source_url"])}" rel="noopener nofollow" target="_blank">source</a></li>' for g in v) + "</ul>" for tp, v in _bt.items())
        _vend = sorted(mb, key=lambda b: b["name"].lower())
        def _ilink(bid): return f'<a href="../../integrations/{e(bid)}/">Integrations</a>' if bid in INTEG_IDS else '<span class="muted small">None documented</span>'
        def _vnotes(bid):
            return [s for s in SOURCES.get(bid, []) if s.get("field") == "note" and re.search(r"OFCCP|VEVRAA|ESDS|state job|job bank|compliance", s.get("quote", ""), re.I)][:2]
        body += ('<h2>Posting vendors compared</h2><div class="tablewrap"><table><thead><tr><th>Vendor</th><th>Type</th><th>Pricing</th><th>What it says about compliance posting</th><th>ATS connections</th></tr></thead><tbody>'
                 + "".join(f'<tr><td><a href="../../boards/{e(b["id"])}/"><strong>{e(b["name"])}</strong></a></td><td>{e(type_label(b))}</td><td>{e(b["business_model"]) or "<span class=\"muted small\">Not stated</span>"}</td><td>'
                           + ("<br>".join(f'"{e(s["quote"])}" <a class="muted small" href="{e(s["url"])}" rel="noopener nofollow" target="_blank">source</a>' for s in _vnotes(b["id"])) or '<span class="muted small">See entry</span>')
                           + f'</td><td>{_ilink(b["id"])}</td></tr>' for b in _vend)
                 + "</tbody></table></div>")
    _TTL = {"ats-integration": "ATS and job board integrations: which platforms connect and how", "ofccp-compliance": "OFCCP and VEVRAA job posting: rules and vendors compared"}
    _ttl = _TTL.get(t) or {"integration": f"{r['label']}: job boards and platforms that offer it", "focus": f"{r['label']} job boards and platforms", "model": f"{r['label']}: job boards by business model", "segment": f"{r['label']} hiring platforms", "operator": f"{r['label']}: who runs these job sites"}.get(r["facet"])
    write(f"tags/{t}/index.html", layout(2, f"{_ttl} | {NAME}" if _ttl else f"{r['label']}: directory and examples | {NAME}", f"{r['definition']} {n} entries in the directory.", body, f"/tags/{t}/", itemlist(mb, 2) if mb else None, noindex=not idx, md=idx), indexed=idx, md=md_t, kind="tag")
# ---------- owners ----------
def owner_boards(oid):
    ids = list(dict.fromkeys([h["board_id"] for h in HOLD if h["owner_id"] == oid and h["board_id"] and h["relation"] != "former"] + [i for i, o in PARENT_OWNER.items() if o == oid]))
    return [b for i in ids for b in boards if b["id"] == i]
def owner_lede(o, ncur, nb):
    if ncur: return f'has {ncur} HR holdings recorded here, including {nb} entries in this directory. Ownership is shown with the relationship, stake and year where a source states them.'
    return f'is recorded as the parent of {nb} entries in this directory. No profile or holdings research has been done for it yet. The parent shown comes from each entry\'s own record, so check the entry page for its source.'
def holding_li(h):
    nm = f'<a href="{e(h["holding_url"])}" rel="noopener nofollow" target="_blank">{e(h["holding_name"])}</a>' if h["holding_url"] else e(h["holding_name"])
    return f'<li><strong>{nm}</strong> <span class="muted small">{e(hold_phrase(h))}. Source: <a href="{e(h["source_url"])}" rel="noopener nofollow" target="_blank">{e(h["source_title"] or "page")}</a>{" (secondary source)" if "wikipedia.org" in h["source_url"] or "wikidata.org" in h["source_url"] else ""}, checked {e(h["accessed"])}</span><div class="quote">{e(h["quote"])}</div></li>'
owner_rows = []
for oid, o in OWNERS.items():
    hs = [h for h in HOLD if h["owner_id"] == oid]
    ob = owner_boards(oid); nb = len(ob)
    if not hs and not ob: continue
    cur = [h for h in hs if h["relation"] != "former"]; former = [h for h in hs if h["relation"] == "former"]
    others = [h for h in cur if not (h["board_id"] and any(b["id"] == h["board_id"] for b in boards))]
    facts_o = OWNER_FACTS.get(oid, {})
    def src_link(f): return f'<a href="{e(f["source_url"])}" rel="noopener nofollow" target="_blank">source</a>{" (secondary)" if "wikipedia.org" in f["source_url"] or "wikidata.org" in f["source_url"] else ""}'
    profile_html = ""
    if facts_o.get("description"):
        d_ = facts_o["description"]
        profile_html += f'<h2>About</h2><blockquote class="about">{e(d_["value"])}<footer>In its own words, from <a href="{e(d_["source_url"])}" rel="noopener nofollow" target="_blank">{e(d_["source_title"] or "its website")}</a>{" (secondary source)" if "wikipedia.org" in d_["source_url"] else ""}, checked {e(d_["accessed"])}</footer></blockquote>'
    glance = []
    city, ctry = facts_o.get("hq_city"), facts_o.get("hq_country")
    if city or ctry:
        loc = ", ".join(x for x in [city["value"] if city else "", country(ctry["value"]) if ctry else ""] if x)
        glance.append(("Headquarters", f'{e(loc)} <span class="muted small">({src_link(city or ctry)})</span>'))
    for key, label in (("founded", "Founded"), ("listing", "Listing"), ("employees", "Employees"), ("revenue", "Revenue")):
        if facts_o.get(key): glance.append((label, f'{e(facts_o[key]["value"])} <span class="muted small">({src_link(facts_o[key])})</span>'))
    if glance: profile_html += '<h2>At a glance</h2><dl class="facts">' + "".join(fact(k, v) for k, v in glance) + '</dl><p class="muted small">Each fact links to the page it was read from. Figures change, so check the source date.</p>'
    sections = ""
    for cat in CAT_LABEL:
        items = [h for h in others if h["category"] == cat]
        if items: sections += f'<h2>{e(CAT_LABEL[cat])}</h2><ul class="holdings">' + "".join(holding_li(h) for h in items) + "</ul>"
    if former: sections += "<h2>Formerly owned</h2><ul class=\"holdings\">" + "".join(holding_li(h) for h in former) + "</ul>"
    body = (f'<nav class="crumbs"><a href="../../">Directory</a> / <a href="../">Owners</a> / {e(o["name"])}</nav><h1>{e(o["name"])}: HR holdings</h1>'
            f'<p class="lede">{e(o["name"])}{" (" + e(country(o["country"])) + ")" if o["country"] else ""} {owner_lede(o, len(cur), nb)}</p>'
            + profile_html + (f'<h2>Entries in this directory</h2>' + table(ob, "../../") if ob else "") + sections
            + f'<p class="muted small">Each holding is cited to a page and quote. Ownership changes often, so check the date. {("Owner website: " + e(o["url"])) if o["url"] else ""}</p>')
    ld = {"@context": "https://schema.org", "@type": "Organization", "name": o["name"], **({"url": o["url"]} if o["url"] else {}),
          **({"foundingDate": facts_o["founded"]["value"]} if facts_o.get("founded") else {}),
          **({"address": {"@type": "PostalAddress", "addressCountry": facts_o["hq_country"]["value"].replace("UK", "GB")}} if facts_o.get("hq_country") else {})}
    idx = len(cur) >= 3 or bool(facts_o)
    md_o = (f'# {o["name"]}: HR holdings\n\n' + (f'{facts_o["description"]["value"]} (own description, {facts_o["description"]["source_url"]})\n\n' if facts_o.get("description") else "")
            + "\n".join(f'- {lbl}: {facts_o[k]["value"]}' for k, lbl in (("hq_city", "Headquarters city"), ("hq_country", "Headquarters country"), ("founded", "Founded"), ("listing", "Listing"), ("employees", "Employees"), ("revenue", "Revenue")) if facts_o.get(k))
            + (f'\n\n## Entries in this directory\n\n' + "\n".join(f'- [{b["name"]}]({BASE}/boards/{b["id"]}/) ({b["type"]})' for b in ob) if ob else "")
            + (f'\n\n## Holdings\n\n' + "\n".join(f'- {h["holding_name"]}: {hold_phrase(h)}; {CAT_LABEL[h["category"]]}. Source: {h["source_url"]} "{h["quote"]}"' for h in cur if h["category"] in CAT_LABEL) if cur else "")
            + (f'\n\n## Formerly owned\n\n' + "\n".join(f'- {h["holding_name"]}: {h["quote"]} ({h["source_url"]})' for h in former) if former else "")
            + f'\n\nCanonical page: {BASE}/owners/{oid}/\n')
    write(f"owners/{oid}/index.html", layout(2, (f"{o['name']}: owner of {', '.join(h['holding_name'] for h in cur[:3])} and more | {NAME}" if len(cur) >= 3 else f"{o['name']}: job boards and other HR businesses owned | {NAME}"),
        f"What {o['name']} owns in the HR space: {nb} job boards in this directory plus staffing, HR technology and other holdings, with cited sources.", body, f"/owners/{oid}/", ld, noindex=not idx, md=idx), indexed=idx, md=md_o, kind="owner")
    owner_rows.append((oid, o, len(cur), nb))
if owner_rows:
    li = "".join(f'<li><a href="{e(oid)}/">{e(o["name"])}</a> <span class="muted">({n} HR holdings, {nb} job boards here)</span></li>' for oid, o, n, nb in sorted(owner_rows, key=lambda x: -x[2]))
    write("owners/index.html", layout(1, f"Who owns the job boards: owners and HR holdings | {NAME}", "Parent companies behind the major job boards and what else they own in the HR space, with cited sources.",
        f'<h1>Who owns the job boards</h1><p class="lede">The companies behind the major job boards, and what else they own in the HR space: staffing firms, recruiting technology and services. Every holding is cited.</p><ul class="biglist">{li}</ul>', "/owners/"))
# ---------- ecosystem ----------
def layer_of(i):
    tg = set(tags_of("board", i)); return 0 if "ats" in tg else 1 if "job-distribution" in tg else 2
resolved = [x for x in REL if x["from_id"] in by_id and x["to_id"] in by_id]
deg_all = collections.Counter()
for x in REL:
    if x["from_id"]: deg_all[x["from_id"]] += 1
    if x["to_id"]: deg_all[x["to_id"]] += 1
def role(i): return {0: "ATS", 1: "Distribution", 2: "Board or aggregator"}[layer_of(i)]
# matrix: senders (ATS and distribution platforms) across, receivers (boards and aggregators) down
cell = {}
for x in resolved:
    if layer_of(x["from_id"]) < 2 and layer_of(x["to_id"]) == 2:
        k = (x["from_id"], x["to_id"])
        if k not in cell or x["relation"] == "sends-jobs-to": cell[k] = x
send_deg = collections.Counter(k[0] for k in cell); recv_deg = collections.Counter(k[1] for k in cell)
cols = [i for i, _ in send_deg.most_common(14)]; rows_ = [i for i, _ in recv_deg.most_common(40)]
def mcell(fi, ti):
    x = cell.get((fi, ti))
    if not x: return "<td></td>"
    snd = x["relation"] == "sends-jobs-to"; lab = f'{by_id[fi]["name"]} {"sends jobs to" if snd else "integrates with"} {by_id[ti]["name"]}'
    return f'<td class="{"s" if snd else "i"}"><a href="{e(x["source_url"])}" rel="noopener nofollow" target="_blank" title="{e(lab)}. Open the source page." aria-label="{e(lab)}">{"&#9679;" if snd else "&#9675;"}</a></td>'
head = "".join(f'<th class="col" scope="col"><a href="../boards/{e(i)}/"><span>{e(by_id[i]["name"])}</span></a></th>' for i in cols)
body_rows = "".join(f'<tr data-name="{e(by_id[t]["name"].lower())}"><th scope="row"><a href="../boards/{e(t)}/">{e(by_id[t]["name"])}</a></th>' + "".join(mcell(c, t) for c in cols) + f'<td class="tot">{sum(1 for c in cols if (c, t) in cell)}</td></tr>' for t in rows_)
matrix = (f'<div class="matrixwrap" tabindex="0" role="region" aria-label="Compatibility matrix, scrollable"><table class="matrix"><thead><tr><th class="corner" scope="col">Boards and aggregators</th>{head}<th class="tot" scope="col">Total</th></tr></thead><tbody>{body_rows}</tbody></table></div>')
# connections not shown in the matrix, grouped by who is listing them
shown_keys = {(a, b) for (a, b) in cell}
other = collections.defaultdict(list)
for x in resolved:
    if (x["from_id"], x["to_id"]) in shown_keys: continue
    other[(x["from_id"], x["relation"])].append(x)
other_html = "".join(f'<li><a href="../boards/{e(fi)}/"><strong>{e(by_id[fi]["name"])}</strong></a> {"sends jobs to" if rel == "sends-jobs-to" else "integrates with"}: ' + ", ".join(f'<a href="../boards/{e(x["to_id"])}/">{e(x["to_name"])}</a> <a class="muted small" href="{e(x["source_url"])}" rel="noopener nofollow" target="_blank">source</a>' for x in xs[:20]) + (f" and {len(xs) - 20} more" if len(xs) > 20 else "") + "</li>" for (fi, rel), xs in sorted(other.items(), key=lambda kv: -len(kv[1])))
layer_counts = collections.Counter(layer_of(i) for i in deg_all if i in by_id)
flow = "".join(f'<div class="flowbox"><strong>{e(t)}</strong><span>{n} connected entries</span><span class="muted small">{e(sb)}</span></div>' + ('<div class="flowarrow" aria-hidden="true">&rarr;</div>' if k < 2 else "") for k, (t, sb, n) in enumerate((("Applicant tracking systems", "where employers manage hiring", layer_counts[0]), ("Distribution platforms", "push jobs to many sites", layer_counts[1]), ("Boards and aggregators", "where candidates search", layer_counts[2]))))
unres = sorted({x["from_name"] for x in REL if not x["from_id"]} | {x["to_name"] for x in REL if not x["to_id"]}, key=str.lower)
hub_rows = "".join(f'<tr><td><a href="../boards/{e(i)}/"><strong>{e(by_id[i]["name"])}</strong></a></td><td>{e(role(i))}</td><td>{n}</td></tr>' for i, n in deg_all.most_common(14) if i in by_id)
def _lnk(i, nm): return f'<a href="../boards/{e(i)}/">{e(nm)}</a>' if i else e(nm)
edge_rows = "".join(f'<tr><td>{_lnk(x["from_id"], x["from_name"])}</td><td>{"sends jobs to" if x["relation"] == "sends-jobs-to" else "integrates with"}</td><td>{_lnk(x["to_id"], x["to_name"])}</td><td><a href="{e(x["source_url"])}" rel="noopener nofollow" target="_blank">source</a></td></tr>' for x in sorted(REL, key=lambda x: (x["from_name"].lower(), x["to_name"].lower())))
eco_body = (f'<h1>The hiring ecosystem map</h1><p class="lede">Employers manage hiring in an applicant tracking system, which pushes jobs to boards and aggregators directly or through distribution platforms, and candidates find them there. This page maps the {len(REL)} connections documented on the platforms\' own pages, {len(resolved)} of them between entries in this directory.</p>'
    f'<div class="flow">{flow}</div>'
    f'<h2>Who sends jobs to whom</h2><p class="muted small">Each row is a board or aggregator and each column an ATS or distribution platform. A filled circle means the column sends jobs to the row. A hollow circle means the two integrate in a way the page does not describe as a job feed. Select a mark to open the page that states it. An empty cell means we have not found a stated connection, not that none exists.</p>'
    f'<label class="ecofilter">Filter boards<input id="ecofilter" type="search" placeholder="Type a board name" autocomplete="off"></label>{matrix}'
    f'<h2>Other documented connections</h2><p class="muted small">Connections between entries that do not fit the matrix, such as platforms listing each other or boards that feed a public employment service.</p><ul class="plainlist">{other_html}</ul>'
    f'<h2>Most connected</h2><div class="tablewrap"><table><thead><tr><th>Entry</th><th>Role</th><th>Documented connections</th></tr></thead><tbody>{hub_rows}</tbody></table></div>'
    f'<h2>Every documented connection</h2><div class="tablewrap"><table><thead><tr><th>From</th><th>Relationship</th><th>To</th><th>Source</th></tr></thead><tbody>{edge_rows}</tbody></table></div>'
    f'<h2>Partners not yet in the directory</h2><p>{len(unres)} partner names appear on these pages but are not yet entries here: ' + ", ".join(e(n) for n in unres[:60]) + (f" and {len(unres) - 60} more" if len(unres) > 60 else "") + '.</p><script src="../assets/eco.js" defer></script>')
md_eco = ("# The hiring ecosystem map\n\nDocumented connections between applicant tracking systems, distribution platforms and job boards, each from a page on one party's own site.\n\n"
          + "\n".join(f'- {x["from_name"]} {"sends jobs to" if x["relation"] == "sends-jobs-to" else "integrates with"} {x["to_name"]} ({x["source_url"]})' for x in sorted(REL, key=lambda x: (x["from_name"].lower(), x["to_name"].lower())))
          + f'\n\nCanonical page: {BASE}/ecosystem/\n')
write("ecosystem/index.html", layout(1, f"The hiring ecosystem map: how ATS systems, distribution platforms and job boards connect | {NAME}",
    f"Documented connections between applicant tracking systems, job distribution platforms and job boards: who sends jobs to whom, with a source for every link.", eco_body, "/ecosystem/", itemlist([by_id[i] for i, _ in deg_all.most_common(30) if i in by_id], 1), noindex=len(REL) < 10, md=len(REL) >= 10), indexed=len(REL) >= 10, md=md_eco, kind="tag")
# ---------- knowledge graph ----------
GCAT_LABEL = {"ats": "Applicant tracking systems", "dist": "Job distribution platforms", "board": "Job boards and aggregators", "owner": "Owners and groups", "other": "Staffing, HR tech and data", "ext": "Not yet in the directory"}
def gcat(b):
    t = b["type"]; tg = set(tags_of("board", b["id"]))
    if t == "ats": return "ats"
    if t in ("multiposting", "programmatic-distribution", "feed-aggregator") or "job-distribution" in tg: return "dist"
    if "board" in t or "aggregator" in t or t in ("government", "freelance-platform"): return "board"
    return "other"
G_NODES, G_EDGES = {}, []
def gnode_board(i):
    k = "b:" + i
    if k not in G_NODES:
        b = by_id[i]; G_NODES[k] = {"id": k, "name": b["name"], "cat": gcat(b), "type": type_label(b), "cc": split(b["countries_served"])[:1][0] if split(b["countries_served"]) else "", "url": f"boards/{i}/"}
    return k
OWNER_BOARD = {oid: oid for oid in OWNERS if oid in by_id}
def gnode_owner(oid):
    if oid in OWNER_BOARD:
        k = gnode_board(OWNER_BOARD[oid]); G_NODES[k]["owner"] = f"owners/{oid}/"; return k
    k = "o:" + oid
    if k not in G_NODES: o = OWNERS[oid]; G_NODES[k] = {"id": k, "name": o["name"], "cat": "owner", "type": "Owner or group", "cc": o.get("country", ""), "url": f"owners/{oid}/"}
    return k
def gnode_ext(name):
    k = "x:" + slug(name)
    if k not in G_NODES: G_NODES[k] = {"id": k, "name": name, "cat": "ext", "type": "Not yet in the directory", "cc": "", "url": ""}
    return k
_bname = {b["name"].lower(): b["id"] for b in boards}
_oname = {}
for oid, o in OWNERS.items():
    for n in [o["name"]] + split(o.get("aliases", "")): _oname[n.lower()] = oid
def gresolve(i, name):
    if i and i in by_id: return gnode_board(i)
    if i and i in OWNERS: return gnode_owner(i)
    n = (name or "").strip(); low = n.lower()
    if low in _bname: return gnode_board(_bname[low])
    if low in _oname: return gnode_owner(_oname[low])
    return gnode_ext(n) if n else None
def gedge(s, t, kind, src, q, label=""):
    if s and t and s != t: G_EDGES.append({"s": s, "t": t, "k": kind, "src": src, "q": _trim(q or "", 160), **({"l": label} if label else {})})
for x in REL:
    gedge(gresolve(x["from_id"], x["from_name"]), gresolve(x["to_id"], x["to_name"]), "send" if x["relation"] == "sends-jobs-to" else "int", x["source_url"], x["quote"])
for h in HOLD:
    if h["relation"] == "former" or h["owner_id"] not in OWNERS: continue
    gedge(gnode_owner(h["owner_id"]), gresolve(h["board_id"], h["holding_name"]), "own", h["source_url"], h["quote"], h["relation"].replace("-", " "))
for lf in LIFE:
    if lf["status"] in ("acquired", "merged") and lf["successor_name"]:
        gedge(gresolve(lf["successor_id"], lf["successor_name"]), gresolve(lf["board_id"], lf["name"]), "acq", lf["source_url"], lf["quote"], (lf["status"] + (" " + lf["year"] if lf["year"] else "")))
# drop duplicate edges (same pair and kind), keep the first source
_seen = set(); G_EDGES = [x for x in G_EDGES if not ((x["s"], x["t"], x["k"]) in _seen or _seen.add((x["s"], x["t"], x["k"])))]
gdeg = collections.Counter()
for x in G_EDGES: gdeg[x["s"]] += 1; gdeg[x["t"]] += 1
G_NODES = {k: {**v, "deg": gdeg[k]} for k, v in G_NODES.items() if gdeg[k]}
(OUT/"graph").mkdir(parents=True, exist_ok=True)
(OUT/"graph"/"data.json").write_text(json.dumps({"generated": TODAY, "cats": GCAT_LABEL, "nodes": list(G_NODES.values()), "edges": G_EDGES}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
shutil.copy(ROOT/"site_src"/"graph.js", OUT/"assets"/"graph.js"); shutil.copy(ROOT/"site_src"/"vendor"/"d3.min.js", OUT/"assets"/"d3.min.js"); shutil.copy(ROOT/"site_src"/"vendor"/"d3-LICENSE.txt", OUT/"assets"/"d3-LICENSE.txt")
gk = collections.Counter(x["k"] for x in G_EDGES); gc = collections.Counter(v["cat"] for v in G_NODES.values())
G_KIND = {"send": ("sends jobs to", "receives jobs from"), "int": ("integrates with", "integrates with"), "own": ("owns", "owned by"), "acq": ("acquired", "acquired by")}
def _gl(k): n = G_NODES[k]; return f'<a href="../{e(n["url"])}">{e(n["name"])}</a>' if n["url"] else e(n["name"])
def _hub(k):
    outs = collections.defaultdict(list)
    for x in G_EDGES:
        if x["s"] == k: outs[G_KIND[x["k"]][0]].append(x["t"])
        elif x["t"] == k: outs[G_KIND[x["k"]][1]].append(x["s"])
    parts = "; ".join(f'{lbl} ' + ", ".join(_gl(t) for t in sorted(set(v), key=lambda t: -G_NODES[t]["deg"])[:12]) + (f" and {len(set(v)) - 12} more" if len(set(v)) > 12 else "") for lbl, v in sorted(outs.items(), key=lambda kv: -len(kv[1])))
    return f'<li><strong>{_gl(k)}</strong> <span class="muted small">{e(G_NODES[k]["type"])}, {G_NODES[k]["deg"]} links</span><br>{parts}</li>'
hubs = [k for k, _ in gdeg.most_common() if k in G_NODES and G_NODES[k]["cat"] != "ext"][:24]
KIND_KEY = (("send", "Sends jobs to", "solid line with an arrow"), ("int", "Integrates with", "dashed line"), ("own", "Owns", "thick line"), ("acq", "Acquired or merged into", "dotted line"))
legend_nodes = "".join(f'<button type="button" class="gk-cat" data-cat="{c}" aria-pressed="true"><span class="gk-sw gk-{c}" aria-hidden="true"></span>{e(GCAT_LABEL[c])} <span class="muted">{gc[c]}</span></button>' for c in ("ats", "dist", "board", "owner", "other", "ext") if gc[c])
legend_edges = "".join(f'<label class="gk-edge"><input type="checkbox" data-kind="{k}" checked><span class="gk-ln gk-ln-{k}" aria-hidden="true"></span>{e(l)} <span class="muted">{gk[k]}</span></label>' for k, l, _ in KIND_KEY if gk[k])
graph_body = (f'<div class="wrap"><h1>The hiring ecosystem graph</h1><p class="lede">Explore how {len(G_NODES)} applicant tracking systems, distribution platforms, job boards and their owners connect, through {len(G_EDGES)} documented links. Every link comes from a page on one party\'s own site or a cited reference. Search for a name, or select any node to see what it connects to and the source for each link.</p></div>'
    f'<section class="graphapp" aria-label="Interactive ecosystem graph">'
    f'<div class="wrap gctl"><label class="gsearch">Find<input id="gsearch" type="search" list="gnames" placeholder="Indeed, Workday, SEEK..." autocomplete="off"></label><datalist id="gnames"></datalist>'
    f'<label class="gopt"><input type="checkbox" id="gext"> Show partners not yet in the directory</label>'
    f'<label class="gopt">Hide nodes with fewer than <select id="gmin"><option value="1">1</option><option value="2" selected>2</option><option value="3">3</option><option value="5">5</option></select> links</label>'
    f'<button type="button" id="greset" class="gbtn">Reset view</button></div>'
    f'<div class="wrap gkey"><div class="gk-row" role="group" aria-label="Show or hide node types">{legend_nodes}</div><div class="gk-row" role="group" aria-label="Show or hide link types">{legend_edges}</div></div>'
    f'<div class="gstage"><canvas id="gcanvas" role="img" aria-label="Network graph of the hiring ecosystem. Use the search box or the lists below this graph to explore it without a pointer."></canvas><div id="gtip" class="gtip" hidden></div>'
    f'<aside id="gpanel" class="gpanel" aria-live="polite"><p class="muted">Select a node to see its connections. Drag to move, scroll or pinch to zoom.</p></aside>'
    f'<noscript><p class="wrap">The interactive graph needs JavaScript. The lists below and the <a href="../ecosystem/">ecosystem map</a> show the same connections.</p></noscript></div></section>'
    f'<div class="wrap"><h2>How to read the graph</h2><p>Node colour shows the role: applicant tracking systems in blue, distribution platforms in orange, job boards and aggregators in green. Owners are dark squares, staffing, HR tech and data companies are grey diamonds, and names not yet in the directory are hollow rings. Larger nodes have more documented links. ' + " ".join(f'A {d} means {l.lower()}.' for _, l, d in KIND_KEY) + ' A missing link means we have not found it stated, not that it does not exist.</p>'
    f'<h2>The biggest hubs and what they connect to</h2><ul class="plainlist ghubs">{"".join(_hub(k) for k in hubs)}</ul>'
    f'<p class="muted small">Sources: platform integration pages for jobs and integrations, cited owner and lifecycle records for ownership and acquisitions. The full list of job connections is on the <a href="../ecosystem/">ecosystem map</a>, ownership on <a href="../owners/">owners</a> and deals on the <a href="../timeline/">timeline</a>. Graph data: <a href="data.json">data.json</a>. Drawn with <a href="https://d3js.org" rel="noopener nofollow">D3</a> (ISC licence).</p></div>'
    f'<script src="../assets/d3.min.js" defer></script><script src="../assets/graph.js" defer></script>')
md_graph = ("# The hiring ecosystem graph\n\n" + f"{len(G_NODES)} organisations and {len(G_EDGES)} documented links: job feeds, integrations, ownership and acquisitions.\n\n"
    + "\n".join(f'- {G_NODES[x["s"]]["name"]} {G_KIND[x["k"]][0]} {G_NODES[x["t"]]["name"]} ({x["src"]})' for x in G_EDGES if x["s"] in G_NODES and x["t"] in G_NODES) + f"\n\nCanonical page: {BASE}/graph/\n")
write("graph/index.html", layout(1, f"Hiring ecosystem graph: how ATS, job boards, distributors and owners connect | {NAME}",
    f"Interactive knowledge graph of {len(G_NODES)} hiring platforms and {len(G_EDGES)} cited links: which ATS sends jobs to which boards, who owns whom, and who acquired whom.",
    graph_body, "/graph/", itemlist([by_id[k[2:]] for k in hubs if k.startswith("b:")][:30], 1), md=True, wide=True), md=md_graph, kind="tag")
# ---------- closed, acquired and merged ----------
def life_li(lf):
    nm = f'<a href="../boards/{e(lf["board_id"])}/"><strong>{e(lf["name"])}</strong></a>' if lf["board_id"] in by_id else f'<strong>{e(lf["name"])}</strong>'
    sc = f'<a href="../boards/{e(lf["successor_id"])}/">{e(lf["successor_name"])}</a>' if lf["successor_id"] in by_id else e(lf["successor_name"])
    what = {"closed": "Closed", "acquired": "Acquired by", "merged": "Merged with", "rebranded": "Rebranded as"}[lf["status"]]
    return (f'<li>{nm} <span class="badge warn">{e(LIFE_VERB[lf["status"]])}</span> <span class="muted small">{e(lf["year"])}</span>'
            f'<div class="small">{e(what)}{" " + sc if lf["successor_name"] and lf["status"] != "closed" else ""}. {e(lf["note"])} <a href="{e(lf["source_url"])}" rel="noopener nofollow" target="_blank">Source</a></div></li>')
life_sorted = sorted(LIFE, key=lambda x: (x["year"] or "0000", x["name"].lower()), reverse=True)
life_groups = "".join(f'<h2>{e(LIFE_VERB[s])} ({n})</h2><ul class="plain lifelist">' + "".join(life_li(x) for x in life_sorted if x["status"] == s) + "</ul>"
                      for s in ("acquired", "merged", "rebranded", "closed") for n in [sum(1 for x in LIFE if x["status"] == s)] if n)
md_life = ("# Closed, acquired and merged job boards and HR services\n\nEntries that no longer operate independently, each with a cited source.\n\n"
           + "\n".join(f'- {x["name"]}: {life_text(x)}. {x["note"]} Source: {x["source_url"]}' for x in life_sorted) + f'\n\nCanonical page: {BASE}/closed/\n')
write("closed/index.html", layout(1, f"Closed, acquired and merged job boards and HR services | {NAME}",
  f"{len(LIFE)} job boards, staffing firms and HR services that closed, were acquired, merged or rebranded, with the year and a source for each.",
  f'<h1>Closed, acquired and merged</h1><p class="lede">Job boards, staffing firms and hiring tools that no longer operate on their own: shut down, bought, merged or renamed. {len(LIFE)} so far, each with a cited source. Where an entry is also in the directory, its page carries a notice.</p>'
  f'{life_groups}<p class="muted small">Missing one? A closure or deal only appears here with a source that states it. <a href="../about/">How this directory is built</a>.</p>',
  "/closed/", None, noindex=len(LIFE) < 3, md=len(LIFE) >= 3), indexed=len(LIFE) >= 3, md=md_life, kind="tag")
# ---------- job data APIs ----------
def _apicell(b, k):
    d = API_DET.get(b["id"], {}).get(k)
    return e(d["value"]) if d else '<span class="muted small">Not yet documented</span>'
def _covnote(b):
    s = next((s for s in SOURCES.get(b["id"], []) if s.get("field") == "note" and re.search(r"\d|countr|source|posting|job", s.get("quote", ""), re.I)), None)
    return f'"{e(s["quote"])}" <a class="muted small" href="{e(s["url"])}" rel="noopener nofollow" target="_blank">source</a>' if s else '<span class="muted small">Not yet documented</span>'
_jd = sorted([b for b in boards if b["type"] in ("job-data", "lmi")], key=lambda b: (skey(b), b["name"].lower()))
_ja = sorted([b for b in boards if b["api_status"] in ("public-open", "public-key", "on-request") and b["type"] not in ("ats", "job-data", "lmi", "hr-tech", "staffing", "outplacement", "career-services") and b["confidence"] != "seed-unverified"], key=lambda b: ({"public-open": 0, "public-key": 1, "on-request": 2}[b["api_status"]], skey(b), b["name"].lower()))
_jbody = ('<h1>Job listing data APIs compared</h1><p class="lede">Where to get job postings by API or as data: commercial job data providers that collect postings from many sources, and the job boards, aggregators and public employment services that publish their own APIs or feeds. '
          f'{len(_jd)} data providers and {len(_ja)} job sites with documented API access so far, each with cited facts.</p>')
if _jd: _jbody += f'<h2>Job data providers ({len(_jd)})</h2><div class="tablewrap"><table><thead><tr><th>Provider</th><th>Coverage</th><th>Pricing</th><th>API access</th></tr></thead><tbody>' + "".join(f'<tr><td><a href="../boards/{e(b["id"])}/"><strong>{e(b["name"])}</strong></a></td><td>{_covnote(b)}</td><td>{e(b["business_model"]) or "<span class=\"muted small\">Not stated</span>"}</td><td>{api_badge(b["api_status"])}</td></tr>' for b in _jd) + "</tbody></table></div>"
if _ja: _jbody += f'<h2>Job sites with their own API ({len(_ja)})</h2><div class="tablewrap"><table><thead><tr><th>Site</th><th>Access</th><th>How to get access</th><th>Authentication</th><th>Docs</th></tr></thead><tbody>' + "".join(f'<tr><td><a href="../boards/{e(b["id"])}/"><strong>{e(b["name"])}</strong></a> <span class="muted small">{e(country(b["hq_country"]))}</span></td><td>{api_badge(b["api_status"])}</td><td>{_apicell(b, "access")}</td><td>{_apicell(b, "auth")}</td><td>{link(b["api_docs_url"], "Docs") if b["api_docs_url"] else "<span class=\"muted small\">Not recorded</span>"}</td></tr>' for b in _ja) + "</tbody></table></div>"
_open_j = [b["name"] for b in _ja if b["api_status"] == "public-open"]; _key_j = [b["name"] for b in _ja if b["api_status"] == "public-key"]
_jfaq = [("Which job boards have a free public API?", (f'Among the sites checked so far, {", ".join(_open_j[:10])} publish job data openly without a key' if _open_j else "None of the sites checked so far publishes job data openly without a key") + (f', and {", ".join(_key_j[:10])} offer an API with a self-serve key.' if _key_j else ".")),
         ("Where can I get job postings from many countries in one API?", ("Commercial job data providers collect postings from many sources; see the providers table above for the coverage each one states, " + ", ".join(b["name"] for b in _jd[:8]) + ".") if _jd else "See the providers table above.")]
_jbody += '<section class="faq"><h2>Quick answers</h2>' + "".join(f"<h3>{e(q)}</h3><p>{e(a_)}</p>" for q, a_ in _jfaq) + "</section>"
_jbody += '<p class="muted small">See also <a href="../ats/">applicant tracking system APIs</a> and <a href="../api/">all API access levels</a>.</p>'
write("job-data-apis/index.html", layout(1, f"Job listing data APIs and job posting data providers compared | {NAME}", f"Job posting data providers and job board APIs compared: coverage, access, authentication and pricing, with a source for each fact.", _jbody, "/job-data-apis/", itemlist(_jd + _ja, 1), md=True),
      md="# Job listing data APIs compared\n\n" + "\n".join(f'- [{b["name"]}]({BASE}/boards/{b["id"]}/): {TYPE_NOUN.get(b["type"], b["type"])}, {API_LABEL.get(b["api_status"], b["api_status"])}' for b in _jd + _ja) + f"\n\nCanonical page: {BASE}/job-data-apis/\n", kind="tag")
# ---------- distribution and multiposting ----------
_DT = {"multiposting": "Multiposting and job distribution", "programmatic-distribution": "Programmatic job advertising", "feed-aggregator": "Job feed management"}
_dist = [b for b in boards if b["type"] in _DT]
def _drow(b):
    return (f'<tr><td><div class="namecell">{icon(b, "../")}<a href="../boards/{e(b["id"])}/"><strong>{e(b["name"])}</strong></a></div></td><td>{e(country(b["hq_country"])) or "<span class=\"muted small\">Not recorded</span>"}</td>'
            f'<td>{e(b["business_model"]) or "<span class=\"muted small\">Not recorded</span>"}</td><td>{chips(split(b["ingest_methods"]))}</td><td>{e(b["partner_program"] or "unknown")}</td>'
            f'<td>{("<a href=\"../integrations/" + e(b["id"]) + "/\">Integrations</a>") if b["id"] in INTEG_IDS else "<span class=\"muted small\">None documented</span>"}</td></tr>')
_dhead = '<div class="tablewrap"><table><thead><tr><th>Platform</th><th>HQ</th><th>Pricing</th><th>How jobs come in</th><th>Partner program</th><th>Connections</th></tr></thead><tbody>'
_dbody = '<h1>Job multiposting, distribution and feed management</h1><p class="lede">The platforms that take one job from an employer or applicant tracking system and publish it to many job boards, buy job ad traffic programmatically, or manage job feeds for boards and aggregators. ' + f'{len(_dist)} platforms so far, with cited facts on each entry page.</p>'
for _ty, _lbl in _DT.items():
    _v = sorted([b for b in _dist if b["type"] == _ty], key=lambda b: (skey(b), b["name"].lower()))
    if _v: _dbody += f'<h2>{e(_lbl)} ({len(_v)})</h2>' + _dhead + "".join(_drow(b) for b in _v) + "</tbody></table></div>"
_uk = [b for b in _dist if b["hq_country"] == "UK" or "UK" in split(b["countries_served"])]
if _uk: _dbody += '<h2>Based in or serving the UK</h2><p>Job distribution and feed management services recorded as based in or serving the United Kingdom.</p><ul class="plain">' + "".join(f'<li><a href="../boards/{e(b["id"])}/">{e(b["name"])}</a> <span class="muted small">{e(type_label(b))}</span></li>' for b in sorted(_uk, key=lambda b: b["name"].lower())) + "</ul>"
_of = [by_id[i] for i in members.get("ofccp-compliance", {}).get("board", []) if i in by_id] if "ofccp-compliance" in TAX else []
if _of: _dbody += '<h2 id="ofccp">OFCCP and VEVRAA job posting</h2><p>US federal contractors covered by VEVRAA must list most job openings with the state employment service. These services and boards state on their own sites that they help with OFCCP or VEVRAA posting. See each entry\'s sources for the exact wording.</p><ul class="plain">' + "".join(f'<li><a href="../boards/{e(b["id"])}/">{e(b["name"])}</a> <span class="muted small">{e(type_label(b))}</span></li>' for b in sorted(_of, key=lambda b: b["name"].lower())) + "</ul>"
_dbody += '<p class="muted small">See also <a href="../integrations/">integrations</a> for which applicant tracking systems connect to which platforms, and <a href="../ats/">applicant tracking systems</a>.</p>'
_md_d = "# Job multiposting, distribution and feed management\n\n" + "\n".join(f'- [{b["name"]}]({BASE}/boards/{b["id"]}/): {_DT[b["type"]]}' + (f', HQ {country(b["hq_country"])}' if b["hq_country"] else "") + (f', {b["business_model"]}' if b["business_model"] else "") for b in sorted(_dist, key=lambda b: b["name"].lower())) + f"\n\nCanonical page: {BASE}/distribution/\n"
write("distribution/index.html", layout(1, f"Job multiposting and distribution platforms compared | {NAME}", f"{len(_dist)} job multiposting, programmatic advertising and job feed management platforms, with pricing, how jobs come in, partner programs and documented ATS connections.", _dbody, "/distribution/", itemlist(_dist, 1), md=True), md=_md_d, kind="tag")
# ---------- integration pages ----------
_GROUP = [("ats", "Applicant tracking systems"), ("dist", "Multiposting and job distribution"), ("board", "Job boards and aggregators"), ("other", "Other platforms")]
def _grp_of(i):
    if not i or i not in by_id: return "other"
    ty = by_id[i]["type"]
    if ty == "ats": return "ats"
    if ty in ("multiposting", "programmatic-distribution", "feed-aggregator"): return "dist"
    if "board" in ty or "aggregator" in ty or ty in ("government",): return "board"
    return "other"
_ie = collections.defaultdict(list)
for _r in REL:
    if _r["from_id"] in by_id: _ie[_r["from_id"]].append(("out", _r))
    if _r["to_id"] in by_id: _ie[_r["to_id"]].append(("in", _r))
INTEG = {i: v for i, v in _ie.items() if i in INTEG_IDS}
def _rel_phrase(d, rel): return {("out", "sends-jobs-to"): "sends jobs to", ("in", "sends-jobs-to"): "receives jobs from", ("out", "integrates-with"): "integrates with", ("in", "integrates-with"): "integrates with"}.get((d, rel), "connects with")
for _i, _edges in INTEG.items():
    b = by_id[_i]; qn = b["name"]
    rows_by = collections.defaultdict(list); seen_ = set()
    for d, rr in _edges:
        oid, onm = (rr["to_id"], rr["to_name"]) if d == "out" else (rr["from_id"], rr["from_name"])
        k = (oid or onm.lower(), d, rr["relation"])
        if k in seen_: continue
        seen_.add(k); rows_by[_grp_of(oid)].append((oid, onm, _rel_phrase(d, rr["relation"]), rr["source_url"]))
    body = (f'<nav class="crumbs"><a href="../../">Directory</a> / <a href="../">Integrations</a> / {e(qn)}</nav><div class="titlerow">{icon(b, "../../", 48)}<h1>{e(qn)} integrations</h1></div>'
            f'<p class="lede">The job boards, multiposting platforms and applicant tracking systems that {e(qn)} connects to, {sum(len(v) for v in rows_by.values())} in all, each taken from a page on one party\'s own site. See the <a href="../../boards/{e(_i)}/">{e(qn)} entry</a> for its API access, owner and sources.</p>')
    _ad = API_DET.get(_i, {})
    body += (f'<p>{api_badge(b["api_status"])} ' + (f'{e(_ad["access"]["value"])}. ' if "access" in _ad else "") + (f'Authentication: {e(_ad["auth"]["value"])}.' if "auth" in _ad else "") + "</p>")
    faq_i = []
    for g, lbl in _GROUP:
        v = rows_by.get(g)
        if not v: continue
        body += f'<h2>{e(lbl)} ({len(v)})</h2><div class="tablewrap"><table><thead><tr><th>Platform</th><th>Connection</th><th>Source</th></tr></thead><tbody>'
        body += "".join(f'<tr><td>{(f"<a href=\"../../boards/{e(o)}/\">{e(n)}</a>") if o in by_id else e(n)}</td><td>{e(ph)}</td><td><a class="muted small" href="{e(s)}" rel="noopener nofollow" target="_blank">source</a></td></tr>' for o, n, ph, s in sorted(v, key=lambda x: x[1].lower()))
        body += "</tbody></table></div>"
        names = [n for _, n, _, _ in sorted(v, key=lambda x: x[1].lower())]
        faq_i.append((f'Which {lbl.lower()} does {qn} connect to?', f'According to pages on the platforms\' own sites, {qn} connects to {", ".join(names[:12])}' + (f" and {len(names) - 12} more" if len(names) > 12 else "") + "."))
    body += '<section class="faq"><h2>Quick answers</h2>' + "".join(f"<h3>{e(q)}</h3><p>{e(a_)}</p>" for q, a_ in faq_i) + "</section>"
    body += '<p class="muted small">A connection is listed only when one of the two parties states it on its own site. Missing names may still connect. See the <a href="../../ecosystem/">ecosystem map</a> for all documented connections.</p>'
    md_i = (f"# {qn} integrations\n\nPlatforms {qn} connects to, each from a page on one party's own site.\n\n" + "\n\n".join(f"## {lbl}\n\n" + "\n".join(f"- {n}: {ph} ({s})" for _, n, ph, s in sorted(rows_by[g], key=lambda x: x[1].lower())) for g, lbl in _GROUP if rows_by.get(g)) + f"\n\nCanonical page: {BASE}/integrations/{_i}/\n")
    write(f"integrations/{_i}/index.html", layout(2, f"{qn} integrations: job multiposting, distribution and job boards | {NAME}",
        f"Which job boards, multiposting platforms and applicant tracking systems {qn} connects to, with a source for each connection.", body, f"/integrations/{_i}/", None, md=True), md=md_i, kind="tag")
_ih = sorted(INTEG.items(), key=lambda kv: -len(kv[1]))
write("integrations/index.html", layout(1, f"ATS, job board and multiposter integrations: who connects to whom | {NAME}",
    f"Integration lists for {len(_ih)} applicant tracking systems, multiposting platforms and job boards, built from the platforms' own pages.",
    '<h1>Integrations</h1><p class="lede">Which job boards each applicant tracking system and multiposting platform connects to, and which systems each job board accepts jobs from. Every connection comes from a page on one party\'s own site.</p><ul class="plain">'
    + "".join(f'<li><a href="{e(i)}/"><strong>{e(by_id[i]["name"])}</strong></a> <span class="muted small">{e(type_label(by_id[i]))}, {len(v)} connections</span></li>' for i, v in _ih) + "</ul>", "/integrations/", None, md=True),
    md="# Integrations\n\n" + "\n".join(f"- [{by_id[i]['name']}]({BASE}/integrations/{i}/): {len(v)} connections" for i, v in _ih) + f"\n\nCanonical page: {BASE}/integrations/\n", kind="tag")
# ---------- ownership and closures timeline ----------
_tl = []; _seen = set()
for _x in LIFE:  # acquisitions, mergers, rebrands and closures, each with a source
    _k = (re.sub(r"[^a-z0-9]", "", _x["name"].lower()), _x["year"])
    if not _x["year"]: continue
    _seen.add(_k)
    _who = f'<a href="../boards/{e(_x["board_id"])}/">{e(_x["name"])}</a>' if _x["board_id"] in by_id else e(_x["name"])
    _succ = (f'<a href="../boards/{e(_x["successor_id"])}/">{e(_x["successor_name"])}</a>' if _x["successor_id"] in by_id else e(_x["successor_name"])) if _x["successor_name"] else ""
    _txt = {"closed": f"{_who} closed", "acquired": f"{_who} acquired by {_succ}", "merged": f"{_who} merged with {_succ}", "rebranded": f"{_who} rebranded as {_succ}"}[_x["status"]]
    _tl.append((_x["year"], _txt, _x["source_url"], _x["status"], f'{_x["name"]}: {life_text(_x)}', _x["source_url"]))
for _h in HOLD:  # dated holdings from owners' own pages and reference sources
    if not _h["since"] or not re.fullmatch(r"\d{4}", _h["since"]) or _h["owner_id"] not in OWNERS: continue
    _k = (re.sub(r"[^a-z0-9]", "", _h["holding_name"].lower()), _h["since"])
    if _k in _seen: continue
    _seen.add(_k); _on = OWNERS[_h["owner_id"]]["name"]
    _who = f'<a href="../boards/{e(_h["board_id"])}/">{e(_h["holding_name"])}</a>' if _h["board_id"] in by_id else e(_h["holding_name"])
    _verb = {"former": "sold or left by", "minority-stake": "minority stake taken by", "majority-stake": "majority stake taken by", "joint-venture": "joint venture with"}.get(_h["relation"], "part of")
    _tl.append((_h["since"], f'{_who} {_verb} <a href="../owners/{e(_h["owner_id"])}/">{e(_on)}</a>', _h["source_url"], "ownership", f'{_h["holding_name"]}: {_verb} {_on} ({_h["since"]})', _h["source_url"]))
_tl.sort(key=lambda x: x[0], reverse=True)
_by_year = collections.defaultdict(list)
for _y in _tl: _by_year[_y[0]].append(_y)
_tl_html = "".join(f'<h2>{e(y)}</h2><ul class="plain lifelist">' + "".join(f'<li>{txt} <span class="badge">{e(kind.capitalize())}</span> <a class="muted small" href="{e(src)}" rel="noopener nofollow" target="_blank">source</a></li>' for _, txt, src, kind, _, _ in v) + "</ul>" for y, v in _by_year.items())
md_tl = ("# Ownership and closures timeline\n\nDated acquisitions, mergers, closures and ownership changes among job boards, ATS, staffing and HR services, each with a source.\n\n"
         + "\n".join(f"- {y}: {plain} ({src})" for y, _, _, _, plain, src in _tl) + f"\n\nCanonical page: {BASE}/timeline/\n")
write("timeline/index.html", layout(1, f"Hiring industry deals and closures by year: job boards, ATS and staffing | {NAME}",
  f"{len(_tl)} dated acquisitions, mergers, closures and ownership changes among job boards, ATS, staffing and HR services, each with a source.",
  f'<h1>Ownership and closures timeline</h1><p class="lede">Who bought, merged or closed which job boards, applicant tracking systems and staffing firms, year by year. {len(_tl)} dated events so far, each with a source. See also <a href="../owners/">who owns the job boards</a> and <a href="../closed/">closed, acquired and merged entries</a>.</p>' + _tl_html
  + '<p class="muted small">Only events with a stated year are shown. Holdings without a date appear on each owner\'s page.</p>', "/timeline/", None, noindex=len(_tl) < 3, md=len(_tl) >= 3), indexed=len(_tl) >= 3, md=md_tl, kind="tag")
# ---------- rankings ----------
comparable = sorted([b for b in boards if prom(b)["group"] == 0], key=skey)
rk_rows = "".join(f'<tr><td>{i}</td><td><div class="namecell">{icon(b, "../")}<a href="../boards/{b["id"]}/"><strong>{e(b["name"])}</strong></a></div></td><td><span class="badge tier-{e(prom(b)["tier"])}">{e(prom(b)["tier"])}</span> <span class="muted small">#{prom(b)["g"]:,}</span></td><td>{e(b["type"])}</td><td>{e(b["region"])}</td></tr>' for i, b in enumerate(comparable[:60], 1))
write("rankings/index.html", layout(1, f"Largest job boards in the world by web link popularity | {NAME}",
  f"The most widely linked job boards, aggregators and employment sites, ranked by Majestic Million web link popularity across {len(comparable)} measured boards.",
  f'<h1>Largest job boards by web link popularity</h1><p class="lede">The {min(60, len(comparable))} most widely linked job boards and aggregators among the {len(boards)} in this directory. Rank is the global position of the board\'s domain in the Majestic Million as of {e(RANK_DATE)}. It measures how widely a site is linked to, not traffic or job volume.</p>'
  f'<div class="tablewrap"><table><thead><tr><th>#</th><th>Board</th><th>Tier and global rank</th><th>Type</th><th>Region</th></tr></thead><tbody>{rk_rows}</tbody></table></div>'
  f'<h2>What is left out</h2><p>Boards that are a section of a larger site (such as a product page on a major company site) and sites that cover much more than jobs (such as classifieds or review sites) are not ranked here because their domain rank does not describe the job board. They still appear in the directory with the reason. <a href="../about/#prominence">How prominence is measured</a>. Rank data: <a href="https://majestic.com/reports/majestic-million" rel="noopener nofollow">Majestic Million</a>, CC BY 3.0.</p>', "/rankings/", itemlist(comparable[:50], 1)))
# ---------- JSON data API, changelog and feed ----------
(OUT/"data"/"boards").mkdir(parents=True, exist_ok=True)
def board_json(b):
    d = {k: v for k, v in b.items()}
    for k in ("countries_served", "languages_supported", "ingest_methods"): d[k] = split(b[k])
    d["page"] = f'{BASE}/boards/{b["id"]}/'; d["indexable"] = indexable(b)
    p = prom(b); d["prominence"] = {"tier": p["tier"], "label": p["label"], "global_rank": p["g"] or None, "scope": p["scope"], "source": "Majestic Million (CC BY 3.0)", "list_date": RANK_DATE}
    d["tags"] = tags_of("board", b["id"])
    d["connections"] = [{"relation": x["relation"], "from": x["from_name"], "from_id": x["from_id"], "to": x["to_name"], "to_id": x["to_id"], "source": x["source_url"], "quote": x["quote"]} for x in REL if b["id"] in (x["from_id"], x["to_id"])]
    d["review"] = REVIEWS.get(b["id"])
    d["owners"] = [{"id": h["owner_id"], "name": OWNERS[h["owner_id"]]["name"], "relation": h["relation"], "stake": h["stake"], "since": h["since"], "source": h["source_url"], "quote": h["quote"]} for h in HOLD_BY_BOARD.get(b["id"], []) if h["owner_id"] in OWNERS]
    d["scale"] = [{k: x[k] for k in ("metric", "value", "unit", "as_of", "url", "quote", "quote_check")} for x in SCALE.get(b["id"], [])]
    d["sources"] = [{k: x.get(k, "") for k in ("field", "url", "title", "accessed", "quote", "quote_check")} for x in SOURCES.get(b["id"], [])]
    return d
allj = [board_json(b) for b in boards]
(OUT/"data"/"boards.json").write_text(json.dumps({"generated": TODAY, "count": len(allj), "boards": allj}, indent=1, ensure_ascii=False), encoding="utf-8")
(OUT/"data"/"lifecycle.json").write_text(json.dumps({"generated": TODAY, "count": len(LIFE), "events": LIFE}, indent=1, ensure_ascii=False), encoding="utf-8")
(OUT/"data"/"relationships.json").write_text(json.dumps({"generated": TODAY, "count": len(REL), "relationships": REL}, indent=1, ensure_ascii=False), encoding="utf-8")
(OUT/"data"/"taxonomy.json").write_text(json.dumps({"generated": TODAY, "tags": list(TAX.values())}, indent=1, ensure_ascii=False), encoding="utf-8")
(OUT/"data"/"owners.json").write_text(json.dumps({"generated": TODAY, "owners": [{**o, "profile": {k: {"value": f["value"], "source": f["source_url"], "quote": f["quote"]} for k, f in OWNER_FACTS.get(oid, {}).items()}, "holdings": [h for h in HOLD if h["owner_id"] == oid]} for oid, o in OWNERS.items()]}, indent=1, ensure_ascii=False), encoding="utf-8")
for d in allj: (OUT/"data"/"boards"/f'{d["id"]}.json').write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
log = load("ingest_log.csv") if (ROOT/"data"/"ingest_log.csv").exists() else []
rows_html = "".join(f'<tr><td>{e(x["date"])}</td><td>{e(x["files"])}</td><td>{e(x["added"])}</td><td>{e(x["merged"])}</td><td>{e(x["rejected"])}</td><td>{e(x["conflicts"])}</td></tr>' for x in reversed(log))
write("changelog/index.html", layout(1, f"Research log and changelog | {NAME}", "What was added, merged or rejected in each research run of the job board directory.",
  f'<h1>Research log</h1><p class="lede">Every research run is logged here: boards added, boards merged into existing entries, and items rejected because they lacked a confirmed source. The directory currently holds {len(boards)} boards.</p><div class="tablewrap"><table><thead><tr><th>Date</th><th>Findings files</th><th>Added</th><th>Merged</th><th>Rejected</th><th>Conflicts</th></tr></thead><tbody>{rows_html}</tbody></table></div>', "/changelog/"))
entries = "".join(f'<entry><id>tag:{BASE.split("//")[-1].split("/")[0]},{x["date"]}:run{i}</id><title>Research run {e(x["date"])}: {e(x["added"])} boards added, {e(x["merged"])} merged</title><updated>{e(x["date"])}T00:00:00Z</updated><link href="{e(BASE)}/changelog/"/><summary>{e(x["rejected"])} items rejected, {e(x["conflicts"])} conflicts logged.</summary></entry>' for i, x in enumerate(reversed(log)))
(OUT/"feed.xml").write_text(f'<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><id>{e(BASE)}/</id><title>{e(NAME)} research log</title><updated>{TODAY}T00:00:00Z</updated><link href="{e(BASE)}/feed.xml" rel="self"/><link href="{e(BASE)}/changelog/"/>{entries}</feed>', encoding="utf-8")
if (ROOT/"site_src"/"og.png").exists(): shutil.copy(ROOT/"site_src"/"og.png", OUT/"assets"/"og.png")
if (ROOT/"site_src"/"indexnow_key.txt").exists():  # IndexNow key file, served at the site root so search engines can confirm pings come from the owner
    _k = (ROOT/"site_src"/"indexnow_key.txt").read_text().strip(); (OUT/f"{_k}.txt").write_text(_k, encoding="utf-8")
# ---------- AI-facing files ----------
order = {"board": 0, "owner": 1, "tag": 2, "country": 3}
n_idx = {k: sum(1 for kk, _, _ in MD_PAGES if kk == k) for k in order}
llms = f"""# {NAME}

> {CFG["tagline"]}. {len(boards)} entries (job boards, aggregators, {len(ats)} applicant tracking systems, staffing firms, labour market information sources and other HR services) and {len(OWNERS)} owner companies, each with cited sources. Updated {TODAY}.

Notes for readers and models: facts are attributed to this directory and carry the date they were checked. Entries marked unverified have not been checked against the board's own site. Prominence uses Majestic Million web link popularity (CC BY 3.0), which measures how widely a site is linked to, not traffic. Every indexable page has a Markdown version at the same address ending in index.md.

## Start here
- [Directory home]({BASE}/): searchable table with filters for type, focus, API access, language and prominence
- [Types of job sites, explained]({BASE}/tags/): definitions and lists for job boards, aggregators, ATS, staffing, outplacement and labour market information
- [The hiring ecosystem map]({BASE}/ecosystem/): documented connections between ATS systems, distribution platforms and boards\n- [Largest job boards by web link popularity]({BASE}/rankings/)
- [Closed, acquired and merged]({BASE}/closed/): sites and companies that no longer operate independently\n- [Ownership and closures timeline]({BASE}/timeline/): dated deals and closures by year\n- [Integrations]({BASE}/integrations/): which job boards and multiposters each ATS connects to\n- [Multiposting and distribution platforms]({BASE}/distribution/): pricing, inputs and connections\n- [Who owns the job boards]({BASE}/owners/): parent companies with profiles and holdings
- [Job boards by country]({BASE}/countries/)
- [Methodology and how to cite]({BASE}/about/)

## Data
- [All entries as JSON with sources]({BASE}/data/boards.json)
- [Owners and holdings as JSON]({BASE}/data/owners.json)
- [Taxonomy as JSON]({BASE}/data/taxonomy.json)\n- [Documented connections as JSON]({BASE}/data/relationships.json)\n- [Closed, acquired and merged entries as JSON]({BASE}/data/lifecycle.json)
- [Entries as CSV]({BASE}/downloads/job_boards.csv)
- [Sources as CSV]({BASE}/downloads/sources.csv)

## Optional
- [Full text of the main pages]({BASE}/llms-full.txt)
- [Research log]({BASE}/changelog/)
- [Atom feed]({BASE}/feed.xml)
"""
(OUT/"llms.txt").write_text(llms, encoding="utf-8")
full = [llms, f"\n---\n\nThe following is the Markdown of the main pages ({n_idx['board']} entries, {n_idx['owner']} owners, {n_idx['tag']} types and {n_idx['country']} countries).\n"]
for kind, path, md_text in sorted(MD_PAGES, key=lambda x: (order.get(x[0], 9), x[1])): full.append(f"\n---\n\n{md_text}")
(OUT/"llms-full.txt").write_text("".join(full), encoding="utf-8")
(OUT/"robots.txt").write_text(f"User-agent: *\nAllow: /\nContent-Signal: search=yes, ai-input=yes\n\n# Index for language models: {BASE}/llms.txt\nSitemap: {BASE}/sitemap.xml\n")

sm = "".join(f"<url><loc>{e(BASE + p)}</loc><lastmod>{e(m)}</lastmod></url>" for p, m in sorted(pages))
(OUT/"sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
nf = layout(0, f"Page not found | {NAME}", "Page not found.", '<h1>Page not found</h1><p>Try the <a href="/">directory</a>.</p>', "/404.html").replace('href="assets/','href="/assets/').replace('href=""','href="/"')
(OUT/"404.html").write_text(nf, encoding="utf-8")
if (ROOT/"CNAME").exists(): shutil.copy(ROOT/"CNAME", OUT/"CNAME")
print(f"built {len(pages)} pages")

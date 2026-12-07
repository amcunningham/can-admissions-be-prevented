#!/usr/bin/env python3
"""Build the site and the Markdown copy of the review.

    python3 build/build.py

Reads   build/review.xml      an export of the working copy of the review
        build/template.html   the page design
Writes  docs/index.html       the site that GitHub Pages serves
        review.md             the same review as Markdown

The wording, links, tables and reference numbers come from review.xml unchanged. The page sets straight
quotation marks as curly ones; review.md keeps them as they are.
"""
import collections
import html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://amcunningham.github.io/can-admissions-be-prevented/'

root = ET.parse(ROOT / 'build' / 'review.xml').getroot()

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
          'November', 'December']


def fmt_date(v):
    y, m, d = v.split('-')
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}"


def walk(el, bold, href, out):
    if el.text:
        out.append([el.text, bold, href])
    for c in el:
        nb = bold or c.tag == 'bold'
        nh = c.get('href') if c.tag == 'link' else href
        walk(c, nb, nh, out)
        if c.tail:
            out.append([c.tail, bold, href])


def join_runs(out):
    merged = []
    for t, b, h in out:
        if not t:
            continue
        if merged and merged[-1][1] == b and merged[-1][2] == h:
            merged[-1][0] += t
        else:
            merged.append([t, b, h])
    return merged


def raw_runs(par):
    """A paragraph as a list of [text, bold, link] runs, neighbours with the same marks joined."""
    out = []
    for ch in par:
        if ch.tag == 'text':
            walk(ch, False, None, out)
        elif ch.tag == 'date':
            out.append([fmt_date(ch.get('value')), False, None])
        elif ch.tag == 'mention':
            out.append([ch.get('name') or '', False, None])
    return join_runs(out)


# ---------------------------------------------------------------- a link on every mention of a study
#
# The review links a study the first time it cites it. Here every later mention is linked too:
#   "Reed 2015", "Reed et al. 2015"       by author and year
#   "van den Broek 2020 and 2024"         a further year for the same authors
#   "Klunder, Poulsen, Moholt"            a study named by first author alone, where that can only mean one study
#   "PRISMATIC"                           a study the review mentions by name (build/extra_links.json)
# The addresses come from the links the review already has, then from its reference list, then from
# build/extra_links.json. Nothing in the reference list itself or in headings is changed.

EXTRA = json.loads((ROOT / 'build' / 'extra_links.json').read_text(encoding='utf-8'))
_blocks = list(root)
_ref_at = next(i for i, e in enumerate(_blocks) if e.tag == 'paragraph' and e.get('heading') == '2'
               and ''.join(e.itertext()).strip() == 'References')
BODY, REFS = _blocks[2:_ref_at], _blocks[_ref_at:]


def paragraphs_in(els):
    for e in els:
        if e.tag == 'paragraph':
            yield e
        else:
            yield from e.iter('paragraph')


YEAR = r'(?:19|20)\d{2}[a-z]?'
_PARTICLE = r"(?:[Vv]an (?:den|der) |[Vv]an |[Dd]e |Le |O')?"
_NAME = _PARTICLE + r"[A-ZÀ-Ý][A-Za-zÀ-ÿ'’\-]+"
CITE = re.compile(r"(?<![A-Za-zÀ-ÿ\-])(" + _NAME + r"(?: (?:and|&) " + _NAME + r")?)(?: et al\.?)?,? (" + YEAR + r")(?![0-9a-z])")
ORGS = ('NAO', 'DHSC', 'DoH', 'Welsh Government', 'Scottish Government', 'OECD')
NOT_NAMES = {'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
             'November', 'December', 'In', 'Between', 'From', 'Since', 'By', 'Until', 'During', 'Plan', 'Session'}


def norm_names(s):
    s = re.sub(r'\s+', ' ', s.replace('&', 'and')).strip()
    return 'v' + s[1:] if s.startswith('Van ') else s


KEY2URL = {}
for _p in paragraphs_in(BODY):                      # 1. the author-and-year links the review already has
    _rr = raw_runs(_p)
    for _i, (_t, _b, _h) in enumerate(_rr):
        if not _h:
            continue
        _m = re.match(r"^(.+?)(?: et al\.?)? (" + YEAR + r")$", _t.strip())
        if _m:
            KEY2URL.setdefault(f'{norm_names(_m.group(1))} {_m.group(2)}', _h)
        elif _t.strip().lower() == 'link' and _i:   # 2. "Mytton et al. 2012 (link)": the link belongs to the name before it
            _before = ''.join(t for t, b, h in _rr[:_i])
            _c = list(CITE.finditer(_before))
            if _c and _before[_c[-1].end():].strip() in ('(', ''):
                KEY2URL.setdefault(f'{norm_names(_c[-1].group(1))} {_c[-1].group(2)}', _h)
REF_ITEMS = []
for _e in REFS:
    if _e.tag == 'list':
        for _li in _e.findall('listItem'):
            _links = [l.get('href') for l in _li.iter('link')]
            if _links:
                REF_ITEMS.append((''.join(_li.itertext()).strip(), _links[0]))
REF_NUM = {}                                         # reference number -> its link, for "(1, 9, 16)" in the text
REF_LISTS = set()
for _e in REFS:
    if _e.tag == 'list' and _e.get('kind') == 'ordered':
        REF_LISTS.add(id(_e))
        for _n, _li in enumerate(_e.findall('listItem'), int(_e.get('start') or 1)):
            _links = [l.get('href') for l in _li.iter('link')]
            if _links:
                REF_NUM[_n] = _links[0]
STUDY_NUMS = re.compile(r'\((\d{1,3}(?:, \d{1,3})+)\)')
for _k, _u in EXTRA['author_year'].items():         # 4. studies the review names without any link
    KEY2URL.setdefault(_k, _u)


def from_references(names, year):                   # 3. the reference list, by first author and year
    hits = [u for t, u in REF_ITEMS if t.startswith(names + ' ') and re.search(r'(?<![\d.\-/])' + year + r'(?![\d\-])', t)]
    return hits[0] if len(hits) == 1 else None


def key_regex(key):
    names, year = key.rsplit(' ', 1)
    pat = re.escape(names).replace(r'\ and\ ', r'\ (?:and|&)\ ')
    if names.startswith('van '):
        pat = '[Vv]' + pat[1:]
    etal = '' if names.startswith(ORGS) else r'(?: et al\.?)?,?'
    return re.compile(r"(?<![A-Za-zÀ-ÿ\-])" + pat + etal + r"\ " + re.escape(year) + r"(?![0-9a-z])")


KEY_RX = [(k, key_regex(k)) for k in sorted(KEY2URL, key=len, reverse=True)]

# the included studies, for mentions by first author alone
_big = max((e for e in BODY if e.tag == 'table'), key=lambda t: len(t.findall('row')))
_by_surname = {}
for _r in _big.findall('row')[1:]:
    for _t, _b, _h in raw_runs(_r.find('cell').find('paragraph')):
        _m = re.match(r"^(.+?)(?: et al\.?)? (" + YEAR + r")$", _t.strip())
        if _h and _m:
            _by_surname.setdefault(norm_names(_m.group(1)), set()).add(_h)
BARE = {s: next(iter(u)) for s, u in _by_surname.items() if len(u) == 1}
_others = collections.defaultdict(set)              # other cited studies whose first author has only one of them
for _k, _u in KEY2URL.items():
    _n = _k.rsplit(' ', 1)[0]
    if not _n.startswith(ORGS) and ' and ' not in _n and _n not in _by_surname:
        _others[_n].add(_u)
BARE.update({s: next(iter(u)) for s, u in _others.items() if len(u) == 1})
_alt = '|'.join(('[Vv]' + re.escape(s)[1:]) if s.startswith('van ') else re.escape(s)
                for s in sorted(BARE, key=len, reverse=True))
BARE_RX = re.compile(r"(?<![A-Za-zÀ-ÿ\-'’])(" + _alt + r")(?![A-Za-zÀ-ÿ\-])(?!(?: et al\.?)?,? (?:19|20)\d{2})")
NAMED = [(p, re.compile(r"(?<![A-Za-z])" + re.escape(p) + (r"(?! 2)" if p == 'PRISMATIC' else '') + r"(?![A-Za-z0-9])"),
          KEY2URL[k]) for p, k in sorted(EXTRA['named'].items(), key=lambda kv: -len(kv[0]))]

ADDED = collections.Counter()
UNRESOLVED = collections.Counter()
BARE_SEEN = []


def find_mentions(text, free):
    """Spans of text (start, end, address) that mention a study and are not yet linked."""
    spans = []

    def take(s, e, href, kind):
        if e > s and all(free[s:e]) and not any(s < e2 and s2 < e for s2, e2, _ in spans):
            spans.append((s, e, href))
            ADDED[kind] += 1
            return True
        return False

    for key, rx in KEY_RX:
        names = key.rsplit(' ', 1)[0]
        for m in rx.finditer(text):
            if not take(m.start(), m.end(), KEY2URL[key], 'author and year'):
                continue
            pos = m.end()
            while True:                             # "2020 and 2024", "2020, 2024 and 2025"
                m2 = re.match(r"(?:,| and| or|, and) (" + YEAR + r")(?![0-9a-z])", text[pos:])
                if not m2 or f'{names} {m2.group(1)}' not in KEY2URL:
                    break
                if not take(pos + m2.start(1), pos + m2.end(1), KEY2URL[f'{names} {m2.group(1)}'], 'further year'):
                    break
                pos += m2.end(1)
    for m in CITE.finditer(text):                   # author-and-year strings with no link in the text
        if any(m.start(1) < e2 and s2 < m.end(2) for s2, e2, _ in spans) or not all(free[m.start(1):m.end(2)]):
            continue
        names, year = norm_names(m.group(1)), m.group(2)
        href = from_references(names, year)
        if href:
            take(m.start(1), m.end(2), href, 'author and year, from the reference list')
        elif names.split(' ')[0] not in NOT_NAMES:
            UNRESOLVED[f'{names} {year}'] += 1
    for phrase, rx, href in NAMED:
        for m in rx.finditer(text):
            take(m.start(), m.end(), href, 'named study')
    for m in BARE_RX.finditer(text):
        if take(m.start(1), m.end(1), BARE[norm_names(m.group(1))], 'first author alone'):
            BARE_SEEN.append(text[max(0, m.start() - 28):m.end() + 22])
    return sorted(spans)


ELIGIBLE = {id(p) for p in paragraphs_in(BODY) if not p.get('heading')}


_RUNS = {}


def runs(par):
    """raw_runs, with a link added on every mention of a study in the body of the review."""
    if id(par) not in _RUNS:
        _RUNS[id(par)] = _linked_runs(par)
    return [list(r) for r in _RUNS[id(par)]]


def _linked_runs(par):
    rr = raw_runs(par)
    if id(par) not in ELIGIBLE:
        return rr
    text = ''.join(t for t, b, h in rr)
    marks = [(b, h) for t, b, h in rr for _ in t]
    free = [h is None for b, h in marks]
    spans = find_mentions(text, free)
    for m in STUDY_NUMS.finditer(text):                # "(7, 8, 13)": each number links to its reference
        g = 1 if m.group(1) else 2
        for n in re.finditer(r'\d+', m.group(g)):
            a, b = m.start(g) + n.start(), m.start(g) + n.end()
            if int(n.group()) in REF_NUM and all(free[a:b]) and not any(a < e2 and s2 < b for s2, e2, _ in spans):
                spans.append((a, b, f'ref:{n.group()}'))
                ADDED['study number'] += 1
    spans.sort()
    if not spans:
        return rr
    for s, e, href in spans:
        for i in range(s, e):
            marks[i] = (marks[i][0], href)
    return join_runs([[c, b, h] for c, (b, h) in zip(text, marks)])


def plain(par):
    return ''.join(t for t, b, h in runs(par)).strip()


# ---------------------------------------------------------------- the page

OPENERS = ' \n\t([{“‘—/'


def smart(t, prev):
    """Typographic quotation marks only; no wording changes."""
    out = []
    for ch in t:
        if ch == "'":
            out.append('‘' if (prev is None or prev in OPENERS) else '’')
        elif ch == '"':
            out.append('“' if (prev is None or prev in OPENERS) else '”')
        else:
            out.append(ch)
        prev = ch
    return ''.join(out), prev


def inline(par):
    s = ''
    prev = None
    for t, b, h in runs(par):
        t, prev = smart(t, prev)
        e = html.escape(t, quote=False)
        if h and h.startswith('ref:'):
            h = '#ref-' + h[4:]
        if h:
            e = f'<a href="{html.escape(h, quote=True)}">{e}</a>'
        if b:
            e = f'<strong>{e}</strong>'
        s += e
    return s.strip()


def slugify(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'section'


used = set()


def unique(slug):
    base, k = slug, 2
    while slug in used:
        slug = f'{base}-{k}'
        k += 1
    used.add(slug)
    return slug


# Bullets that can be linked to directly: the start of the bullet's text -> its id in the page
BULLET_ANCHORS = {'Out-of-hours and weekend gaps': 'out-of-hours'}


def list_html(l):
    tag = 'ol' if l.get('kind') == 'ordered' else 'ul'
    start = l.get('start')
    a = f' start="{start}"' if (tag == 'ol' and start and start != '1') else ''
    items = []
    n = int(start or 1)
    for li in l.findall('listItem'):
        inner = []
        for ch in li:
            if ch.tag == 'paragraph':
                inner.append(inline(ch))
            elif ch.tag == 'list':
                inner.append(list_html(ch))
        rid = f' id="ref-{n}"' if id(l) in REF_LISTS else ''
        first = li.find('paragraph')
        lead = ''.join(first.itertext()).strip() if first is not None else ''
        for k, v in BULLET_ANCHORS.items():
            if lead.startswith(k):
                rid = f' id="{v}"'
        items.append(f'<li{rid}>' + '<br>'.join(i for i in inner if i) + '</li>')
        n += 1
    return f'<{tag}{a}>' + ''.join(items) + f'</{tag}>'


def cell_html(cell):
    parts = []
    for ch in cell:
        if ch.tag == 'paragraph':
            t = inline(ch)
            if t:
                parts.append(t)
        elif ch.tag == 'list':
            parts.append(list_html(ch))
    return '<br>'.join(parts)


def table_html(t, label):
    rows = t.findall('row')
    ncol = max(len(r.findall('cell')) for r in rows)
    h = [f'<div class="tw" tabindex="0" role="region" aria-label="{html.escape(label, quote=True)}"><table class="c{ncol}">']
    body_open = False
    for i, r in enumerate(rows):
        cells = r.findall('cell')
        if i == 0 and all(c.get('header') == 'true' for c in cells):
            h.append('<thead><tr>' + ''.join(f'<th scope="col">{cell_html(c)}</th>' for c in cells) + '</tr></thead><tbody>')
            body_open = True
        else:
            if not body_open:
                h.append('<tbody>')
                body_open = True
            texts = [cell_html(c) for c in cells]
            if ncol > 1 and texts[0] and not any(texts[1:]):      # a label row that groups the rows below it
                h.append(f'<tr class="grp"><th colspan="{ncol}" scope="colgroup">{texts[0]}</th></tr>')
            else:
                h.append('<tr>' + ''.join(f'<td>{t}</td>' for t in texts) + '</tr>')
    h.append('</tbody></table></div>')
    return ''.join(h)


def unit_row(label, n, total=91):
    marks = ''.join('<i class="on"></i>' if k < n else '<i></i>' for k in range(total))
    return f'<div class="urow"><span class="ulabel">{label}</span><span class="ubar" aria-hidden="true">{marks}</span><span class="unum">{n}</span></div>'


# The one figure on the page. Its three counts are those in the paragraph marked figure="studies" in review.xml;
# change them here if that paragraph changes.
FIGURE = ('<figure class="fig"><div class="units">'
          + unit_row('The point of crisis', 86)
          + unit_row('Ongoing care before the crisis', 62)
          + unit_row('A recent discharge from hospital', 16)
          + '</div><figcaption>Number of the 91 studies in which what could have been done differently concerned each '
            'point. In 64 studies it concerned more than one.</figcaption></figure>')

ABOUT = (
    '<p>One interest to declare: I have chaired the independent steering committee of PRISMATIC 2, the study that '
    'follows the Welsh trial described in this review. I was not involved in the original trial.</p>'
    '<p>I made the film with Claude, an AI model, working from the review. All the images are generated, including '
    'the skylines, the corridor, the windows and the patient records, and none shows a real person, place or record. '
    'The sound is synthesised.</p>'
    '<p>I am a GP. I also work part-time for the Royal College of General Practitioners and for the Department of '
    'Health in Northern Ireland. I write here in a personal capacity.</p>')

title = date = author = None
sections = []
preamble = []
cur = None
last_heading = ''
fig_done = 0
for el in root:
    if el.tag == 'paragraph':
        lvl = el.get('heading')
        if lvl == '1':
            title = plain(el)
            continue
        if cur is None and el.find('date') is not None:
            date = fmt_date(el.find('date').get('value'))
            m = el.find('mention')
            author = m.get('name') if m is not None else ''
            continue
        if lvl == '2':
            t = plain(el)
            cur = dict(slug=unique(slugify(t)), title=t, head=inline(el), parts=[])
            sections.append(cur)
            last_heading = t
            continue
        if lvl in ('3', '4'):
            t = plain(el)
            cur['parts'].append(f'<h{lvl} id="{unique(slugify(t))}">{inline(el)}</h{lvl}>')
            last_heading = t
            continue
        t = inline(el)
        if not t:
            continue
        if cur is None:
            preamble.append(f'<p>{t}</p>')
            continue
        cls = ' class="reflabel"' if cur['slug'] == 'references' else ''
        cur['parts'].append(f'<p{cls}>{t}</p>')
        if el.get('figure') == 'studies':
            cur['parts'].append(FIGURE)
            fig_done += 1
    elif el.tag == 'list':
        cur['parts'].append(list_html(el))
    elif el.tag == 'table':
        cur['parts'].append(table_html(el, 'Table: ' + last_heading))
    else:
        raise SystemExit(f'unhandled block {el.tag}')
assert fig_done == 1, fig_done
assert title and date and author

q, _, sub = title.partition('? ')
question = q + '?'
assert sub, title

toc_items = [('film', 'The film')] + [(s['slug'], s['title']) for s in sections] + [('about', 'About')]


def toc_html():
    out = []
    for slug, t in toc_items:
        t2, _ = smart(t, None)
        cur_attr = ' aria-current="true"' if slug == 'summary' else ''
        out.append(f'<li><a href="#{slug}"{cur_attr}>{html.escape(t2, quote=False)}</a></li>')
    return '<ol>' + ''.join(out) + '</ol>'


body = [f'<section id="{s["slug"]}"><h2>{s["head"]}</h2>' + ''.join(s['parts']) + '</section>' for s in sections]
if preamble:
    body.insert(0, '<div class="preamble">' + ''.join(preamble) + '</div>')
body.append('<section id="about"><h2>About</h2>' + ABOUT + '</section>')

page = ((ROOT / 'build' / 'template.html').read_text(encoding='utf-8')
        .replace('@@TITLE@@', html.escape(question, quote=False))
        .replace('@@SUB@@', html.escape(sub, quote=False))
        .replace('@@DATE@@', date)
        .replace('@@AUTHOR@@', html.escape(author, quote=False))
        .replace('@@SITE@@', SITE)
        .replace('@@WINDOWS@@', '<i></i>' * 84)
        .replace('@@TOC@@', toc_html())
        .replace('@@BODY@@', '\n'.join(body)))
assert '@@' not in page
(ROOT / 'docs').mkdir(exist_ok=True)
(ROOT / 'docs' / 'index.html').write_text(page, encoding='utf-8')

# ---------------------------------------------------------------- the Markdown copy


def md_inline(par):
    s = ''
    for t, b, h in runs(par):
        lead = t[:len(t) - len(t.lstrip())]
        trail = t[len(t.rstrip()):] if t.strip() else ''
        core = t.strip()
        if not core:
            s += t
            continue
        if h and h.startswith('ref:'):
            h = f'{SITE}#ref-{h[4:]}'   # the reference in the site's list
        if h:
            core = f'[{core}]({h})'
        if b:
            core = f'**{core}**'
        s += lead + core + trail
    return s.strip()


def md_list(l):
    out = []
    n = int(l.get('start') or 1)
    for li in l.findall('listItem'):
        text = ' '.join(md_inline(p) for p in li.findall('paragraph'))
        out.append(f'{n}. {text}' if l.get('kind') == 'ordered' else f'- {text}')
        n += 1
    return '\n'.join(out)


def md_cell(cell):
    return '<br>'.join(md_inline(p) for p in cell.findall('paragraph') if md_inline(p)).replace('|', '\\|')


def md_table(t):
    rows = [[md_cell(c) for c in r.findall('cell')] for r in t.findall('row')]
    out = ['| ' + ' | '.join(rows[0]) + ' |', '|' + ' --- |' * len(rows[0])]
    out += ['| ' + ' | '.join(r) + ' |' for r in rows[1:]]
    return '\n'.join(out)


md = [f'# {title}', f'{author}, {date}', f'This is the text of the review. The site, with the film, is at {SITE}']
in_refs = False
for el in list(root)[2:]:
    if el.tag == 'paragraph':
        lvl = el.get('heading')
        t = md_inline(el)
        if not t:
            continue
        if lvl:
            in_refs = (lvl == '2' and plain(el) == 'References') or (in_refs and lvl != '2')
            md.append('#' * int(lvl) + ' ' + plain(el))
        else:
            md.append(f'**{t}**' if (in_refs and not t.startswith('**')) else t)
    elif el.tag == 'list':
        md.append(md_list(el))
    elif el.tag == 'table':
        md.append(md_table(el))
(ROOT / 'review.md').write_text('\n\n'.join(md) + '\n', encoding='utf-8')

print('docs/index.html:', len(sections), 'sections,', page.count('<table'), 'tables,', page.count('<a href="http'),
      'links,', len(page.encode()), 'bytes')
print('review.md:', sum(len(b.split()) for b in md), 'words')
print('links added on mentions of studies:', sum(ADDED.values()), dict(ADDED))
if UNRESOLVED:
    print('MENTIONS WITH NO LINK FOUND (add them to build/extra_links.json):', dict(UNRESOLVED))

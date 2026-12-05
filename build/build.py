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
import html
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


def runs(par):
    """A paragraph as a list of [text, bold, link] runs, neighbours with the same marks joined."""
    out = []
    for ch in par:
        if ch.tag == 'text':
            walk(ch, False, None, out)
        elif ch.tag == 'date':
            out.append([fmt_date(ch.get('value')), False, None])
        elif ch.tag == 'mention':
            out.append([ch.get('name') or '', False, None])
    merged = []
    for t, b, h in out:
        if not t:
            continue
        if merged and merged[-1][1] == b and merged[-1][2] == h:
            merged[-1][0] += t
        else:
            merged.append([t, b, h])
    return merged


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


def list_html(l):
    tag = 'ol' if l.get('kind') == 'ordered' else 'ul'
    start = l.get('start')
    a = f' start="{start}"' if (tag == 'ol' and start and start != '1') else ''
    items = []
    for li in l.findall('listItem'):
        inner = []
        for ch in li:
            if ch.tag == 'paragraph':
                inner.append(inline(ch))
            elif ch.tag == 'list':
                inner.append(list_html(ch))
        items.append('<li>' + '<br>'.join(i for i in inner if i) + '</li>')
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


def unit_row(label, n, total=27):
    marks = ''.join('<i class="on"></i>' if k < n else '<i></i>' for k in range(total))
    return f'<div class="urow"><span class="ulabel">{label}</span><span class="ubar" aria-hidden="true">{marks}</span><span class="unum">{n}</span></div>'


# The one figure on the page. Its three counts are those in the paragraph marked figure="studies" in review.xml;
# change them here if that paragraph changes.
FIGURE = ('<figure class="fig"><div class="units">'
          + unit_row('The point of crisis', 23)
          + unit_row('Ongoing care before the crisis', 18)
          + unit_row('A recent discharge from hospital', 9)
          + '</div><figcaption>Number of the 27 studies in which what could have been done differently concerned each '
            'point. In 17 studies it concerned more than one.</figcaption></figure>')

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

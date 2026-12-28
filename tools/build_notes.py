#!/usr/bin/env python3
"""Build the Works in Progress pages from Obsidian markdown.

    notes/*.md   (your Obsidian vault)   ->   wip/*.html   (generated: never edit by hand)

Only notes whose frontmatter says `publish: true` are published. Everything
else in the vault stays private: it is never read into the output.

Run it yourself:   python3 tools/build_notes.py
GitHub runs it for you whenever notes/ changes (.github/workflows/build-notes.yml).
Needs:             pip install markdown pyyaml
"""
import argparse
import datetime as dt
import html
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import markdown
import yaml

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://danieldavies.co'
REPO = 'https://github.com/daniel-j-davies/daniel-j-davies.github.io'
BRANCH = 'main'
STATUSES = ['evergreen', 'budding', 'seedling']  # order shown on the index
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp'}
SECTION = 'Works in Progress'


# ---------------------------------------------------------------- helpers
def slugify(s):
    s = re.sub(r'[^\w\s-]', '', str(s).lower())
    return re.sub(r'[\s_-]+', '-', s).strip('-') or 'note'


def esc(s):
    return html.escape(str(s), quote=True)


def split_frontmatter(text):
    m = re.match(r'---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)', text, re.S)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:
        sys.exit('Frontmatter error: %s' % e)
    return (meta if isinstance(meta, dict) else {}), text[m.end():]


def as_date(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str):
        try:
            return dt.date.fromisoformat(v.strip()[:10])
        except ValueError:
            return None
    return None


def git_date(path, first=False):
    """Date of the newest (or, with first=True, oldest) commit touching path."""
    cmd = ['git', '-C', str(ROOT), 'log', '--format=%cs']
    if first:
        cmd.append('--diff-filter=A')
    cmd += ['--', str(path)]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.split()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    if not out:
        return None
    return as_date(out[-1] if first else out[0])


def nice(d):
    return '%s %d, %d' % (d.strftime('%B'), d.day, d.year)


def listify(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v).split(',') if x.strip()]


# ------------------------------------------------------------------ notes
class Note:
    pass


def load_notes(src):
    notes, intro = [], None
    for path in sorted(src.rglob('*.md')):
        rel = path.relative_to(src)
        if any(p.startswith('.') for p in rel.parts) or path.name.startswith('_'):
            continue
        meta, body = split_frontmatter(path.read_text(encoding='utf-8'))
        if meta.get('publish') is not True:
            continue
        if path.stem.lower() == 'index' and len(rel.parts) == 1:
            intro = (meta, body)
            continue
        n = Note()
        n.path, n.rel, n.meta, n.body = path, rel, meta, body
        n.title = str(meta.get('title') or path.stem)
        n.slug = slugify(meta.get('slug') or path.stem)
        n.status = str(meta.get('status') or 'seedling').lower()
        if n.status not in STATUSES:
            print('warning: %s has unknown status %r, using seedling' % (rel, n.status))
            n.status = 'seedling'
        n.tags = listify(meta.get('tags'))
        n.aliases = listify(meta.get('aliases'))
        n.created = as_date(meta.get('created')) or git_date(path, first=True) \
            or dt.date.fromtimestamp(path.stat().st_mtime)
        n.updated = as_date(meta.get('updated')) or git_date(path) \
            or dt.date.fromtimestamp(path.stat().st_mtime)
        n.backlinks = []
        notes.append(n)
    slugs = {}
    for n in notes:
        if n.slug in slugs:
            sys.exit('Two notes share the address "%s": %s and %s' % (n.slug, slugs[n.slug], n.rel))
        slugs[n.slug] = n.rel
    return notes, intro


CODE = re.compile(r'(```.*?```|~~~.*?~~~|`[^`\n]+`)', re.S)
WIKI = re.compile(r'(!?)\[\[([^\[\]|#]+?)(?:#([^\[\]|]+?))?(?:\|([^\[\]]+?))?\]\]')
MDIMG = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)\)')


def render(n, by_name, notes_dir, out_dir):
    """Markdown (with Obsidian extras) -> HTML for one note."""
    text = n.body
    stash = []

    def keep(m):
        stash.append(m.group(0))
        return '\x00%d\x00' % (len(stash) - 1)

    text = CODE.sub(keep, text)
    text = re.sub(r'%%.*?%%', '', text, flags=re.S)  # Obsidian comments stay private

    def find_file(name):
        direct = (n.path.parent / name)
        if direct.is_file():
            return direct
        hits = [p for p in notes_dir.rglob(Path(name).name) if p.is_file()]
        return hits[0] if hits else None

    def publish_file(src):
        dest = out_dir / 'files'
        dest.mkdir(exist_ok=True)
        shutil.copy2(src, dest / src.name)
        return 'files/' + urllib.parse.quote(src.name)

    def wiki(m):
        bang, target, heading, alias = m.groups()
        target = target.strip()
        if bang and Path(target).suffix.lower() in IMAGE_EXT:
            f = find_file(target)
            if f:
                return '![%s](%s)' % ((alias or '').replace(']', ''), publish_file(f))
            print('warning: %s embeds missing file %s' % (n.rel, target))
            return ''
        label = esc(alias or target)
        other = by_name.get(target.lower())
        if other is None:
            return '<span class="wikilink-unpublished" title="Not published">%s</span>' % label
        href = other.slug + '.html' + ('#' + slugify(heading) if heading else '')
        if other is not n and n not in other.backlinks:
            other.backlinks.append(n)
        return '<a class="wikilink" href="%s">%s</a>' % (href, label)

    text = WIKI.sub(wiki, text)

    def mdimg(m):
        alt, target = m.groups()
        if re.match(r'^(?:[a-z]+:|/|#|files/)', target, re.I):
            return m.group(0)
        f = find_file(urllib.parse.unquote(target))
        return '![%s](%s)' % (alt, publish_file(f)) if f else m.group(0)

    text = MDIMG.sub(mdimg, text)
    text = re.sub(r'\x00(\d+)\x00', lambda m: stash[int(m.group(1))], text)

    md = markdown.Markdown(
        extensions=['footnotes', 'tables', 'fenced_code', 'sane_lists', 'toc'],
        extension_configs={'toc': {'slugify': lambda v, sep: slugify(v)}})
    out = md.convert(text)

    def callout(m):
        kind, title, first, rest = m.groups()
        kind = kind.lower()
        title = title.strip() or kind.capitalize()
        first = first.strip()
        return ('<div class="callout callout-%s"><p class="callout-title">%s</p>%s%s</div>'
                % (esc(kind), title, '<p>%s</p>' % first if first else '', rest))

    out = re.sub(r'<blockquote>\s*<p>\[!(\w+)\][+-]?[ \t]*([^\n<]*)\n?(.*?)</p>(.*?)</blockquote>',
                 callout, out, flags=re.S)
    return out


def summary_of(n):
    s = n.meta.get('summary')
    if s:
        return str(s).strip()
    m = re.search(r'<p>(.*?)</p>', n.html, re.S)
    plain = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else ''
    plain = re.sub(r'\s+', ' ', plain)
    if len(plain) > 200:
        plain = plain[:200].rsplit(' ', 1)[0] + '…'
    return plain


# ------------------------------------------------------------------ pages
def page(title, desc, url, main, extra_head='', robots=None):
    return '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>%(t)s - Daniel Davies</title>
    <meta name="description" content="%(d)s">%(robots)s
    <link rel="canonical" href="%(u)s">
    <link rel="icon" href="../assets/favicon.svg" type="image/svg+xml">
    <link rel="stylesheet" href="../assets/style.css">
    <link rel="alternate" type="application/atom+xml" title="%(sec)s" href="feed.xml">
    <meta property="og:title" content="%(t)s">
    <meta property="og:description" content="%(d)s">
    <meta property="og:type" content="article">
    <meta property="og:url" content="%(u)s">
    <meta property="og:image" content="%(site)s/dd-profile.jpg">
    <meta name="twitter:card" content="summary">%(x)s
</head>
<body>
    <script src="../assets/site.js"></script>
%(m)s
</body>
</html>
''' % dict(t=esc(title), d=esc(desc), u=esc(url), m=main, x=extra_head, sec=SECTION, site=SITE,
           robots='\n    <meta name="robots" content="%s">' % robots if robots else '')


def badge(status):
    return '<span class="status-badge status-%s">%s</span>' % (status, status.capitalize())


def tag_list(tags):
    return ''.join('<span class="note-tag">%s</span>' % esc(t) for t in tags)


def note_page(n):
    url = '%s/wip/%s.html' % (SITE, n.slug)
    qpath = urllib.parse.quote(n.rel.as_posix())
    history = '%s/commits/%s/notes/%s' % (REPO, BRANCH, qpath)
    source = '%s/blob/%s/notes/%s' % (REPO, BRANCH, qpath)
    doi = n.meta.get('doi')
    cite = ('Davies, Daniel. “%s.” <em>%s</em>, danieldavies.co, last updated %s. %s'
            % (esc(n.title), SECTION, nice(n.updated), esc(url)))
    if doi:
        cite += ' DOI: <a href="https://doi.org/%s">%s</a>.' % (esc(doi), esc(doi))
    back = ''
    if n.backlinks:
        back = ('<aside class="note-backlinks"><h2>Linked from</h2><ul>%s</ul></aside>'
                % ''.join('<li><a href="%s.html">%s</a></li>' % (b.slug, esc(b.title))
                          for b in sorted(n.backlinks, key=lambda b: b.title.lower())))
    main = '''    <main class="container note" id="main">
        <p class="note-crumb"><a href="index.html">&larr; %(sec)s</a></p>
        <article>
            <header class="note-header">
                <h1 class="page-title">%(title)s</h1>
                <p class="note-meta">%(badge)s
                    <span>Planted <time datetime="%(c)s">%(cn)s</time></span>
                    <span>Last tended <time datetime="%(u)s">%(un)s</time></span>
                    %(tags)s</p>
            </header>
            <div class="note-body">
%(body)s
            </div>
        </article>
        %(back)s
        <section class="note-cite">
            <h2>Cite this note</h2>
            <p class="note-cite-text">%(cite)s</p>
            <p><a href="%(hist)s">Revision history</a> · <a href="%(src)s">Markdown source</a></p>
        </section>
    </main>''' % dict(sec=SECTION, title=esc(n.title), badge=badge(n.status), c=n.created.isoformat(),
                      cn=nice(n.created), u=n.updated.isoformat(), un=nice(n.updated),
                      tags=tag_list(n.tags), body=n.html, back=back, cite=cite, hist=esc(history),
                      src=esc(source))
    head = '''
    <meta name="citation_title" content="%s">
    <meta name="citation_author" content="Davies, Daniel">
    <meta name="citation_publication_date" content="%s">''' % (esc(n.title), n.updated.strftime('%Y/%m/%d'))
    return page(n.title, n.summary, url, main, head)


def intro_html_of(intro, by_name, src, out):
    """Render notes/index.md (the page introduction) if it is published."""
    if not intro or not intro[1].strip():
        return ''
    stub = Note()
    stub.path, stub.rel, stub.body = src / 'index.md', Path('index.md'), intro[1]
    stub.slug, stub.title = 'index', SECTION
    return '<div class="note-body">%s</div>' % render(stub, by_name, src, out)


def index_page(notes, intro, intro_html):
    meta = intro[0] if intro else {}
    title = str(meta.get('title') or SECTION)
    groups = ''
    for status in STATUSES:
        items = sorted([n for n in notes if n.status == status], key=lambda n: n.updated, reverse=True)
        if not items:
            continue
        li = ''.join('''
                <li class="wip-item">
                    <a class="wip-title" href="%s.html">%s</a> %s
                    %s
                    <p class="wip-meta">Last tended %s %s</p>
                </li>''' % (n.slug, esc(n.title), badge(n.status),
                            '<p class="wip-summary">%s</p>' % esc(n.summary) if n.summary else '',
                            nice(n.updated), tag_list(n.tags)) for n in items)
        groups += '''
        <section class="section">
            <h2 class="section-title">%s</h2>
            <ul class="wip-list">%s
            </ul>
        </section>''' % (status.capitalize(), li)
    empty = '' if notes else '\n        <p class="wip-empty">No notes published yet.</p>'
    main = '''    <main class="container note" id="main">
        <h1 class="page-title">%s</h1>
        %s%s%s
        <p class="note-feed"><a href="feed.xml">Subscribe (Atom feed)</a></p>
    </main>''' % (esc(title), intro_html, groups, empty)
    desc = str(meta.get('summary') or 'Notes on research in progress, by Daniel Davies.')
    return page(title, desc, SITE + '/wip/', main, robots=None if notes else 'noindex'), title


def feed_xml(notes):
    latest = max([n.updated for n in notes], default=dt.date.today())
    entries = ''.join('''
  <entry>
    <id>%(u)s</id>
    <title>%(t)s</title>
    <link href="%(u)s"/>
    <updated>%(d)sT00:00:00Z</updated>
    <summary>%(s)s</summary>
  </entry>''' % dict(u=esc('%s/wip/%s.html' % (SITE, n.slug)), t=esc(n.title), d=n.updated.isoformat(),
                     s=esc(n.summary)) for n in sorted(notes, key=lambda n: n.updated, reverse=True)[:50])
    return '''<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <id>%s/wip/</id>
  <title>%s - Daniel Davies</title>
  <link href="%s/wip/feed.xml" rel="self"/>
  <link href="%s/wip/"/>
  <updated>%sT00:00:00Z</updated>
  <author><name>Daniel Davies</name></author>%s
</feed>
''' % (SITE, SECTION, SITE, SITE, latest.isoformat(), entries)


def sitemap_xml(notes):
    urls = []
    if notes:  # an empty index is marked noindex, so it stays out of the sitemap
        urls.append(('%s/wip/' % SITE, max(n.updated for n in notes)))
    urls += [('%s/wip/%s.html' % (SITE, n.slug), n.updated) for n in notes]
    body = ''.join('  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n' % (esc(u), d.isoformat()) for u, d in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s</urlset>\n' % body)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', type=Path, default=ROOT / 'notes', help='folder of markdown notes')
    ap.add_argument('--out', type=Path, default=ROOT / 'wip', help='folder for generated pages')
    a = ap.parse_args()
    src, out = a.src.resolve(), a.out.resolve()
    if not src.is_dir():
        sys.exit('No notes folder at %s' % src)

    # wip/ holds only generated files, so it is safe to rebuild from scratch.
    if out.exists():
        for p in out.iterdir():
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    out.mkdir(parents=True, exist_ok=True)

    notes, intro = load_notes(src)
    by_name = {}
    for n in notes:
        for key in [n.title, n.path.stem, n.slug] + n.aliases:
            by_name.setdefault(key.lower(), n)
    for n in notes:
        n.html = render(n, by_name, src, out)
    intro_html = intro_html_of(intro, by_name, src, out)
    for n in notes:
        n.summary = summary_of(n)
    for n in notes:
        (out / (n.slug + '.html')).write_text(note_page(n), encoding='utf-8')
    index_html, _ = index_page(notes, intro, intro_html)
    (out / 'index.html').write_text(index_html, encoding='utf-8')
    (out / 'feed.xml').write_text(feed_xml(notes), encoding='utf-8')
    (out / 'sitemap.xml').write_text(sitemap_xml(notes), encoding='utf-8')
    print('Built %d note(s) into %s' % (len(notes), out))


if __name__ == '__main__':
    main()

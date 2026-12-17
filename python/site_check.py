"""Validate local HTML href/src targets and package only public site files."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
import shutil

ROOT = Path(__file__).resolve().parents[1]

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        self.links.extend(v for k, v in attrs if k in ('href', 'src') and v)


def main():
    errors = []
    pages = list(ROOT.glob('*.html'))
    for page in pages:
        parser = Links()
        parser.feed(page.read_text())
        for link in parser.links:
            url = urlsplit(link)
            if url.scheme or url.netloc or not url.path:
                continue
            target = (page.parent / unquote(url.path)).resolve()
            if not target.is_relative_to(ROOT) or not target.exists():
                errors.append(f'{page.name}: missing/unsafe {link}')
    if errors:
        raise SystemExit('\n'.join(errors))
    dest = ROOT / '_site'
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir()
    for page in pages:
        shutil.copy2(page, dest / page.name)
    shutil.copytree(ROOT / 'assets', dest / 'assets')
    shutil.copytree(ROOT / 'data' / 'site', dest / 'data' / 'site',
                    ignore=shutil.ignore_patterns('*error*'))
    # Publish the current site as well: everything under docs/ (pages, assets, JSON data and
    # the archived pages from earlier sessions). The repository-root index.html redirects here,
    # so the entry point is the same whether Pages builds the branch directly or serves this
    # staged artifact.
    shutil.copytree(ROOT / 'docs', dest / 'docs', dirs_exist_ok=True)
    (dest / '.nojekyll').touch()
    print(f'Validated {len(pages)} pages; public-only artifact staged in _site/')

if __name__ == '__main__':
    main()

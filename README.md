<h1>triplespec <img src="images/favicon.jpeg" width="128" alt="triplespec logo" style="border-radius: 12px; vertical-align: middle;"></h1>

Write each definition once, in Turtle, and publish it in a ReSpec document.
`triplespec` is a small Python library and command-line tool for making an
editable HTML skeleton from RDF vocabularies and injecting vocabulary details
into that document.

## How it works

The Turtle files are the source of truth for term definitions. The HTML remains
the source for prose, figures, examples, and document structure:

```text
ontology.ttl ──> skeleton ──> spec.src.html (generate once, then edit)
spec.src.html + ontology.ttl ──> render ──> index.html
```

The generated skeleton contains an empty placeholder for each named OWL/RDFS
class or property and each named SKOS concept:

```html
<div data-rdf="http://www.w3.org/ns/sosa/Actuator"></div>
```

Rendering fills each placeholder with the triples for that IRI and leaves the
source document untouched. A placeholder for an IRI absent from the Turtle is
an error; vocabulary terms without placeholders produce warnings.

## Install

Install [Node.js](https://nodejs.org/) 26.12.1 or newer with npm, and
[uv](https://docs.astral.sh/uv/). The npm lockfile pins ReSpec 37.11.0, whose
command-line exporter is used to create each static HTML page. Install the
JavaScript and Python dependencies from the project root:

```sh
npm ci
npm run setup:browser
uv sync --group dev
```

Python 3.12 or newer is also required. `npm ci` installs the pinned ReSpec
executable and its dependencies; `npm run setup:browser` downloads the pinned
Puppeteer-managed Chromium browser. `uv sync` installs the Python package and
development tools.

## Command line

Pass one or more Turtle files to either command. Use the `triplespec` command
with a subcommand, or the dedicated `triplespec-skeleton` and
`triplespec-render` commands:

```sh
uv run triplespec skeleton ontology.ttl -o spec.src.html
# Edit spec.src.html, including its abstract, status, and editors.
uv run triplespec render spec.src.html ontology.ttl -o index.html
```

The render command always exports a static page; it does not provide a mode that
leaves ReSpec to run in the browser. Skeleton generation refuses to overwrite
an existing file unless `--force` is supplied. The source and output paths for
rendering must differ.

Chromium's sandbox is enabled by default. In restricted containers where the
sandbox cannot start, `render --disable-sandbox` opts out of that isolation; use
it only when rendering trusted source documents.


## Development

Install dependencies with `npm ci`, `npm run setup:browser`, and
`uv sync --group dev` first. The default test suite includes a real end-to-end
render through the ReSpec executable; it is not mocked and requires Node.js and
the installed npm dependencies. Run the test suite and Ruff checks with `uv`:

```sh
uv run pytest
uv run pytest -m integration
uv run ruff check .
uv run ruff format --check .
```

## Scope and limitations

- Placeholders in `data-include` files are not filled.
- Only English and untagged literal values are shown.
- Anonymous classes, such as unions, are left out.
- SKOS concepts are included as terms; concept schemes and collections are used
  as vocabulary structure, not listed as term entries.
- OWL and SKOS vocabularies are detected from their RDF types; no CLI type flag
  is needed.
- Static HTML generation requires Node.js 26.12.1+ and the project-installed ReSpec
  command-line exporter (`npm ci`).
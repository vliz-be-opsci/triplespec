"""Click command-line interface for triplespec."""

import subprocess
import tempfile
from pathlib import Path

import click

from .common import load
from .render import render_html
from .skeleton import create_skeleton

TURTLE_FILES = click.Path(
    exists=True, file_okay=True, dir_okay=False, readable=True, path_type=Path
)


@click.group()
def cli() -> None:
    """Create and render ReSpec documents from RDF vocabularies."""


@cli.command()
@click.argument("ttl", nargs=-1, required=True, type=TURTLE_FILES)
@click.option("-o", "--out", required=True, type=click.Path(path_type=Path))
@click.option("--force", is_flag=True, help="overwrite the output")
def skeleton(ttl: tuple[Path, ...], out: Path, force: bool) -> None:
    """Create an editable ReSpec skeleton from Turtle vocabularies."""
    if out.exists() and not force:
        raise click.ClickException(
            f"{out} exists; not overwriting your edits (use --force)"
        )

    graph = load(ttl)
    out.write_text(create_skeleton(graph, title=ttl[0].stem), encoding="utf-8")


@cli.command()
@click.argument(
    "src", type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path)
)
@click.argument("ttl", nargs=-1, required=True, type=TURTLE_FILES)
@click.option("-o", "--out", required=True, type=click.Path(path_type=Path))
@click.option(
    "--disable-sandbox",
    is_flag=True,
    help="disable Chromium's sandbox for restricted environments",
)
def render(src: Path, ttl: tuple[Path, ...], out: Path, disable_sandbox: bool) -> None:
    """Generate a static HTML document from a ReSpec source and Turtle vocabularies."""
    if src.resolve() == out.resolve():
        raise click.ClickException("output must differ from source")

    graph = load(ttl)
    try:
        result = render_html(src.read_text(encoding="utf-8"), graph)
    except ValueError as error:
        raise click.ClickException(f"{src}: {error}") from error

    for iri in result.missing_placeholders:
        click.echo(f"warning: no placeholder for {iri}", err=True)

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        prefix="_tmp_",
        suffix=src.suffix,
        dir=src.parent,
        delete=False,
    ) as temporary:
        temporary.write(result.html)
        temporary_path = Path(temporary.name)
    command = ["npx", "--no-install", "respec"]
    if disable_sandbox:
        command.append("--disable-sandbox")
    command.extend(["--src", str(temporary_path), "--out", str(out), "--use-local"])
    try:
        subprocess.run(
            command,
            check=True,
        )
    except FileNotFoundError as error:
        raise click.ClickException(
            "Node.js and npm are required; install project dependencies with `npm ci`"
        ) from error
    except subprocess.CalledProcessError as error:
        raise click.ClickException(
            "ReSpec export failed; check the Node.js and ReSpec installation"
        ) from error
    finally:
        temporary_path.unlink(missing_ok=True)

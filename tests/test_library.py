import os
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from rdflib import (
    DCTERMS,
    OWL,
    RDF,
    RDFS,
    SKOS,
    BNode,
    Graph,
    Literal,
    Namespace,
    URIRef,
)

import triplespec.cli as cli_module
from triplespec import create_skeleton, load, render_html, terms
from triplespec.cli import cli

EX = Namespace("https://example.test/vocab#")


def make_graph() -> Graph:
    graph = Graph()
    graph.bind("ex", EX)
    graph.add((EX.ontology, RDF.type, OWL.Ontology))
    graph.add((EX.ontology, DCTERMS.title, Literal("Example <vocabulary>")))
    graph.add((EX.Thing, RDF.type, OWL.Class))
    graph.add((EX.Thing, RDF.type, RDFS.Class))
    graph.add((EX.Thing, RDFS.label, Literal("A <thing> & more", lang="en")))
    graph.add((EX.Thing, RDFS.comment, Literal("Ne pas afficher", lang="fr")))
    graph.add((EX.Child, RDF.type, RDFS.Class))
    graph.add((EX.Child, RDFS.subClassOf, EX.Thing))
    graph.add((EX.relatedTo, RDF.type, OWL.ObjectProperty))
    return graph


def test_load_combines_turtle_files(tmp_path: Path) -> None:
    first = tmp_path / "first.ttl"
    second = tmp_path / "second.ttl"
    first.write_text("@prefix ex: <https://example.test/> . ex:a ex:p ex:b .")
    second.write_text("@prefix ex: <https://example.test/> . ex:c ex:p ex:d .")

    graph = load([first, second])

    assert len(graph) == 2


def test_terms_groups_named_resources_once() -> None:
    groups = list(terms(make_graph()))

    assert [heading for heading, _ in groups] == ["Classes", "Object properties"]
    class_terms = groups[0][1]
    assert class_terms == sorted([EX.Thing, EX.Child])
    assert len(class_terms) == len(set(class_terms))


def test_create_skeleton_includes_title_and_placeholders() -> None:
    skeleton = create_skeleton(make_graph(), title="fallback")

    assert "<title>Example &lt;vocabulary&gt;</title>" in skeleton
    assert f'<div data-rdf="{EX.Thing}"></div>' in skeleton
    assert f'<div data-rdf="{EX.Child}"></div>' in skeleton
    assert "<dfn>ex:Thing</dfn>" in skeleton


def test_render_html_injects_values_and_reports_missing_terms() -> None:
    graph = make_graph()
    source = f'<div data-rdf="{EX.Thing}"></div>'

    result = render_html(source, graph)

    assert "<dl>" in result.html
    assert "A &lt;thing&gt; &amp; more" in result.html
    assert "Ne pas afficher" not in result.html
    assert EX.Child in result.missing_placeholders
    assert EX.Thing not in result.missing_placeholders


def test_render_html_rejects_unknown_placeholder() -> None:
    with pytest.raises(ValueError, match="is not in the Turtle"):
        render_html('<div data-rdf="https://example.test/missing"></div>', make_graph())


def test_cli_generates_static_html(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.src.html"
    output = tmp_path / "index.html"
    turtle.write_text(
        """@prefix ex: <https://example.test/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
ex:Term rdf:type owl:Class ; rdfs:label "A term"@en .
""",
        encoding="utf-8",
    )

    runner = CliRunner()

    def fake_run(command: list[str], check: bool) -> None:
        assert check is True
        assert "A term" in Path(command[4]).read_text(encoding="utf-8")
        Path(command[6]).write_text(
            "<!DOCTYPE html><p>static export</p>", encoding="utf-8"
        )

    monkeypatch.setattr(cli_module.subprocess, "run", fake_run)
    skeleton_result = runner.invoke(cli, ["skeleton", str(turtle), "-o", str(source)])
    render_result = runner.invoke(
        cli,
        ["render", str(source), str(turtle), "-o", str(output)],
    )

    assert skeleton_result.exit_code == 0, skeleton_result.output
    assert render_result.exit_code == 0, render_result.output
    assert output.read_text(encoding="utf-8") == "<!DOCTYPE html><p>static export</p>"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("term_type", "label_property"),
    [("owl:Class", "rdfs:label"), ("skos:Concept", "skos:prefLabel")],
    ids=["owl", "skos"],
)
def test_cli_runs_real_respec_static_export(
    tmp_path: Path, term_type: str, label_property: str
) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.src.html"
    output = tmp_path / "index.html"
    turtle.write_text(
        f"""@prefix ex: <https://example.test/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
ex:Term rdf:type {term_type} ; {label_property} "A term from Turtle"@en .
""",
        encoding="utf-8",
    )
    executable = Path(sys.executable).with_name(
        "triplespec.exe" if os.name == "nt" else "triplespec"
    )
    skeleton_result = subprocess.run(
        [str(executable), "skeleton", str(turtle), "-o", str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    render_result = subprocess.run(
        [
            str(executable),
            "render",
            str(source),
            str(turtle),
            "-o",
            str(output),
            "--disable-sandbox",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert skeleton_result.returncode == 0, skeleton_result.stderr
    assert render_result.returncode == 0, render_result.stderr
    static_html = output.read_text(encoding="utf-8")
    assert 'name="generator" content="ReSpec 37.11.0"' in static_html
    assert "A term from Turtle" in static_html


def test_cli_shows_subcommands() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    render_help = runner.invoke(cli, ["render", "--help"])

    assert result.exit_code == 0
    assert "skeleton" in result.output
    assert "render" in result.output
    assert render_help.exit_code == 0
    assert "--no-respec" not in render_help.output
    assert "--disable-sandbox" in render_help.output


def test_terms_includes_each_named_term_group_in_order() -> None:
    graph = Graph()
    blank_class = BNode()
    graph.add((EX.ZClass, RDF.type, OWL.Class))
    graph.add((EX.AClass, RDF.type, RDFS.Class))
    graph.add((blank_class, RDF.type, OWL.Class))
    graph.add((EX.object, RDF.type, OWL.ObjectProperty))
    graph.add((EX.datatype, RDF.type, OWL.DatatypeProperty))
    graph.add((EX.other, RDF.type, RDF.Property))
    graph.add((EX.annotation, RDF.type, OWL.AnnotationProperty))
    graph.add((EX.annotation, RDF.type, RDF.Property))

    assert list(terms(graph)) == [
        ("Classes", [EX.AClass, EX.ZClass]),
        ("Object properties", [EX.object]),
        ("Datatype properties", [EX.datatype]),
        ("Other properties", sorted([EX.annotation, EX.other])),
    ]


def test_terms_includes_skos_concepts_once() -> None:
    graph = Graph()
    graph.add((EX.AConcept, RDF.type, SKOS.Concept))
    graph.add((EX.AConcept, RDF.type, OWL.Class))
    graph.add((EX.BConcept, RDF.type, SKOS.Concept))
    graph.add((BNode(), RDF.type, SKOS.Concept))

    assert list(terms(graph)) == [
        ("Classes", [EX.AConcept]),
        ("Concepts", [EX.BConcept]),
    ]


def test_create_skeleton_uses_skos_scheme_title_and_lists_concepts() -> None:
    graph = Graph()
    graph.bind("ex", EX)
    graph.add((EX.scheme, RDF.type, SKOS.ConceptScheme))
    graph.add((EX.scheme, SKOS.prefLabel, Literal("SKOS vocabulary", lang="en")))
    graph.add((EX.concept, RDF.type, SKOS.Concept))

    skeleton = create_skeleton(graph, title="fallback")

    assert "<title>SKOS vocabulary</title>" in skeleton
    assert "<h2>Concepts</h2>" in skeleton
    assert f'<div data-rdf="{EX.concept}"></div>' in skeleton


def test_render_html_injects_skos_concept_details() -> None:
    graph = Graph()
    graph.add((EX.concept, RDF.type, SKOS.Concept))
    graph.add((EX.concept, SKOS.prefLabel, Literal("A concept", lang="en")))
    graph.add((EX.concept, SKOS.altLabel, Literal("An alternate name", lang="en")))
    graph.add((EX.concept, SKOS.definition, Literal("A definition", lang="en")))
    graph.add((EX.concept, SKOS.scopeNote, Literal("A scope note", lang="en")))
    graph.add((EX.concept, SKOS.broader, EX.parent))
    graph.add((EX.concept, SKOS.inScheme, EX.scheme))

    result = render_html(f'<div data-rdf="{EX.concept}"></div>', graph)

    assert "A concept" in result.html
    assert "An alternate name" in result.html
    assert "A definition" in result.html
    assert "A scope note" in result.html
    assert "<dt>Broader</dt>" in result.html
    assert "<dt>In scheme</dt>" in result.html
    assert f'href="{EX.parent}"' in result.html
    assert f'href="{EX.scheme}"' in result.html
    assert result.missing_placeholders == ()


def test_create_skeleton_escapes_fallback_title_and_disambiguates_ids() -> None:
    graph = Graph()
    graph.bind("ex", EX)
    graph.add((EX["same.name"], RDF.type, OWL.Class))
    graph.add((EX["same-name"], RDF.type, OWL.Class))

    skeleton = create_skeleton(graph, title='Fallback <"title">')

    assert "<title>Fallback &lt;&quot;title&quot;&gt;</title>" in skeleton
    assert '<section id="ex-same-name">' in skeleton
    assert '<section id="ex-same-name-2">' in skeleton


def test_render_html_formats_all_fields_and_filters_literals() -> None:
    graph = Graph()
    graph.bind("ex", EX)
    subject = URIRef("https://example.test/vocab#Term?x=1&y=2")
    domain = URIRef("https://example.test/vocab#Domain")
    schema = Namespace("http://schema.org/")
    schemas = Namespace("https://schema.org/")
    graph.add((subject, RDF.type, OWL.Class))
    graph.add((subject, RDFS.label, Literal("Z <label>")))
    graph.add((subject, SKOS.prefLabel, Literal("Alpha", lang="EN")))
    graph.add((subject, SKOS.prefLabel, Literal("Français", lang="fr")))
    graph.add((subject, RDFS.comment, Literal("Comment")))
    graph.add((subject, SKOS.definition, Literal("Definition")))
    graph.add((subject, RDFS.comment, Literal("Kommentar", lang="de")))
    graph.add((subject, RDFS.subClassOf, EX.Parent))
    graph.add((subject, RDFS.subPropertyOf, EX.Parent))
    graph.add((subject, RDFS.domain, domain))
    graph.add((subject, schema.domainIncludes, EX.SchemaDomain))
    graph.add((subject, schemas.domainIncludes, EX.SchemasDomain))
    graph.add((subject, RDFS.range, EX.Range))
    graph.add((subject, schema.rangeIncludes, EX.SchemaRange))
    graph.add((subject, OWL.inverseOf, EX.inverse))
    source = f'<DIV DATA-RDF="{str(subject).replace("&", "&amp;")}"></DIV>'

    result = render_html(source, graph)

    for heading in (
        "Label",
        "Definition",
        "Type",
        "Subclass of",
        "Subproperty of",
        "Domain",
        "Range",
        "Inverse of",
    ):
        assert f"<dt>{heading}</dt>" in result.html
    assert "Alpha" in result.html
    assert "Z &lt;label&gt;" in result.html
    assert "Comment" in result.html
    assert "Definition" in result.html
    assert "Français" not in result.html
    assert "Kommentar" not in result.html
    assert 'href="https://example.test/vocab#Domain"' in result.html
    assert "?x=1&amp;y=2" in result.html
    assert result.missing_placeholders == ()


def test_render_html_leaves_nonempty_divs_unchanged() -> None:
    graph = make_graph()
    source = f'<div data-rdf="{EX.Thing}"><p>existing content</p></div>'

    result = render_html(source, graph)

    assert result.html == source
    assert EX.Thing in result.missing_placeholders


def test_cli_skeleton_preserves_existing_file_unless_forced(tmp_path: Path) -> None:
    turtle = tmp_path / "vocab.ttl"
    output = tmp_path / "spec.html"
    turtle.write_text("@prefix ex: <https://example.test/> . ex:a ex:p ex:b .")
    output.write_text("edited document")
    runner = CliRunner()

    refused = runner.invoke(cli, ["skeleton", str(turtle), "-o", str(output)])
    forced = runner.invoke(cli, ["skeleton", str(turtle), "-o", str(output), "--force"])

    assert refused.exit_code != 0
    assert "not overwriting" in refused.output
    assert forced.exit_code == 0, forced.output
    assert "<!DOCTYPE html>" in output.read_text(encoding="utf-8")


def test_cli_render_rejects_same_source_and_output(tmp_path: Path) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.html"
    turtle.write_text("@prefix ex: <https://example.test/> . ex:a ex:p ex:b .")
    source.write_text("<html></html>")

    result = CliRunner().invoke(
        cli, ["render", str(source), str(turtle), "-o", str(source)]
    )

    assert result.exit_code != 0
    assert "output must differ from source" in result.output


def test_cli_render_reports_unknown_placeholder(tmp_path: Path) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.html"
    output = tmp_path / "index.html"
    turtle.write_text("@prefix ex: <https://example.test/> . ex:a ex:p ex:b .")
    source.write_text('<div data-rdf="https://example.test/missing"></div>')

    result = CliRunner().invoke(
        cli,
        ["render", str(source), str(turtle), "-o", str(output)],
    )

    assert result.exit_code != 0
    assert "is not in the Turtle" in result.output
    assert not output.exists()


def test_cli_render_warns_for_terms_without_placeholders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.html"
    output = tmp_path / "index.html"
    turtle.write_text(
        """@prefix ex: <https://example.test/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
ex:Term rdf:type owl:Class .
ex:Unused rdf:type owl:Class .
""",
        encoding="utf-8",
    )
    source.write_text('<div data-rdf="https://example.test/Term"></div>')
    monkeypatch.setattr(
        cli_module.subprocess,
        "run",
        lambda command, check: Path(command[6]).write_text(
            "static export", encoding="utf-8"
        ),
    )

    result = CliRunner().invoke(
        cli,
        ["render", str(source), str(turtle), "-o", str(output)],
    )

    assert result.exit_code == 0, result.output
    assert "warning: no placeholder for https://example.test/Unused" in result.output
    assert output.exists()


def test_cli_skeleton_and_render_handle_skos_without_vocabulary_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.src.html"
    output = tmp_path / "index.html"
    turtle.write_text(
        """@prefix ex: <https://example.test/> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
ex:scheme a skos:ConceptScheme ; dcterms:title "SKOS vocabulary" .
ex:concept a skos:Concept ; skos:prefLabel "A SKOS concept"@en .
""",
        encoding="utf-8",
    )
    runner = CliRunner()
    skeleton_result = runner.invoke(cli, ["skeleton", str(turtle), "-o", str(source)])
    exported_sources: list[str] = []

    def fake_run(command: list[str], check: bool) -> None:
        exported_sources.append(Path(command[4]).read_text(encoding="utf-8"))
        Path(command[6]).write_text("static export", encoding="utf-8")

    monkeypatch.setattr(cli_module.subprocess, "run", fake_run)
    render_result = runner.invoke(
        cli, ["render", str(source), str(turtle), "-o", str(output)]
    )

    assert skeleton_result.exit_code == 0, skeleton_result.output
    assert render_result.exit_code == 0, render_result.output
    assert len(exported_sources) == 1
    assert "SKOS vocabulary" in exported_sources[0]
    assert "A SKOS concept" in exported_sources[0]
    assert output.read_text(encoding="utf-8") == "static export"


def test_cli_respec_runs_export_with_rendered_temporary_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.src.html"
    output = tmp_path / "index.html"
    turtle.write_text(
        """@prefix ex: <https://example.test/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
ex:Term rdf:type owl:Class ; rdfs:label "A term"@en .
""",
        encoding="utf-8",
    )
    source.write_text('<div data-rdf="https://example.test/Term"></div>')
    calls: list[list[str]] = []
    temporary_sources: list[Path] = []

    def fake_run(command: list[str], check: bool) -> None:
        calls.append(command)
        temporary_source = Path(command[4])
        temporary_sources.append(temporary_source)
        assert command[:3] == ["npx", "--no-install", "respec"]
        assert temporary_source.parent == source.parent
        assert temporary_source.suffix == source.suffix
        assert "A term" in temporary_source.read_text(encoding="utf-8")
        assert check is True
        Path(command[6]).write_text("static export", encoding="utf-8")

    monkeypatch.setattr(cli_module.subprocess, "run", fake_run)
    result = CliRunner().invoke(
        cli, ["render", str(source), str(turtle), "-o", str(output)]
    )

    assert result.exit_code == 0, result.output
    assert calls == [
        [
            "npx",
            "--no-install",
            "respec",
            "--src",
            str(temporary_sources[0]),
            "--out",
            str(output),
            "--use-local",
        ]
    ]
    assert not temporary_sources[0].exists()
    assert output.read_text(encoding="utf-8") == "static export"


def test_cli_respec_cleans_temporary_source_after_export_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.src.html"
    output = tmp_path / "index.html"
    turtle.write_text("@prefix ex: <https://example.test/> . ex:a ex:p ex:b .")
    source.write_text("<html></html>")
    temporary_sources: list[Path] = []

    def failed_run(command: list[str], check: bool) -> None:
        temporary_sources.append(Path(command[4]))
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(cli_module.subprocess, "run", failed_run)
    result = CliRunner().invoke(
        cli, ["render", str(source), str(turtle), "-o", str(output)]
    )

    assert result.exit_code != 0
    assert "ReSpec export failed" in result.output
    assert len(temporary_sources) == 1
    assert not temporary_sources[0].exists()


def test_cli_reports_missing_node_and_cleans_temporary_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    turtle = tmp_path / "vocab.ttl"
    source = tmp_path / "spec.src.html"
    output = tmp_path / "index.html"
    turtle.write_text("@prefix ex: <https://example.test/> . ex:a ex:p ex:b .")
    source.write_text("<html></html>")
    temporary_sources: list[Path] = []

    def missing_node(command: list[str], check: bool) -> None:
        temporary_sources.append(Path(command[4]))
        raise FileNotFoundError("npx")

    monkeypatch.setattr(cli_module.subprocess, "run", missing_node)
    result = CliRunner().invoke(
        cli, ["render", str(source), str(turtle), "-o", str(output)]
    )

    assert result.exit_code != 0
    assert "Node.js and npm are required" in result.output
    assert len(temporary_sources) == 1
    assert not temporary_sources[0].exists()

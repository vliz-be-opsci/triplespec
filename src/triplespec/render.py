"""Inject RDF term details into the HTML placeholders in a ReSpec source."""

import re
from dataclasses import dataclass
from html import escape, unescape

from rdflib import OWL, RDF, RDFS, SKOS, Graph, Literal, URIRef

from .common import SCHEMA, SCHEMAS, terms

# Default fields shown per term.
FIELDS = (
    ("Label", (RDFS.label, SKOS.prefLabel)),
    ("Alternative label", (SKOS.altLabel,)),
    ("Hidden label", (SKOS.hiddenLabel,)),
    ("Definition", (SKOS.definition, RDFS.comment)),
    ("Scope note", (SKOS.scopeNote,)),
    ("Example", (SKOS.example,)),
    ("Notation", (SKOS.notation,)),
    ("Type", (RDF.type,)),
    ("Subclass of", (RDFS.subClassOf,)),
    ("Subproperty of", (RDFS.subPropertyOf,)),
    ("Domain", (RDFS.domain, SCHEMA.domainIncludes, SCHEMAS.domainIncludes)),
    ("Range", (RDFS.range, SCHEMA.rangeIncludes, SCHEMAS.rangeIncludes)),
    ("Inverse of", (OWL.inverseOf,)),
    ("Broader", (SKOS.broader, SKOS.broaderTransitive)),
    ("Narrower", (SKOS.narrower, SKOS.narrowerTransitive)),
    ("Related", (SKOS.related,)),
    (
        "Mapping",
        (
            SKOS.broadMatch,
            SKOS.narrowMatch,
            SKOS.relatedMatch,
            SKOS.closeMatch,
            SKOS.exactMatch,
        ),
    ),
    ("In scheme", (SKOS.inScheme, SKOS.topConceptOf)),
)

PLACEHOLDER = re.compile(
    r'(<div\b[^>]*?\bdata-rdf="([^"]+)"[^>]*>)\s*</div>', re.IGNORECASE
)


@dataclass(frozen=True)
class RenderResult:
    """Rendered HTML and vocabulary terms that have no matching placeholder."""

    html: str
    missing_placeholders: tuple[URIRef, ...]


def render_html(source_html: str, graph: Graph) -> RenderResult:
    """Inject RDF into ReSpec source and report terms without placeholders.

    This does not execute ReSpec or produce a static page. A placeholder for an
    IRI absent from the graph raises ``ValueError``. Only English and untagged
    literal values are included in the generated details.
    """
    used: set[URIRef] = set()

    def value(term: URIRef | Literal) -> str:
        if isinstance(term, URIRef):
            name = graph.namespace_manager.normalizeUri(term).strip("<>")
            return f'<a href="{escape(str(term))}">{escape(name)}</a>'
        return escape(str(term))

    def fill(match: re.Match[str]) -> str:
        iri = URIRef(unescape(match[2]))
        if (iri, None, None) not in graph:
            raise ValueError(f"{iri} is not in the Turtle")
        used.add(iri)
        rows = [f"<dt>IRI</dt><dd><code>{escape(str(iri))}</code></dd>"]
        for label, predicates in FIELDS:
            values = {
                obj
                for predicate in predicates
                for obj in graph.objects(iri, predicate)
                if isinstance(obj, URIRef)
                or (
                    isinstance(obj, Literal)
                    and (obj.language is None or obj.language.lower() == "en")
                )
            }
            if values:
                rows.append(
                    f"<dt>{label}</dt>"
                    + "".join(
                        f"<dd>{value(item)}</dd>" for item in sorted(values, key=str)
                    )
                )
        return f"{match[1]}<dl>{''.join(rows)}</dl></div>"

    rendered = PLACEHOLDER.sub(fill, source_html)
    missing = tuple(iri for _, iris in terms(graph) for iri in iris if iri not in used)
    return RenderResult(rendered, missing)

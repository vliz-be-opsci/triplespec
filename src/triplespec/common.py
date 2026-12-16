"""Shared RDF loading and vocabulary term discovery."""

from collections.abc import Iterable, Iterator
from pathlib import Path

from rdflib import OWL, RDF, RDFS, SKOS, Graph, Namespace, URIRef

SCHEMA = Namespace("http://schema.org/")
SCHEMAS = Namespace("https://schema.org/")

KINDS = (
    ("Classes", (OWL.Class, RDFS.Class)),
    ("Object properties", (OWL.ObjectProperty,)),
    ("Datatype properties", (OWL.DatatypeProperty,)),
    ("Other properties", (RDF.Property, OWL.AnnotationProperty)),
    ("Concepts", (SKOS.Concept,)),
)


def load(paths: Iterable[str | Path]) -> Graph:
    """Load one or more Turtle files into a single RDF graph."""
    graph = Graph()
    for path in paths:
        graph.parse(str(path), format="turtle")
    return graph


def terms(graph: Graph) -> Iterator[tuple[str, list[URIRef]]]:
    """Yield ordered term groups, listing each named term only once."""
    seen: set[URIRef] = set()
    for heading, types in KINDS:
        found = {
            subject
            for term_type in types
            for subject in graph.subjects(RDF.type, term_type)
            if isinstance(subject, URIRef)
        } - seen
        seen.update(found)
        if found:
            yield heading, sorted(found)

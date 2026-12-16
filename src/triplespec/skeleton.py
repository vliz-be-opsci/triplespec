"""Generate the initial HTML structure for a vocabulary specification."""

import json
import re
from html import escape

from rdflib import DCTERMS, OWL, RDF, SKOS, Graph

from .common import terms


def create_skeleton(graph: Graph, *, title: str = "ontology") -> str:
    """Return a ReSpec HTML skeleton with an empty placeholder for each term."""
    ontology = next(graph.subjects(RDF.type, OWL.Ontology), None)
    scheme = next(graph.subjects(RDF.type, SKOS.ConceptScheme), None)
    document_title = (
        (ontology and graph.value(ontology, DCTERMS.title))
        or (
            scheme
            and (
                graph.value(scheme, DCTERMS.title)
                or graph.value(scheme, SKOS.prefLabel)
            )
        )
        or title
    )
    title = str(document_title)
    config = {"specStatus": "base", "editors": [{"name": "TODO"}]}

    body: list[str] = []
    ids: set[str] = set()
    for heading, iris in terms(graph):
        body.append(f"<section>\n<h2>{heading}</h2>")
        for iri in iris:
            name = graph.namespace_manager.normalizeUri(iri).strip("<>")
            base = re.sub(r"[^\w-]+", "-", name).strip("-")
            section_id = base
            suffix = 2
            while section_id in ids:
                section_id = f"{base}-{suffix}"
                suffix += 1
            ids.add(section_id)
            body.append(
                f'<section id="{section_id}">\n'
                f"<h3><dfn>{escape(name)}</dfn></h3>\n"
                f'<div data-rdf="{escape(str(iri))}"></div>\n</section>'
            )
        body.append("</section>")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{escape(title)}</title>
<script class="remove" src="https://www.w3.org/Tools/respec/respec-w3c"></script>
<script class="remove">var respecConfig = {json.dumps(config, indent=2)};</script>
</head>
<body>
<section id="abstract"><p>TODO: abstract.</p></section>
<section id="sotd"><p>TODO: status.</p></section>
{chr(10).join(body)}
</body>
</html>
"""

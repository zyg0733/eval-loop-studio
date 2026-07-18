import re
from html.parser import HTMLParser
from pathlib import Path
from typing import override

from fastapi import FastAPI
from fastapi.testclient import TestClient

from eval_loop_studio.web import install_web

PROJECT = Path(__file__).parents[2]
STATIC = PROJECT / "src" / "eval_loop_studio" / "static"


class TemplateProbe(HTMLParser):
    """Collect observable table, candidate, and form structure from rendered HTML."""

    start_tags: list[tuple[str, tuple[tuple[str, str | None], ...]]]
    headers: list[str]
    candidate_attrs: tuple[tuple[str, str | None], ...]
    candidate_text: str
    _header_parts: list[str] | None
    _candidate_parts: list[str] | None

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.start_tags = []
        self.headers = []
        self.candidate_attrs = ()
        self.candidate_text = ""
        self._header_parts = None
        self._candidate_parts = None

    @override
    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        attributes = tuple(attrs)
        self.start_tags.append((tag, attributes))
        if tag == "th":
            self._header_parts = []
        if tag == "pre" and ("id", "candidate-output") in attributes:
            self.candidate_attrs = attributes
            self._candidate_parts = []

    @override
    def handle_endtag(self, tag: str) -> None:
        if tag == "th" and self._header_parts is not None:
            self.headers.append("".join(self._header_parts).strip())
            self._header_parts = None
        if tag == "pre" and self._candidate_parts is not None:
            self.candidate_text = "".join(self._candidate_parts)
            self._candidate_parts = None

    @override
    def handle_data(self, data: str) -> None:
        if self._header_parts is not None:
            self._header_parts.append(data)
        if self._candidate_parts is not None:
            self._candidate_parts.append(data)


def rendered_probe(path: str) -> TemplateProbe:
    app = FastAPI()
    install_web(app)
    response = TestClient(app).get(path)
    assert response.status_code == 200
    probe = TemplateProbe()
    probe.feed(response.text)
    return probe


def exact_css_rule(styles: str, selector: str) -> str:
    matches = [
        styles[rule.start(2) : rule.end(2)]
        for rule in re.finditer(r"([^{}]+)\{([^{}]*)\}", styles)
        if styles[rule.start(1) : rule.end(1)].strip() == selector
    ]
    assert len(matches) == 1, f"Expected one exact {selector!r} CSS rule"
    return matches[0]


def js_block(script: str, declaration: str) -> str:
    start = script.index(declaration)
    opening = script.index("{", start)
    depth = 0
    for position in range(opening, len(script)):
        character = script[position]
        if character == "{":
            depth += 1
            continue
        if character != "}":
            continue
        depth -= 1
        if depth == 0:
            return script[start : position + 1]
    message = f"Unclosed JavaScript block: {declaration}"
    raise AssertionError(message)


def tag_position(
    probe: TemplateProbe,
    tag: str,
    attribute: str,
    value: str,
) -> int:
    for position, (actual_tag, attrs) in enumerate(probe.start_tags):
        if actual_tag == tag and (attribute, value) in attrs:
            return position
    message = f"Missing <{tag}> with {attribute}={value}"
    raise AssertionError(message)

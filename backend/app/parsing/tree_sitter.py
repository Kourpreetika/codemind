"""Extract symbols with Tree-sitter. A missing or failing grammar returns no symbols."""

import importlib
import logging
import re

from tree_sitter import Language, Node, Parser, Query, QueryCursor

from app.parsing.symbols import Symbol

logger = logging.getLogger(__name__)

_GRAMMARS: dict[str, tuple[str, str]] = {
    "python": ("tree_sitter_python", "language"),
    "javascript": ("tree_sitter_javascript", "language"),
    "jsx": ("tree_sitter_javascript", "language"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
    "tsx": ("tree_sitter_typescript", "language_tsx"),
    "java": ("tree_sitter_java", "language"),
    "c": ("tree_sitter_c", "language"),
    "cpp": ("tree_sitter_cpp", "language"),
    "go": ("tree_sitter_go", "language"),
    "rust": ("tree_sitter_rust", "language"),
    "sql": ("tree_sitter_sql", "language"),
    "html": ("tree_sitter_html", "language"),
    "css": ("tree_sitter_css", "language"),
    "json": ("tree_sitter_json", "language"),
    "yaml": ("tree_sitter_yaml", "language"),
}

_QUERY_LANGUAGE = {
    "jsx": "javascript",
    "tsx": "typescript",
}

_QUERIES: dict[str, str] = {
    "python": """
        (function_definition name: (identifier) @name) @item
        (class_definition name: (identifier) @name) @item
        (import_statement) @item
        (import_from_statement) @item
    """,
    "javascript": """
        (function_declaration name: (identifier) @name) @item
        (class_declaration name: (identifier) @name) @item
        (method_definition name: (property_identifier) @name) @item
        (lexical_declaration (variable_declarator name: (identifier) @name value: (arrow_function))) @item
        (lexical_declaration (variable_declarator name: (identifier) @name value: (function_expression))) @item
        (import_statement) @item
        (call_expression function: (member_expression property: (property_identifier) @method)) @item
    """,
    "typescript": """
        (function_declaration name: (identifier) @name) @item
        (class_declaration name: (type_identifier) @name) @item
        (method_definition name: (property_identifier) @name) @item
        (lexical_declaration (variable_declarator name: (identifier) @name value: (arrow_function))) @item
        (lexical_declaration (variable_declarator name: (identifier) @name value: (function_expression))) @item
        (import_statement) @item
        (call_expression function: (member_expression property: (property_identifier) @method)) @item
    """,
    "java": """
        (class_declaration name: (identifier) @name) @item
        (method_declaration name: (identifier) @name) @item
        (import_declaration) @item
    """,
    "c": """
        (function_definition declarator: (function_declarator declarator: (_) @name)) @item
        (preproc_include) @item
    """,
    "cpp": """
        (function_definition declarator: (function_declarator declarator: (_) @name)) @item
        (class_specifier name: (type_identifier) @name) @item
        (preproc_include) @item
    """,
    "go": """
        (function_declaration name: (identifier) @name) @item
        (method_declaration name: (field_identifier) @name) @item
        (import_spec) @item
    """,
    "rust": """
        (function_item name: (identifier) @name) @item
        (struct_item name: (type_identifier) @name) @item
        (use_declaration) @item
    """,
    "sql": "(statement) @item",
    "css": "(rule_set) @item",
}

_IMPORT_TYPES = {
    "import_statement",
    "import_from_statement",
    "import_declaration",
    "import_spec",
    "use_declaration",
    "preproc_include",
}
_CLASS_TYPES = {"class_definition", "class_declaration", "class_specifier", "struct_item"}
_PARENT_TYPES = _CLASS_TYPES | {"impl_item", "interface_declaration"}
_FUNCTION_TYPES = {
    "function_definition",
    "function_declaration",
    "function_item",
    "method_definition",
    "method_declaration",
    "lexical_declaration",
}
_METHOD_TYPES = {"method_definition", "method_declaration"}
_ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "route", "head", "options"}
_ROUTE_OBJECTS = {"app", "router", "api", "bp"}
_NAME_TYPES = {"identifier", "type_identifier", "property_identifier", "field_identifier"}
_COMPONENT_LANGUAGES = {"jsx", "tsx"}
_DOCUMENT_TYPES = {"json": "config", "yaml": "config", "html": "text_chunk"}
_GO_RECEIVER = re.compile(r"([A-Za-z_]\w*)\s*\)\s*$")

_languages: dict[str, Language] = {}
_unavailable: set[str] = set()
_compiled: dict[str, Query | None] = {}


def extract_tree_sitter(language: str, source: str, *, line_limit: int) -> list[Symbol]:
    grammar = language_for(language)
    if grammar is None:
        return []
    tree = Parser(grammar).parse(source.encode("utf-8"))
    if language in _DOCUMENT_TYPES:
        return _document_symbol(language, source, tree.root_node, line_limit)
    query = _query_for(language, grammar)
    if query is None:
        return []
    symbols: list[Symbol] = []
    for _pattern, captures in QueryCursor(query).matches(tree.root_node):
        nodes = captures.get("item") or []
        if not nodes:
            continue
        symbol = _symbol_from_node(language, nodes[0], captures.get("name") or [])
        if symbol is not None:
            symbols.append(symbol)
    return symbols


def language_for(language: str) -> Language | None:
    if language in _unavailable:
        return None
    cached = _languages.get(language)
    if cached is not None:
        return cached
    spec = _GRAMMARS.get(language)
    if spec is None:
        return None
    module_name, attribute = spec
    try:
        module = importlib.import_module(module_name)
        loaded = Language(getattr(module, attribute)())
    except Exception:
        logger.exception("tree-sitter grammar for %s is unavailable", language)
        _unavailable.add(language)
        return None
    _languages[language] = loaded
    return loaded


def _query_for(language: str, grammar: Language) -> Query | None:
    if language in _compiled:
        return _compiled[language]
    source = _QUERIES.get(_QUERY_LANGUAGE.get(language, language))
    if source is None:
        _compiled[language] = None
        return None
    try:
        compiled = Query(grammar, source)
    except Exception:
        logger.exception("tree-sitter query for %s failed", language)
        _compiled[language] = None
        return None
    _compiled[language] = compiled
    return compiled


def _document_symbol(language: str, source: str, root: Node, line_limit: int) -> list[Symbol]:
    if root.has_error:
        return []
    line_count = len(source.splitlines())
    if line_count < 1 or line_count > line_limit:
        return []
    return [Symbol("document", _DOCUMENT_TYPES[language], None, 1, line_count)]


def _symbol_from_node(language: str, node: Node, name_nodes: list[Node]) -> Symbol | None:
    if node.type == "ERROR":
        return None
    start, end = _span(node)
    if end < start:
        return None
    if node.type == "call_expression":
        route = _route_label(node)
        if route is None:
            return None
        return Symbol(route, "endpoint", _parent_name(node, language), start, end)
    if node.type == "rule_set":
        selector = _selector(node)
        if selector is None:
            return None
        return Symbol(selector, "declaration", None, start, end)
    if node.type == "statement":
        preview = _first_line(node)
        if preview is None:
            return None
        return Symbol(preview, "query", None, start, end)
    if node.type in _IMPORT_TYPES:
        label = _first_line(node)
        if label is None:
            return None
        return Symbol(label, "import", None, start, end)
    name = _capture_name(name_nodes) or _named_child(node)
    parent = _parent_name(node, language)
    if node.type in _CLASS_TYPES:
        if name is None:
            return None
        return Symbol(name, "class", None, start, end)
    if node.type not in _FUNCTION_TYPES and node.type not in _METHOD_TYPES:
        return None
    if name is None:
        return None
    if node.type in _METHOD_TYPES or (parent and node.type in _FUNCTION_TYPES):
        kind = "method"
    elif language in _COMPONENT_LANGUAGES and name[:1].isupper():
        kind = "component"
    else:
        kind = "function"
    return Symbol(name, kind, parent, start, end)


def _span(node: Node) -> tuple[int, int]:
    current = node
    parent = node.parent
    if parent is not None and parent.type in {"decorated_definition", "export_statement"}:
        current = parent
    return _start_line(current), _end_line(current)


def _start_line(node: Node) -> int:
    return int(node.start_point.row) + 1


def _end_line(node: Node) -> int:
    row = int(node.end_point.row)
    column = int(node.end_point.column)
    if column == 0 and row > int(node.start_point.row):
        return row
    return row + 1


def _parent_name(node: Node, language: str) -> str | None:
    current = node.parent
    while current is not None:
        if current.type in _PARENT_TYPES:
            name = _named_child(current)
            if name:
                return name
        current = current.parent
    if language == "go" and node.type == "method_declaration":
        return _go_receiver(node)
    return None


def _go_receiver(node: Node) -> str | None:
    for child in node.children:
        if child.type != "parameter_list" or not child.text:
            continue
        match = _GO_RECEIVER.search(child.text.decode("utf-8", errors="replace"))
        if match:
            return match.group(1)
        return None
    return None


def _route_label(node: Node) -> str | None:
    function = node.child_by_field_name("function")
    if function is None or function.type != "member_expression":
        return None
    prop = function.child_by_field_name("property")
    obj = function.child_by_field_name("object")
    if prop is None or obj is None or not prop.text or not obj.text:
        return None
    method = prop.text.decode("utf-8", errors="replace")
    receiver = obj.text.decode("utf-8", errors="replace")
    if method not in _ROUTE_METHODS or obj.type != "identifier" or receiver not in _ROUTE_OBJECTS:
        return None
    arguments = node.child_by_field_name("arguments")
    if arguments is not None:
        for child in arguments.children:
            if child.type not in {"string", "template_string"} or not child.text:
                continue
            raw = child.text.decode("utf-8", errors="replace").strip()
            if len(raw) >= 2 and raw[0] in {"'", '"', "`"} and raw[-1] == raw[0]:
                raw = raw[1:-1].strip()
            if raw:
                return _collapse(raw)
    return method


def _selector(node: Node) -> str | None:
    if not node.text:
        return None
    text = node.text.decode("utf-8", errors="replace")
    selector = text.split("{", 1)[0]
    return _collapse(selector)


def _first_line(node: Node) -> str | None:
    if not node.text:
        return None
    text = node.text.decode("utf-8", errors="replace").strip()
    if not text:
        return None
    return _collapse(text.splitlines()[0])


def _capture_name(nodes: list[Node]) -> str | None:
    if not nodes or not nodes[0].text:
        return None
    return _collapse(nodes[0].text.decode("utf-8", errors="replace"))


def _named_child(node: Node) -> str | None:
    named = node.child_by_field_name("name") or node.child_by_field_name("type")
    if named is not None and named.text:
        return _collapse(named.text.decode("utf-8", errors="replace"))
    for child in node.children:
        if child.type in _NAME_TYPES and child.text:
            return _collapse(child.text.decode("utf-8", errors="replace"))
    return None


def _collapse(value: str) -> str | None:
    text = " ".join(value.split())
    if not text:
        return None
    return text[:200]

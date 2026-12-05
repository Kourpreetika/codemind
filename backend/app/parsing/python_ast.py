"""Extract Python symbols with the standard library AST."""

import ast

from app.parsing.symbols import Symbol

_ROUTE_NAMES = {"get", "post", "put", "patch", "delete", "route", "head", "options"}
_SQL_STARTS = {"SELECT", "INSERT", "UPDATE", "DELETE", "CREATE", "WITH", "ALTER", "DROP"}


def extract_python(source: str) -> list[Symbol]:
    tree = ast.parse(source)
    symbols: list[Symbol] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            symbols.append(_import_symbol(node))
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(_function_symbol(node, parent=None))
            continue
        if isinstance(node, ast.ClassDef):
            symbols.append(Symbol(node.name, "class", None, _start(node), _end(node)))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append(_function_symbol(child, parent=node.name))
                else:
                    constant = _constant_symbol(child, parent=node.name)
                    if constant is not None:
                        symbols.append(constant)
            continue
        constant = _constant_symbol(node, parent=None)
        if constant is not None:
            symbols.append(constant)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            query = _sql_symbol(node)
            if query is not None:
                symbols.append(query)
    return symbols


def _function_symbol(node: ast.FunctionDef | ast.AsyncFunctionDef, parent: str | None) -> Symbol:
    route = _route_name(node)
    if route is not None:
        return Symbol(route, "endpoint", parent, _start(node), _end(node))
    kind = "method" if parent else "function"
    return Symbol(node.name, kind, parent, _start(node), _end(node))


def _route_name(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Attribute):
            name = target.attr
        elif isinstance(target, ast.Name):
            name = target.id
        else:
            continue
        if name.lower() not in _ROUTE_NAMES:
            continue
        if isinstance(decorator, ast.Call):
            for argument in decorator.args:
                if isinstance(argument, ast.Constant) and isinstance(argument.value, str) and argument.value.strip():
                    return _clean(argument.value)
        return node.name
    return None


def _import_symbol(node: ast.Import | ast.ImportFrom) -> Symbol:
    if isinstance(node, ast.Import):
        name = ", ".join(alias.name for alias in node.names)
    else:
        name = node.module or ", ".join(alias.name for alias in node.names)
    return Symbol(_clean(name), "import", None, node.lineno, _end(node))


def _constant_symbol(node: ast.AST, parent: str | None) -> Symbol | None:
    names: list[str] = []
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and _is_constant_name(target.id):
                names.append(target.id)
    elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        if _is_constant_name(node.target.id):
            names.append(node.target.id)
    if not names or not hasattr(node, "lineno"):
        return None
    return Symbol(names[0], "config", parent, node.lineno, _end(node))


def _sql_symbol(node: ast.Constant) -> Symbol | None:
    if not isinstance(node.value, str) or getattr(node, "lineno", None) is None:
        return None
    text = node.value.strip()
    if len(text) < 12:
        return None
    first = text.split(maxsplit=1)[0].upper()
    if first not in _SQL_STARTS:
        return None
    return Symbol(_clean(text), "query", None, node.lineno, _end(node))


def _is_constant_name(name: str) -> bool:
    return len(name) > 1 and name.isupper()


def _start(node: ast.AST) -> int:
    decorators = getattr(node, "decorator_list", None)
    if decorators:
        return int(decorators[0].lineno)
    return int(node.lineno)


def _end(node: ast.AST) -> int:
    end_line = getattr(node, "end_lineno", None)
    if isinstance(end_line, int):
        return end_line
    return int(node.lineno)


def _clean(value: str) -> str:
    return " ".join(value.split())[:200]

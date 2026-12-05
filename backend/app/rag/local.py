"""Answer from retrieved source when no Gemini key is configured."""

import re

from app.core.config import get_settings
from app.rag.gemini import Draft
from app.rag.prompt import Task
from app.retrieval.service import SearchHit

_STOP = frozenset(
    """
    a an the of to in on for and or is are was were be this that what does do
    how why where which file function from with about into over say tell explain
    please all can could would should working work works happen happens just
    """.split()
)
_GENERIC = frozenset({"repository", "repo", "project", "code", "app", "application", "codebase"})
_SKIP_CALLS = frozenset(
    """
    map filter foreach reduce push pop slice splice split join trim includes find
    some every keys values entries stringify parse log then catch finally
    promise set map date json math object array string number boolean
    console require useeffect usestate usecallback usememo
    get post put patch delete router res req status json send end next
    asynchandler requireauth safeparse parseint
    findmany findfirst findunique createmany create updatemany update deletemany
    return await async throw switch while yield function const class export import
    preventdefault stoppropagation signout signin logout login navigate disconnect
    connect reload replace push fetch signtoken setauthcookie clearauthcookie
    compare hash comparesync hashsync
    """.split()
)
_MAX_CHUNKS = 8
_MAX_SENTENCES = 24
_ALIASES = {
    "saved": {"save", "saves", "saving", "store", "stored", "stores", "persist", "persisted", "create", "creates", "insert", "write", "writes"},
    "save": {"saved", "saves", "saving", "store", "stored", "create", "creates", "insert", "write"},
    "stored": {"store", "stored", "stores", "save", "saved", "persist", "create", "creates"},
    "store": {"stored", "stores", "save", "saved", "persist", "create"},
    "persist": {"persisted", "save", "saved", "store", "stored", "create"},
    "deleted": {"delete", "deletes", "removed", "remove", "removes"},
    "updated": {"update", "updates", "updating"},
    "database": {"prisma", "record", "records", "table"},
}


def generate_locally(task: Task, question: str, hits: list[SearchHit]) -> Draft:
    """Explain the question from the relevant source, one paragraph per place."""
    del task
    selected = _relevant(question, hits)
    paragraphs: list[str] = []
    cited: list[int] = []
    seen: list[str] = []
    for hit in selected:
        paragraph = _explain(question, hit, seen)
        if not paragraph:
            continue
        paragraphs.append(paragraph)
        number = hits.index(hit) + 1
        if number not in cited:
            cited.append(number)
        if _sentence_count(" ".join(paragraphs)) >= _MAX_SENTENCES:
            break
    if not paragraphs:
        return Draft(answer="Nothing in this repository answers that.", cited=[])
    if len(paragraphs) == 1 and _sentence_count(paragraphs[0]) <= 1:
        return Draft(answer=paragraphs[0], cited=cited)
    opening = _opening(question)
    return Draft(answer=(opening + "\n\n" + "\n\n".join(paragraphs)).strip(), cited=cited)


def _relevant(question: str, hits: list[SearchHit]) -> list[SearchHit]:
    ordered = [hit for hit in _ordered(question, hits) if _direct(hit)]
    chosen = [hit for hit in ordered if _about(question, hit)]
    if chosen and asks_about_saving(question):
        writes = [hit for hit in chosen if "prisma." in hit.code_content and _writes(hit.code_content)]
        others = [hit for hit in chosen if hit not in writes]
        picked: list[SearchHit] = []
        seen_files: set[str] = set()
        for hit in writes:
            if hit.file_path in seen_files:
                continue
            seen_files.add(hit.file_path)
            picked.append(hit)
            if len(picked) == 5:
                break
        chosen = [*picked, *others]
    if chosen:
        return chosen[:_MAX_CHUNKS]
    if _overview(question):
        documents = [hit for hit in ordered if _is_document(hit)]
        if documents:
            return documents[:3]
    return ordered[:4]


def _about(question: str, hit: SearchHit) -> bool:
    path_mentions = _mentions(question, f"{hit.file_path} {hit.symbol_name or ''}")
    body_mentions = _mentions(question, hit.code_content)
    if _is_document(hit):
        return path_mentions + body_mentions > 0 or _overview(question)
    if asks_about_saving(question) and _writes(hit.code_content):
        return True
    return path_mentions > 0 or body_mentions >= 2


def _overview(question: str) -> bool:
    text = question.lower()
    if re.search(r"\b(technolog|tech stack|libraries|frameworks)\b", text):
        return True
    return bool(
        re.search(r"\b(what|purpose|overview|about)\b", text)
        and re.search(r"\b(repo|repository|project|app|application|codebase)\b", text)
    )


def _ordered(question: str, hits: list[SearchHit]) -> list[SearchHit]:
    ranked = [hit for hit in hits if not _noise(hit)]
    ranked.sort(
        key=lambda hit: (
            len(_tokens(question) & _tokens(f"{hit.code_content} {hit.file_path}")),
            hit.hybrid_score,
        ),
        reverse=True,
    )
    return ranked


def _direct(hit: SearchHit) -> bool:
    settings = get_settings()
    return hit.keyword_score > 0 or hit.semantic_similarity >= settings.retrieval_min_similarity


def _noise(hit: SearchHit) -> bool:
    path = hit.file_path.lower()
    if path.endswith("package-lock.json") or path.endswith(".gitignore") or "node_modules" in path:
        return True
    lines = [line.strip() for line in hit.code_content.splitlines() if line.strip()]
    if not lines:
        return True
    return all(
        line.startswith("import ") or (line.startswith("export ") and " from " in line) or line in {"}", "{", "};", "});", ");"}
        for line in lines
    )


def asks_about_saving(question: str) -> bool:
    return bool(re.search(r"\b(save|saved|saving|store|stored|storage|persist|database|written)\b", question, re.I))


def _opening(question: str) -> str:
    if asks_about_saving(question):
        return "Here is how data is saved in this repository."
    topic = _topic(question)
    if not topic:
        return "This is what the indexed source shows about that question."
    return f"This explains {topic} in this repository."


def _topic(question: str) -> str:
    words = [word for word in re.findall(r"[a-z0-9]+", question.lower()) if word not in _STOP and word not in _GENERIC]
    return " ".join(words[:4])


def _explain(question: str, hit: SearchHit, seen: list[str]) -> str:
    if _is_document(hit):
        sentences = _document_sentences(question, hit)
    else:
        sentences = _code_sentences(hit, question)
    kept = [sentence for sentence in sentences if _keep(sentence, seen)]
    if not kept:
        return ""
    if _is_document(hit):
        return " ".join(kept)
    lead = kept[0][0].lower() + kept[0][1:]
    rest = " ".join(kept[1:]).strip()
    body = f"{lead} {rest}".strip() if rest else lead
    paragraph = f"In {hit.file_path}, {body}"
    if _mentions(question, f"{paragraph} {hit.file_path}") == 0:
        return ""
    return paragraph


def _keep(sentence: str, seen: list[str]) -> bool:
    cleaned = sentence.strip()
    if not cleaned or _looks_like_code(cleaned):
        return False
    if not cleaned.endswith((".", "!", "?")):
        cleaned = f"{cleaned}."
    if any(_same(cleaned, earlier) for earlier in seen):
        return False
    seen.append(cleaned)
    return True


def _document_sentences(question: str, hit: SearchHit) -> list[str]:
    sentences = _sentences(hit.code_content)
    if not sentences:
        plain = _plain(hit.code_content)
        if not plain:
            return []
        text = plain if plain.endswith((".", "!", "?")) else f"{plain}."
        if _label(hit) == "The README" and "readme" not in text.lower():
            text = f"The README says: {text}"
        return [text]
    matched = [sentence for sentence in sentences if _overlap(question, sentence) > 0]
    if matched:
        chosen = _with_neighbors(sentences, matched)[:10]
    elif _overlap(question, f"{hit.file_path} {hit.symbol_name or ''}") > 0 or _overview(question):
        chosen = sentences[:8]
    else:
        return []
    facts: list[str] = []
    for sentence in chosen:
        text = sentence if sentence.endswith((".", "!", "?")) else f"{sentence}."
        if not facts and _label(hit) == "The README" and "readme" not in text.lower():
            text = f"The README says: {text}"
        facts.append(text)
    return facts


def _code_sentences(hit: SearchHit, question: str) -> list[str]:
    code = hit.code_content
    facts: list[str] = []
    if "requireAuth" in code:
        facts.append("Only a signed-in user can use this.")
    facts.extend(_unions(code))
    facts.extend(_comments(code))
    routes = list(_routes(code))
    functions = [item for item in _functions(code) if _depth_at(code, item[0]) == 0]
    if routes or functions:
        for method, path, body in routes:
            steps = _steps(body)
            if asks_about_saving(question):
                saved = [
                    step
                    for step in steps
                    if step.startswith(("The server saves", "The server updates", "The page saves"))
                    or "stored as text" in step
                ]
                if saved:
                    steps = saved
            if not (asks_about_saving(question) and steps and steps[0].startswith(("The server saves", "The server updates", "The page saves"))):
                facts.append(_route_lead(method, path))
            facts.extend(steps)
        described = functions
        if asks_about_saving(question):
            described = [item for item in functions if item[1].lower() in {"persist", "save", "store"} or _writes(item[2])]
        for _start, name, body in described:
            facts.extend(_function_sentences(name, body, question))
        return facts
    facts.extend(_steps(code))
    if facts:
        return facts
    names = [_words(name) for _start, name, _body in _functions(code)]
    if names:
        return [f"This part defines {_series(names)}."]
    return []


def _function_sentences(name: str, body: str, question: str = "") -> list[str]:
    steps = _steps(body)
    if asks_about_saving(question):
        saved = [
            step
            for step in steps
            if step.startswith(("The server saves", "The server updates", "The page saves")) or "stored as text" in step
        ]
        if saved:
            steps = saved
    if not steps:
        return []
    if _plain_name(name) or asks_about_saving(question):
        return steps
    return [f"{_cap(_words(name))} works as follows.", *steps]


def _plain_name(name: str) -> bool:
    lowered = name.lower()
    if lowered in {"load", "fetch", "handler", "callback", "main", "init"} or lowered.startswith("use"):
        return True
    return name[:1].isupper()


def _steps(code: str) -> list[str]:
    facts: list[str] = []
    facts.extend(_rules(code))
    if re.search(r"if\s*\([^)]*\.length\s*===\s*0[^)]*\)\s*return", code):
        facts.append("It stops when there is nothing to process.")
    if "new Set(" in code:
        facts.append("Duplicate values are removed before continuing.")
    left_out = re.search(r"\.filter\(\s*\(?\s*\w+\s*\)?\s*=>\s*\w+\s*!==\s*(\w+)", code)
    if left_out:
        label = re.sub(r"\s+(user\s+)?id$", "", _words(left_out.group(1)))
        facts.append(f"The {label} is left out of the recipients.")
    if re.search(r"email:\s*\{\s*in:", code) and re.search(r"phone:\s*\{\s*in:", code):
        facts.append("Records are matched by email or by phone.")
    facts.extend(_prisma(code))
    described: set[str] = set()
    for url in re.findall(r"""["'`](/api/[^"'`]+)["'`]""", code):
        if url in described:
            continue
        described.add(url)
        facts.append(_request_sentence(url, code))
    toast = " and shows the title in a toast" if "toast(" in code else ""
    for event in re.findall(r"""socket\.on\(\s*["']([^"']+)["']""", code):
        facts.append(f"A live {_words(event)} reloads the data{toast}.")
    for event in re.findall(r"""\.emit\(\s*["']([^"']+)["']""", code):
        audience = "each recipient" if "user:${" in code or "user:`" in code else "the user"
        facts.append(f"The server sends a live {_words(event)} to {audience}.")
    if "JSON.parse" in code and "payload" in code:
        facts.append("Stored text is parsed before it is returned.")
    if "prisma" in code and re.search(r"JSON\.stringify\([^)\n]*payload", code):
        facts.append("Extra details are stored as text.")
    if "bcrypt.compare" in code or "bcrypt.compareSync" in code:
        facts.append("The password is checked against the stored hash, and a wrong password is rejected.")
    if "bcrypt.hash" in code:
        facts.append("The password is stored as a hash, not as plain text.")
    if "setAuthCookie" in code or "signToken" in code:
        facts.append("A signed login cookie is set when this succeeds.")
    if "clearAuthCookie" in code:
        facts.append("Logout clears the login cookie.")
    if any("saves" in fact.lower() or "save " in fact.lower() for fact in facts):
        return facts
    mentioned = _tokens(" ".join(facts))
    for name in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]{5,})\s*\(", code):
        lowered = name.lower()
        if lowered in _SKIP_CALLS or lowered.startswith("prisma") or lowered.startswith("use"):
            continue
        if name.startswith("set") and len(name) > 3 and name[3].isupper():
            continue
        if name.startswith("on") and any(character.isupper() for character in name[2:]):
            continue
        if "_" not in name and not re.search(r"[a-z][A-Z]", name):
            continue
        if name[:1].isupper() or lowered.endswith(("class", "style", "icon", "props", "timeout", "controller")):
            continue
        words = _tokens(_words(name))
        if not words or words <= mentioned:
            continue
        readable = _words(name)
        if "registered" in readable and "contact" in readable:
            sentence = "It looks up which contacts already have an account."
        elif readable.startswith("notify"):
            sentence = "It sends the notification to those people."
        else:
            sentence = f"It then uses {readable}."
        facts.append(sentence)
        mentioned |= words
        if sum(1 for fact in facts if fact.startswith("It then runs ")) == 4:
            break
    return facts


def _route_lead(method: str, path: str) -> str:
    if path == "/":
        return f"A {method.upper()} request on this route does the following."
    readable = path.strip("/").replace("-", " ").replace("_", " ").replace("/", " ")
    return f"A {method.upper()} request for {readable} does the following."


def _routes(code: str) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    pattern = re.compile(r"""router\.(get|post|put|patch|delete)\(\s*["']([^"']+)["']""", re.I)
    for match in pattern.finditer(code):
        found.append((match.group(1), match.group(2), _block_after(code, match.end())))
    return found


def _functions(code: str) -> list[tuple[int, str, str]]:
    found: list[tuple[int, str, str]] = []
    pattern = re.compile(r"(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\([^)]*\)")
    for match in pattern.finditer(code):
        found.append((match.start(), match.group(1), _block_after(code, match.end())))
    return found


def _block_after(code: str, start: int) -> str:
    brace = code.find("{", start)
    if brace < 0 or brace - start > 80:
        return ""
    depth = 0
    for index in range(brace, len(code)):
        char = code[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return code[brace + 1 : index]
    return code[brace + 1 :]


def _depth_at(code: str, index: int) -> int:
    return code[:index].count("{") - code[:index].count("}")


def _prisma(code: str) -> list[str]:
    facts: list[str] = []
    pattern = re.compile(
        r"prisma\.(\w+)\.(findMany|findFirst|findUnique|createMany|create|updateMany|update|deleteMany|delete)\("
    )
    for match in pattern.finditer(code):
        window = code[match.start() : match.start() + 500]
        facts.append(_prisma_sentence(match.group(1), match.group(2), window))
    return facts


def _prisma_sentence(model: str, action: str, code: str) -> str:
    readable = _words(model)
    if action == "findMany":
        whose = "the signed-in user's " if "userId" in code or "user.id" in code else ""
        unread = "unread " if re.search(r"readAt:\s*null", code) else ""
        order = ""
        if re.search(r"""createdAt:\s*["']desc["']""", code):
            order = ", newest first"
        elif re.search(r"""createdAt:\s*["']asc["']""", code):
            order = ", oldest first"
        take = re.search(r"\btake:\s*(\d+)", code)
        limit = f", limited to {take.group(1)}" if take else ""
        return f"The server returns {whose}{unread}{readable} records{order}{limit}."
    if action in {"findUnique", "findFirst"}:
        if "email" in code:
            return f"The server looks up the {readable} by email."
        return f"The server looks up one {readable} record."
    if action in {"create", "createMany"}:
        kept = [
            label
            for label in ("type", "title", "body", "name", "email", "phone")
            if re.search(rf"\b{label}\b", code)
        ]
        if kept:
            return f"The server saves {readable} records, keeping {_series(kept)}."
        return f"The server saves {readable} records."
    if action in {"update", "updateMany"} and "readAt" in code:
        return f"The server marks those {readable} records as read."
    if action in {"update", "updateMany"}:
        return f"The server updates {readable} records."
    if action.startswith("delete"):
        return f"The server deletes {readable} records."
    return f"The server looks up {readable} records."


def _writes(text: str) -> bool:
    return bool(
        re.search(r"prisma\.\w+\.(create|createMany|update|updateMany)\(", text)
        or re.search(r"""method:\s*["'](POST|PATCH|PUT)["']""", text)
    )


def _saved_fields(code: str) -> list[str]:
    match = re.search(r"(?:const|let)\s+(?:body|data|payload)\s*=\s*\{([^{}]{0,900})\}", code)
    if not match:
        return []
    skip = {"true", "false", "null", "undefined", "number", "string", "as"}
    names: list[str] = []
    for line in match.group(1).splitlines():
        found = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?::|,|$)", line)
        if not found or found.group(1).lower() in skip:
            continue
        label = _words(found.group(1))
        if label and label not in names:
            names.append(label)
    return names[:8]


def _request_sentence(url: str, code: str) -> str:
    write = re.search(
        rf"""{re.escape(url)}[\s\S]{{0,220}}?method:\s*["'](POST|PATCH|PUT)["']""",
        code,
    )
    if write:
        fields = _saved_fields(code)
        if fields:
            return f"The page saves {_series(fields)} through {write.group(1)} {url}."
        return f"The page saves through {write.group(1)} {url}."
    if url.endswith("/read-all"):
        return f"Opening the list marks the items read through {url}."
    if url.endswith("/login"):
        return f"The page signs in through {url}."
    if url.endswith("/register"):
        return f"The page creates an account through {url}."
    if url.endswith("/logout"):
        return f"The page signs out through {url}."
    if url.endswith("/me"):
        return f"The page loads the current user from {url}."
    if re.search(r"\bset[A-Z]\w*\(", code):
        return f"The page loads {url} and shows the result."
    return f"The page calls {url}."


def _unions(code: str) -> list[str]:
    facts: list[str] = []
    pattern = re.compile(r"""type\s+(\w+)\s*=\s*((?:\|\s*)?"[^"]+"(?:\s*\|\s*"[^"]+")+)""", re.S)
    for name, body in pattern.findall(code):
        values = [_words(value) for value in re.findall(r'"([^"]+)"', body)]
        if len(values) < 2:
            continue
        facts.append(f"A {_words(name)} can be {_series(values)}.")
    return facts


def _comments(code: str) -> list[str]:
    facts: list[str] = []
    for comment in re.findall(r"/\*\*?\s*(.*?)\s*\*/", code, flags=re.S):
        text = re.sub(r"\s*\*+\s*", " ", comment).strip()
        if len(text) > 24 and not text.startswith("@"):
            facts.append(text if text.endswith((".", "!", "?")) else f"{text}.")
    return facts


def _rules(code: str) -> list[str]:
    facts: list[str] = []
    for message in re.findall(r"""["']([A-Z][^"']{8,160})["']""", code):
        lowered = message.lower()
        if not any(word in lowered for word in ("must", "enter", "invalid", "already", "incorrect", "required", "valid")):
            continue
        facts.append(message if message.endswith((".", "!", "?")) else f"{message}.")
    return facts


def _is_document(hit: SearchHit) -> bool:
    path = hit.file_path.lower()
    return hit.language in {"markdown", "text"} or path.endswith(".md") or path.rsplit("/", 1)[-1] in {"readme", "readme.md"}


def _label(hit: SearchHit) -> str:
    name = hit.file_path.rsplit("/", 1)[-1]
    if name.lower() in {"readme", "readme.md"} or (hit.symbol_name or "").lower().startswith("readme"):
        return "The README"
    return name


def _sentences(code: str) -> list[str]:
    found: list[str] = []
    for line in code.splitlines():
        stripped = line.strip().lstrip("0123456789.-* ")
        if not stripped or stripped.startswith("#") or stripped.startswith("```") or stripped.startswith("|"):
            continue
        found.extend(part.strip() for part in re.split(r"(?<=[.!?])\s+", stripped) if len(part.strip()) > 30)
    return found


def _with_neighbors(sentences: list[str], matched: list[str]) -> list[str]:
    chosen: list[str] = []
    indexes = {sentences.index(sentence) for sentence in matched}
    for index, sentence in enumerate(sentences):
        if index in indexes or index - 1 in indexes:
            if sentence not in chosen:
                chosen.append(sentence)
    return chosen


def _mentions(question: str, text: str) -> int:
    wanted = _tokens(question)
    count = 0
    for token in re.findall(r"[a-z0-9_]{3,}", text.lower()):
        if token in _STOP or token in _GENERIC:
            continue
        if any(_related(word, token) for word in wanted):
            count += 1
    return count


def _related(word: str, token: str) -> bool:
    if word == token:
        return True
    if len(word) >= 5 and len(token) >= 5 and (token.startswith(word) or word.startswith(token)):
        return True
    if len(word) >= 4 and len(token) >= 4 and word[:4] == token[:4]:
        return True
    if word in {"saved", "save", "stored", "store", "persist"} and token.startswith(
        ("create", "insert", "update", "write", "save", "store", "persist")
    ):
        return True
    return token in _ALIASES.get(word, ())


def _overlap(question: str, text: str) -> int:
    left = _tokens(question)
    right = _tokens(text)
    count = 0
    for word in left:
        if any(_related(word, other) for other in right):
            count += 1
    return count


def _words(name: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", spaced).strip().lower()


def _cap(text: str) -> str:
    if not text:
        return text
    return text[0].upper() + text[1:]


def _series(items: list[str]) -> str:
    values = list(dict.fromkeys(items))
    if len(values) == 1:
        return values[0]
    if len(values) == 2:
        return f"{values[0]} and {values[1]}"
    return ", ".join(values[:-1]) + f", and {values[-1]}"


def _same(left: str, right: str) -> bool:
    first = _tokens(left)
    second = _tokens(right)
    if not first or not second:
        return left.lower() == right.lower()
    return first <= second or second <= first


def _looks_like_code(text: str) -> bool:
    if "-->" in text or "```" in text:
        return True
    if "[" in text and "http" not in text.lower():
        return True
    return any(token in text for token in ("=>", "function ", "const ", "if (", "setNotes", "{", "};", "prisma.", "await "))


def _plain(code: str) -> str:
    lines = [re.sub(r"\s+", " ", line).strip(" #") for line in code.splitlines() if line.strip()]
    return " ".join(lines)


def _tokens(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9_]{3,}", text.lower()) if word not in _STOP}


def _sentence_count(text: str) -> int:
    return len(re.findall(r"[.!?]", text))

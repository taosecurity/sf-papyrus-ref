# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Read Papyrus source (.psc) text: the declarations (for build-local), the calls (for check and callers) and the
uses of one name (for callers --quest).

This is a light reader, not a compiler. It removes comments and strings, joins continued lines, and then reads
one logical line at a time. It understands Scriptname, Function, Event, Struct, State, Property and variable
declarations, While loops, and calls written as Name(...), Object.Name(...), (x as Type).Name(...) and
array[i].Name(...).
Standard library only.
"""
import re

KEYWORDS = {"if", "elseif", "else", "endif", "while", "endwhile", "return", "function", "endfunction", "event",
            "endevent", "state", "endstate", "auto", "property", "endproperty", "struct", "endstruct", "new", "as",
            "is", "self", "parent", "none", "true", "false", "scriptname", "extends", "import", "native", "global",
            "length", "customevent", "group", "endgroup", "guard", "endguard", "trylockguard", "lockguard",
            "endlockguard", "endtrylockguard", "var"}
IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
TYPE = rf"(?:{IDENT}:)*{IDENT}(?:\[\])?"
SCRIPTNAME_RE = re.compile(rf"(?i)^\s*scriptname\s+(?P<name>(?:{IDENT}:)*{IDENT})(?:\s+extends\s+(?P<ext>(?:{IDENT}:)*{IDENT}))?(?P<flags>[\w\s]*)$")
DECL_RE = re.compile(rf"(?i)^\s*(?:(?P<ret>{TYPE})\s+)?(?P<kind>function|event)\s+(?P<name>(?:(?:{IDENT}:)*{IDENT}\.)?{IDENT})\s*\(")
STRUCT_RE = re.compile(rf"(?i)^\s*struct\s+(?P<name>{IDENT})\s*$")
IMPORT_RE = re.compile(rf"(?i)^\s*import\s+(?P<name>(?:{IDENT}:)*{IDENT})\s*$")
PROP_RE = re.compile(rf"(?i)^\s*(?P<type>{TYPE})\s+property\s+(?P<name>{IDENT})")
VAR_RE = re.compile(rf"(?i)^\s*(?P<type>{TYPE})\s+(?P<name>{IDENT})\s*(?:=|$|\b(?:const|hidden|conditional)\b)")
MEMBER_FLAGS = ("native", "global", "debugonly", "betaonly")


def code_lines(text, keep_strings=False, strings=None, doc="", unclosed=None):
    """The physical lines of a source without comments (and, unless keep_strings, string contents). strings is a list
    that gets each string as written, quotes included: the nth "" in the result stands for the nth one. doc stands in
    for each {doc comment}, and unclosed is a list that gets the line number of a ;/ that no /; closes."""
    i, n = 0, len(text)
    buf = []
    while i < n:
        c = text[i]
        if c == ";" and text.startswith(";/", i):
            j = text.find("/;", i + 2)
            if j < 0 and unclosed is not None:
                unclosed.append(len(re.findall(r"\r\n|\r|\n", text[:i])) + 1)
            j = n if j < 0 else j + 2
            # The compiler reads such a comment as a space, so a line break in it doesn't end the statement.
            buf.append(" " + "\\\n" * text.count("\n", i, j))
            i = j
        elif c == ";":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c == "{":
            j = text.find("}", i + 1)
            j = n if j < 0 else j + 1
            buf.append(doc + "\n" * text.count("\n", i, j))
            i = j
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"' and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            buf.append(text[i:j + 1] if keep_strings else '""')
            if strings is not None:
                strings.append(text[i:j + 1])
            i = min(j + 1, n)
        else:
            buf.append(c)
            i += 1
    return "".join(buf).replace("\r\n", "\n").replace("\r", "\n").split("\n")


def clean(text, keep_strings=False, strings=None, doc=""):
    """The code_lines of a source with continued lines joined: [(line_number, text)], with the line number of each
    logical line's first physical line that holds code."""
    out, line, start = [], "", 0
    for num, raw in enumerate(code_lines(text, keep_strings, strings, doc), 1):
        if not line.strip():
            start = num
        s = raw.rstrip()
        if s.endswith("\\"):
            line += s[:-1] + " "
            continue
        line += s
        if line.strip():
            out.append((start, line))
        line = ""
    if line.strip():
        out.append((start, line))
    return out


def split_params(s):
    """The text inside the declaration's parentheses, and what follows the closing one."""
    depth, quoted = 0, False
    for j, c in enumerate(s):
        if c == '"':
            quoted = not quoted
        if quoted:
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return s[s.index("(") + 1:j], s[j + 1:]
    return s[s.index("(") + 1:], ""


def split_args(s):
    """The comma-separated parts of s, up to the parenthesis that closes a list whose "(" came just before s.
    Commas inside brackets or strings don't split. A list with nothing in it gives []."""
    parts, start, depth, quoted = [], 0, 0, False
    j = 0
    while j < len(s):
        c = s[j]
        if quoted:
            if c == "\\":
                j += 1
            elif c == '"':
                quoted = False
        elif c == '"':
            quoted = True
        elif c in "([":
            depth += 1
        elif c in ")]":
            if depth == 0:
                break
            depth -= 1
        elif c == "," and depth == 0:
            parts.append(s[start:j].strip())
            start = j + 1
        j += 1
    parts.append(s[start:j].strip())
    return [] if parts == [""] else parts


def unreadable(text):
    """What is wrong when a script can't be read, starting with its line number, or "": a ;/ comment that is never
    closed, a Struct line without a readable name, or a Struct with no EndStruct. The compiler refuses such a script,
    and the readers below would lose the lines after it or take them for a struct's members."""
    unclosed = []
    if ";/" in text:
        code_lines(text, unclosed=unclosed)
    if unclosed:
        return (f"{unclosed[0]}: a block comment (;/) is never closed, so what comes after it can't be read. Add the /; "
                "that ends it.")
    if "struct" not in text.lower():
        return ""
    # A {doc comment} glued between the words, as in Struct{x}Pair, is seen with {} in its place only.
    bad = [num for num, line in clean(text)
           if re.match(r"(?i)\s*struct\b", line) and not STRUCT_RE.match(line)]
    bad += [num for num, line in clean(text, doc="{}") if re.match(r"(?i)\s*struct\{\}\w", line)]
    if bad:
        return (f"{min(bad)}: this Struct line can't be read, so the struct's members would be taken for the script's "
                "own. Write it as Struct Name on a line of its own.")
    opened = None
    for num, line in clean(text):
        m = STRUCT_RE.match(line)
        if opened and (m or DECL_RE.match(line) or PROP_RE.match(line)):
            break
        if m:
            opened = num, m.group("name")
        elif re.match(r"(?i)\s*endstruct\b", line):
            opened = None
    return (f"{opened[0]}: Struct {opened[1]} has no EndStruct, so what comes after it can't be read. Add the EndStruct "
            "line.") if opened else ""


def without_properties(text):
    """A script's code lines without the blocks of its full properties, whose Get and Set are no functions of the
    script."""
    out, inside = [], False
    for _, line in clean(text, keep_strings=True):
        if inside:
            inside = not re.match(r"(?i)\s*endproperty\b", line)
        elif PROP_RE.match(line) and not re.search(r"(?i)\bauto(readonly)?\b", re.sub(r'"(?:[^"\\]|\\.)*"', "", line)):
            inside = True
        else:
            out.append(line)
    return "\n".join(out)


def read_declarations(text):
    """{'name', 'extends', 'flags', 'members': [{'name', 'kind', 'sig', 'flags'}]} for one script's source.
    Members inside a State block are kept only when the empty state lacks them (Papyrus states override)."""
    info = {"name": "", "extends": "", "flags": [], "members": []}
    seen = set()
    in_state = in_struct = False
    for _, line in clean(text, keep_strings=True):
        low = line.strip().lower()
        m = SCRIPTNAME_RE.match(line)
        if m and not info["name"]:
            info["name"], info["extends"] = m.group("name"), m.group("ext") or ""
            info["flags"] = sorted({f.lower() for f in m.group("flags").split()})
            continue
        if re.match(r"(?i)^(auto\s+)?state\b", low):
            in_state = True
            continue
        if re.match(r"endstate\b", low):
            in_state = False
            continue
        if in_struct:
            if re.match(r"endstruct\b", low):
                in_struct = False
            continue
        m = STRUCT_RE.match(line)
        if m:
            in_struct = True
            if ("struct", m.group("name").lower()) not in seen:  # a function can have the same name
                seen.add(("struct", m.group("name").lower()))
                info["members"].append({"name": m.group("name"), "kind": "struct", "sig": f"Struct {m.group('name')}",
                                        "flags": []})
            continue
        m = DECL_RE.match(line)
        if m:
            name = m.group("name")
            if name.lower() in seen:
                continue
            if in_state and m.group("kind").lower() == "function":
                pass  # a function first seen inside a state still exists on the script
            params, tail = split_params(line[m.start("name"):])
            words = {w.lower() for w in re.findall(IDENT, tail)}
            ret = m.group("ret") or ""
            kind = m.group("kind").capitalize()
            sig = " ".join(x for x in (ret, kind, f"{name}({' '.join(params.split())})", " ".join(tail.split())) if x)
            seen.add(name.lower())
            info["members"].append({"name": name, "kind": kind.lower(), "sig": sig,
                                    "flags": [f for f in MEMBER_FLAGS if f in words]})
    return info


CALL_RE = re.compile(rf"(?:(?P<pre>(?:\b(?i:as)\s+(?P<cast>{TYPE})\s*\)|(?<![\w:])(?P<obj>(?:{IDENT}:)*{IDENT})\s*"
                     rf"(?P<idx>\[[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\])?|[)\]])\s*\.\s*)|(?<![\w.]))(?P<name>{IDENT})\s*\(")


def closes_arguments(line, close):
    """Whether the ")" at this place ends a call's arguments, as in Name(x as Type), and not (x as Type)."""
    depth = 0
    for i in range(close, -1, -1):
        depth += (line[i] == ")") - (line[i] == "(")
        if depth == 0:
            m = re.search(rf"({IDENT})\s*$", line[:i])
            return bool(m) and m.group(1).lower() not in KEYWORDS
    return False


def find_calls(line):
    """Every match of CALL_RE on a line, with the calls written inside an array index (A[B.Name()].Other())."""
    pos, seen = 0, set()
    while m := CALL_RE.search(line, pos):
        if m.end() not in seen:  # after the calls inside an index, the search meets the call that follows it again
            yield m
            seen.add(m.end())
        pos = m.start("idx") + 1 if "(" in (m.group("idx") or "") else m.end()


CONST_RE = re.compile(rf"(?i)^\s*(?:int|string)\s+(?:property\s+)?(?P<name>{IDENT})\s*=\s*"
                      r'(?P<value>"(?:[^"\\]|\\.)*"|-?\w+)(?P<flags>[\w\s]*)$')


def literal(text):
    """The value of an Int or String literal as written in a script, or None for anything else."""
    text = text.strip()
    if re.fullmatch(r'"(?:[^"\\]|\\.)*"', text):
        return text[1:-1]
    if re.fullmatch(r"(?i)0x[0-9a-f]+|-?[0-9]+", text):
        return int(text, 16 if text[:2].lower() == "0x" else 10)
    return None


def read_constants(text):
    """{lowercase name: value} for the Int and String variables and properties declared Const or AutoReadOnly with a
    literal value."""
    out = {}
    for _, line in clean(text, keep_strings=True):
        m = CONST_RE.match(line)
        if m and {"const", "autoreadonly"} & set(m.group("flags").lower().split()):
            value = literal(m.group("value"))
            if value is not None:
                out[m.group("name").lower()] = value
    return out


def read_calls(text):
    """The script's name, parent and every call it makes:
    {'name', 'extends', 'own': {lowercase names declared here}, 'imports': [Import lines], 'calls': [call],
    'defaults': {lowercase function name: [the literal default of each parameter, or None]}}.
    Each call: {'line', 'function': the function or event it is in, 'name', 'args': [argument texts], 'target':
    ('static'|'var'|'cast'|'self'|'parent'|'unknown', text), 'loop': bool, 'types': {variable -> type} in scope,
    'casts': the types its result is cast to on the spot, in order, 'params': {lowercase name: position} of the parameters that
    the function it is in never changes (none for a function that the script has twice, as in a state), 'asked': whether
    the function tests anything before it, with If, While, && or ||, 'returned': whether the function's one Return
    statement is this call itself, with or without casts}."""
    info = {"name": "", "extends": "", "own": set(), "imports": [], "calls": [], "defaults": {}}
    script_vars, fn_vars = {}, {}
    depth = 0
    strings = []
    lines = clean(text, strings=strings)
    # First pass: names, imports and script-level declarations, which Papyrus allows anywhere in the file.
    in_fn = in_struct = False
    members = set()  # the lines inside a Struct: a member is no variable of the script, whatever its name
    for num, line in lines:
        low = line.strip().lower()
        if in_struct:
            in_struct = not re.match(r"endstruct\b", low)
            members.add(num)
            continue
        if STRUCT_RE.match(line):
            in_struct = True
            continue
        m = SCRIPTNAME_RE.match(line)
        if m and not info["name"]:
            info["name"], info["extends"] = m.group("name"), m.group("ext") or ""
            continue
        m = IMPORT_RE.match(line)
        if m:
            info["imports"].append(m.group("name"))
            continue
        m = DECL_RE.match(line)
        if m:
            info["own"].add(m.group("name").lower())
            in_fn = not re.search(r"(?i)\bnative\b", split_params(line[m.start("name"):])[1])
            continue
        if re.match(r"(?i)^(endfunction|endevent)\b", low):
            in_fn = False
            continue
        if in_fn:
            continue
        m = PROP_RE.match(line) or VAR_RE.match(line)
        if m and m.group("type").lower().rstrip("[]") not in KEYWORDS and m.group("name").lower() not in KEYWORDS:
            script_vars[m.group("name").lower()] = m.group("type")
    in_fn, fn_name = False, ""
    fn_params, params_of = {}, {}
    asked = False
    returns = {}  # lowercase function name: how many Return statements it has
    here = after = 0  # the strings on this line are strings[here:after]
    for num, line in lines:
        here, after = after, after + line.count('""')
        low = line.strip().lower()
        if num in members or SCRIPTNAME_RE.match(line):
            continue
        m = DECL_RE.match(line)
        if m:
            in_fn = not re.search(r"(?i)\bnative\b", split_params(line[m.start("name"):])[1])
            fn_vars, fn_name = {}, m.group("name")
            depth = 0
            params, _ = split_params(line[m.start("name"):])
            twice = params_of.get(fn_name.lower())
            fn_params = params_of.setdefault(fn_name.lower(), {})
            for at, p in enumerate(params.split(",")):
                pm = re.match(rf"\s*(?P<type>{TYPE})\s+(?P<name>{IDENT})", p)
                if pm:
                    fn_vars[pm.group("name").lower()] = pm.group("type")
                    fn_params[pm.group("name").lower()] = at
            asked = False
            texts = iter(strings[here:after])
            defaults = info["defaults"][fn_name.lower()] = []  # each parameter's literal default, or None
            for p in params.split(","):
                value = re.sub('""', lambda _: next(texts), p).partition("=")[2]
                defaults.append(literal(value))
            if twice is not None:
                fn_params.clear()
            continue
        if re.match(r"(?i)^(endfunction|endevent)\b", low):
            in_fn, fn_vars, depth = False, {}, 0
            continue
        m = PROP_RE.match(line)
        if m:
            script_vars[m.group("name").lower()] = m.group("type")
            continue
        m = VAR_RE.match(line)
        if m and m.group("type").lower().rstrip("[]") not in KEYWORDS and m.group("name").lower() not in KEYWORDS:
            (fn_vars if in_fn else script_vars)[m.group("name").lower()] = m.group("type")
        if not in_fn:
            continue
        if re.match(r"return\b", low):
            returns[fn_name.lower()] = returns.get(fn_name.lower(), 0) + 1
        m = re.match(rf"\s*({IDENT})\s*[-+*/%]?=(?!=)", low)
        if m:
            fn_params.pop(m.group(1), None)
        if re.match(r"(?i)^while\b", low):
            depth += 1
        for cm in find_calls(line):
            name = cm.group("name")
            if name.lower() in KEYWORDS and not cm.group("pre"):
                continue
            if cm.group("cast"):
                result = closes_arguments(line, line.index(")", cm.end("cast")))
                target = ("unknown", "") if result else ("cast", cm.group("cast"))
            elif cm.group("obj"):
                obj = cm.group("obj")
                if cm.start("obj") > 0 and line[:cm.start("obj")].rstrip().endswith("."):
                    target = ("unknown", "")  # a.b.Name(): the type of a.b is not known here
                elif obj.lower() == "self":
                    target = ("self", "")
                elif obj.lower() == "parent":
                    target = ("parent", "")
                elif cm.group("idx"):
                    target = ("var", obj + "[]")
                else:
                    target = ("var", obj)
            elif cm.group("pre"):
                target = ("unknown", "")
            else:
                target = ("self", "")
            texts = iter(strings[here + line[:cm.end()].count('""'):after])
            args = [re.sub('""', lambda _: next(texts), x) for x in split_args(line[cm.end():])]
            before, after_call = line[:cm.start()].rstrip(), split_params(line[cm.end() - 1:])[1]
            casts = []
            while True:
                if before.endswith("(") and after_call.lstrip().startswith(")"):  # (Name(...)) as Type
                    close = len(line) - len(after_call.lstrip())
                    if closes_arguments(line, close):  # Other(Name(...)) as Type: the cast is of what Other returns
                        break
                    before, after_call = before[:-1].rstrip(), line[close + 1:]
                elif cast := re.match(rf"(?i)\s*as\s+({TYPE})", after_call):
                    casts.append(cast.group(1))
                    after_call = after_call[cast.end():]
                else:
                    break
            info["calls"].append({"line": num, "function": fn_name, "name": name, "target": target, "loop": depth > 0,
                                  "types": {**script_vars, **fn_vars}, "args": args,
                                  "casts": casts, "params": fn_params,
                                  "returned": before.strip().lower() == "return" and not after_call.strip(),
                                  "asked": asked or bool(re.search(r"&&|\|\|", line[:cm.start()]))})
        asked = asked or bool(re.match(r"(?:if|while)\b", low) or re.search(r"&&|\|\|", line))
        if re.match(r"(?i)^endwhile\b", low):
            depth = max(0, depth - 1)
    for c in info["calls"]:
        c["returned"] = c["returned"] and returns.get(c["function"].lower()) == 1
    return info


def read_uses(text, name):
    """Where a script uses a property or variable called `name`: [(line, function, call)], in file order.
    `call` is the function called on it (also through casts), or "" when the statement only mentions it. A script
    that declares the name and never uses it gives one entry with an empty function."""
    use = re.compile(rf"(?i)(?<![\w:]){re.escape(name)}(?![\w:])"
                     rf"(?:(?:\s+as\s+{TYPE}\s*\))*\s*\.\s*(?P<call>{IDENT})\s*\()?")
    out, declared, fn_name = [], None, ""
    in_struct = False  # a member is a name inside its struct only
    for num, line in clean(text):
        if in_struct:
            in_struct = not re.match(r"(?i)\s*endstruct\b", line)
            continue
        if STRUCT_RE.match(line):
            in_struct = True
            continue
        m = DECL_RE.match(line)
        if m:
            native = re.search(r"(?i)\bnative\b", split_params(line[m.start("name"):])[1])
            fn_name = "" if native else m.group("name")
        elif re.match(r"(?i)^\s*(endfunction|endevent)\b", line):
            fn_name = ""
        elif fn_name:
            for u in use.finditer(line):
                # Name(<name> as Type).Other() and (Name(<name> as Type) as Type).Other() are calls on Name's result.
                on_result = any(line[i] == ")" and closes_arguments(line, i) for i in range(u.start(), u.start("call")))
                entry = (num, fn_name, "" if on_result else u.group("call") or "")
                if entry not in out:
                    out.append(entry)
        else:
            m = PROP_RE.match(line) or VAR_RE.match(line)
            if m and m.group("name").lower() == name.lower() and declared is None:
                declared = num
    return out if out or declared is None else [(declared, "", "")]

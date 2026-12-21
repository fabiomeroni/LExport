import re
import xml.etree.ElementTree as ET
from collections import defaultdict

import streamlit as st

import re
import xml.etree.ElementTree as ET
from collections import defaultdict

import streamlit as st


# XML introspection

def collect_all_tags(root):
    return sorted({el.tag for el in root.iter()})


def collect_child_tags(root, entry_tag):
    tags = set()
    for entry in root.iter(entry_tag):
        for child in entry.iter():
            if child is not entry:
                tags.add(child.tag)
    return sorted(tags)


def get_unique_text_values(root, entry_tag, child_tag):
    values = set()
    for entry in root.iter(entry_tag):
        for el in entry.findall(f".//{child_tag}"):
            if el.text and el.text.strip():
                values.add(el.text.strip())
    return sorted(values)


def get_unique_attr_values(root, tag, attr):
    return sorted({el.get(attr) for el in root.iter(tag) if el.get(attr)})


# Attribute-aware field reading

# a final @attr, not the @ of a predicate such as [@lang='en']
_ATTR_SUFFIX = re.compile(r"^(.*)@([A-Za-z_][\w.:-]*)$")


# 'path@attr' -> (path, attr); anything else -> (spec, None)
def parse_field_spec(spec):
    if spec:
        m = _ATTR_SUFFIX.match(spec.strip())
        if m:
            return m.group(1).strip(), m.group(2)
    return spec, None


# text of the element at spec, or the attribute value with 'path@attr'
def get_field_value(elem, spec):
    if not spec or elem is None:
        return ""
    path_part, attr_part = parse_field_spec(spec)
    if attr_part and not path_part:
        return (elem.get(attr_part) or "").strip()
    xpath = to_relative_xpath(path_part)
    if not xpath:
        return ""
    el = elem.find(xpath)
    if el is None:
        return ""
    if attr_part:
        return (el.get(attr_part) or "").strip()
    return (el.text or "").strip()


def get_unique_field_values(root, entry_tag, spec):
    if not spec:
        return []
    path_part, attr_part = parse_field_spec(spec)
    xpath = to_relative_xpath(path_part) if path_part else None
    if not xpath:
        return []
    values = set()
    for entry in root.iter(entry_tag):
        for el in entry.findall(xpath):
            if attr_part:
                v = el.get(attr_part, "").strip()
            else:
                v = (el.text or "").strip()
            if v:
                values.add(v)
    return sorted(values)


def collect_element_attrs(root, entry_tag, tag_or_path):
    path_part, _ = parse_field_spec(tag_or_path)
    xpath = to_relative_xpath(path_part)
    if not xpath:
        return {}
    attrs = defaultdict(set)
    for entry in root.iter(entry_tag):
        for el in entry.findall(xpath):
            for k, v in el.attrib.items():
                if v.strip():
                    attrs[k].add(v.strip())
    return {k: sorted(v) for k, v in attrs.items()}


# Path disambiguation

# bare tag -> './/tag' (anywhere below); paths are left as they are
def to_relative_xpath(tag_or_path):
    if not tag_or_path:
        return None
    if "/" in tag_or_path:
        return tag_or_path
    return f".//{tag_or_path}"


# like root.iter(), but also accepts a relative path from the entry
def iter_path(root, tag_or_path, entry_tag=None):
    if not tag_or_path:
        return
    if "/" not in tag_or_path:
        yield from root.iter(tag_or_path)
        return
    if not entry_tag:
        return
    xpath = to_relative_xpath(tag_or_path)
    for entry in root.iter(entry_tag):
        yield from entry.findall(xpath)


# {relative path: occurrences} for a tag inside entries
def find_tag_paths(root, entry_tag, target_tag):
    path_counts = defaultdict(int)

    def walk(elem, path_so_far):
        for child in elem:
            child_path = path_so_far + [child.tag]
            if child.tag == target_tag:
                path_counts["./" + "/".join(child_path)] += 1
            walk(child, child_path)

    for entry in root.iter(entry_tag):
        walk(entry, [])

    return dict(path_counts)


# Coverage report

# for each field, the entries with a non-empty value, read as the converters read it
def validate_field_coverage(root, entry_tag, field_specs, lemma_path=None):
    entries = list(root.iter(entry_tag)) if entry_tag else []
    total = len(entries)
    report = []

    for spec in field_specs:
        path = spec.get("path")
        if not path:
            continue
        inner = norm_spec(path)
        ctx_path = spec.get("context")
        attr = spec.get("attr") or ""
        value = spec.get("value") or ""
        if not attr or not value:
            attr = value = ""

        matching = 0
        missing_samples = []
        for entry in entries:
            contexts = findall_multi(entry, ctx_path) if ctx_path else [entry]
            if not contexts and spec.get("fallback_to_entry"):
                contexts = [entry]
            if any(value_at(c, inner, attr, value) for c in contexts):
                matching += 1
            elif lemma_path and len(missing_samples) < 5:
                lemma_val = value_at(entry, lemma_path)
                if lemma_val:
                    missing_samples.append(lemma_val)

        missing = total - matching
        report.append({
            "label": spec["label"],
            "total_entries": total,
            "matching_entries": matching,
            "missing_entries": missing,
            "missing_pct": round(100 * missing / total, 1) if total else 0.0,
            "sample_missing": missing_samples,
            "required": spec.get("required", True),
        })
    return report


def render_coverage_report(report, expanded_threshold=0.0, unit="entries"):
    if not report:
        return

    any_missing = any(r["missing_entries"] > 0 for r in report)
    max_missing_pct = max((r["missing_pct"] for r in report if r.get("required", True)),
                          default=0.0)

    if not any_missing:
        st.success(f"All configured fields are present on every one of the "
                   f"{report[0]['total_entries']:,} {unit}.")
        return

    label = f"Coverage check: some fields are missing on some {unit}"
    with st.expander(label, expanded=(max_missing_pct > expanded_threshold)):
        st.caption(
            "Fields marked in yellow are needed for every item of the output; "
            "fields in blue are optional, and are simply omitted where absent. "
            "Conversion can proceed either way."
        )
        for r in report:
            if r["missing_entries"] == 0:
                st.markdown(f"**{r['label']}**: present on all "
                            f"{r['total_entries']:,} {unit}.")
                continue

            severity = st.warning if r.get("required", True) else st.info
            severity(
                f"**{r['label']}**: missing on **{r['missing_entries']:,}** of "
                f"**{r['total_entries']:,}** {unit} ({r['missing_pct']}%)."
            )
            if r["sample_missing"]:
                sample_str = ", ".join(f"`{s}`" for s in r["sample_missing"])
                more = " (showing first 5)" if r["missing_entries"] > 5 else ""
                st.caption(f"e.g. {sample_str}{more}")


def coverage_panel(root, entry_tag, field_specs, lemma_path=None, unit="entries"):
    specs = [s for s in field_specs if s.get("path")]
    st.markdown("#### Coverage check")
    if not entry_tag or not specs:
        st.caption("Nothing to check: no fields configured.")
        return []
    report = validate_field_coverage(root, entry_tag, specs, lemma_path=lemma_path)
    render_coverage_report(report, unit=unit)
    return report


def sample_entries(root, entry_tag, n=2):
    return [
        ET.tostring(entry, encoding="unicode")
        for i, entry in enumerate(root.iter(entry_tag))
        if i < n
    ]


def find_text(entry, path):
    xpath = to_relative_xpath(path)
    if not xpath:
        return ""
    el = entry.find(xpath)
    return el.text.strip() if el is not None and el.text else ""


def get_elem_plain_text(elem):
    parts = [elem.text or ""]
    for child in elem:
        parts.append(child.text or "")
        parts.append(child.tail or "")
    return "".join(parts)


# Value extraction
# A field spec is relative to a context element: '' (the element itself), 'tag' (anywhere
# below), './a/b' (ElementTree XPath, predicates allowed), 'path@attr' or '@attr'.

# all text inside elem; excluded elements given as 'tag' or "tag[@attr='v']"
def plain_text(elem, exclude_tags=()):
    if elem is None:
        return ""
    rules = []
    for item in exclude_tags or ():
        m = re.match(r"^([^\[\s]+)\[@([\w:.-]+)=['\"]([^'\"]*)['\"]\]$", item)
        rules.append((m.group(1), m.group(2), m.group(3)) if m else (item, None, None))

    def excluded(el):
        return any(el.tag == t and (a is None or el.get(a) == v) for t, a, v in rules)

    parts = []

    def walk(el, top):
        if not top and excluded(el):
            parts.append(el.tail or "")
            return
        parts.append(el.text or "")
        for ch in el:
            walk(ch, False)
        if not top:
            parts.append(el.tail or "")

    walk(elem, True)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


# alternatives separated by ' | ', matched in that order
def findall_multi(context, path):
    if context is None or not path:
        return []
    out, seen = [], set()
    for part in [p.strip() for p in path.split(" | ")] if " | " in path else [path]:
        if not part:
            continue
        for el in context.findall(to_relative_xpath(part)):
            if id(el) not in seen:
                seen.add(id(el))
                out.append(el)
    return out


def _spec_matches(context, spec):
    path_part, attr_part = parse_field_spec(spec or "")
    if path_part:
        return findall_multi(context, path_part), attr_part
    return [context], attr_part


def _lang_ok(el, context, lang_attr, lang_val, parents):
    if not lang_attr:
        return True
    node = el
    while node is not None:
        if node.get(lang_attr) is not None:
            return node.get(lang_attr) == lang_val
        if node is context:
            return False
        node = parents.get(node)
    return False


# the language attribute may be on the match or on an ancestor (<form lang><text>)
def values_at(context, spec, lang_attr="", lang_val="", exclude_tags=()):
    if context is None:
        return []
    matches, attr = _spec_matches(context, spec)
    parents = {c: p for p in context.iter() for c in p} if lang_attr else {}
    out = []
    for el in matches:
        if not _lang_ok(el, context, lang_attr, lang_val, parents):
            continue
        v = (el.get(attr) or "").strip() if attr else plain_text(el, exclude_tags)
        if v:
            out.append(v)
    return out


def value_at(context, spec, lang_attr="", lang_val="", exclude_tags=()):
    vals = values_at(context, spec, lang_attr, lang_val, exclude_tags)
    return vals[0] if vals else ""


# one rule per line: 'A => B', 'A =>' (delete A), 're:PATTERN => B'
def parse_rules(text):
    rules = []
    for line in (text or "").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if "=>" in line:
            a, b = line.split("=>", 1)
        else:
            a, b = line, ""
        a, b = a.strip(), b.strip()
        if a.startswith("re:"):
            try:
                rules.append(("re", re.compile(a[3:]), b))
            except re.error:
                continue
        elif a:
            rules.append(("lit", a, b))
    return rules


def apply_rules(text, rules):
    for kind, a, b in rules or []:
        text = a.sub(b, text) if kind == "re" else text.replace(a, b)
    return text


def rules_editor(label, key, help_text="", placeholder=""):
    st.session_state[key] = st.text_area(
        label, value=st.session_state.get(key, ""), key=f"_rules_{key}",
        height=90, placeholder=placeholder,
        help=(help_text + "\n\n" if help_text else "") +
             "One rule per line: `A => B` replaces A by B; `A =>` or a bare `A` "
             "deletes A; prefix with `re:` for a regular expression "
             "(e.g. `re:\\[.*?\\] =>`).")
    bad = [l for l in st.session_state[key].splitlines()
           if l.strip().startswith("re:") and not parse_rules(l)]
    if bad:
        st.error("Invalid regular expression: " + ", ".join(f"`{b}`" for b in bad))


def _relative_paths(elem, attr_value_cap=12):
    out = set()

    def walk(el, path):
        for ch in el:
            p = path + [ch.tag]
            sp = "./" + "/".join(p)
            if ch.text and ch.text.strip():
                out.add(sp)
            for a in ch.attrib:
                out.add(f"{sp}@{a}")
            walk(ch, p)
    for a in elem.attrib:
        out.add(f"@{a}")
    walk(elem, [])
    return out


# relative paths below the elements, with [@attr='v'] variants for attributes taking few values
def path_options(elems, max_samples=200):
    elems = list(elems)[:max_samples]
    paths = set()
    attr_vals = defaultdict(set)

    for e in elems:
        paths |= _relative_paths(e)
        def walk(el, path):
            for ch in el:
                p = path + [ch.tag]
                for a, v in ch.attrib.items():
                    attr_vals[("/".join(p), a)].add(v)
                walk(ch, p)
        walk(e, [])

    for (p, a), vals in attr_vals.items():
        if 2 <= len(vals) <= 12:
            parts = p.split("/")
            for v in vals:
                if "'" in v:
                    continue
                pred = f"{parts[-1]}[@{a}='{v}']"
                base = "./" + "/".join(parts[:-1] + [pred])
                for q in list(paths):
                    if q == "./" + p or q.startswith("./" + p + "/"):
                        paths.add(base + q[len("./" + p):])
    return sorted(paths, key=lambda x: (x.count("/"), x))


def path_picker(label, key, elems, allow_none=True, help_text="", self_label=None):
    elems = list(elems)
    opts = path_options(elems)
    CUSTOM = "Custom path"
    SELF = self_label or "(the element's own text)"
    head = (["(none)"] if allow_none else []) + [SELF]
    options = head + opts + [CUSTOM]
    cur = st.session_state.get(key, "")
    if cur == ".":
        cur_opt = SELF
    elif not cur:
        cur_opt = "(none)" if allow_none else SELF
    elif cur in opts:
        cur_opt = cur
    else:
        cur_opt = CUSTOM
    choice = st.selectbox(label, options, index=options.index(cur_opt),
                          key=f"_pp_{key}", help=help_text)
    if choice == CUSTOM:
        val = st.text_input("Custom path (relative; ElementTree XPath, optional @attr)",
                            value=cur if cur_opt == CUSTOM else "",
                            key=f"_ppc_{key}", placeholder="e.g. ./a/b[@type='x']@value")
    elif choice == "(none)":
        val = ""
    elif choice == SELF:
        val = "."
    else:
        val = choice
    st.session_state[key] = val
    if val and elems:
        hits = sum(1 for e in elems if value_at(e, "" if val == "." else val))
        sample = [value_at(e, "" if val == "." else val) for e in elems[:40]]
        sample = [x for x in sample if x][:4]
        st.caption(f"Found in {hits:,} of {len(elems):,} elements"
                   + (f", e.g. {', '.join(f'`{x[:40]}`' for x in sample)}" if sample else ""))
    return val


def norm_spec(spec):
    return "" if spec in (".", None) else spec


def lang_filter_ui(key_attr, key_val, elems, spec, label="Language filter"):
    attrs = defaultdict(set)
    for e in list(elems)[:300]:
        parents = {c: p for p in e.iter() for c in p}
        matches, _ = _spec_matches(e, norm_spec(spec))
        for m in matches:
            node = m
            while node is not None:
                for a, v in node.attrib.items():
                    attrs[a].add(v)
                if node is e:
                    break
                node = parents.get(node)
    attrs = {a: v for a, v in attrs.items() if 1 <= len(v) <= 50}
    if not attrs:
        st.session_state[key_attr] = ""
        st.session_state[key_val] = ""
        return
    c1, c2 = st.columns(2)
    names = ["(none)"] + sorted(attrs)
    cur = st.session_state.get(key_attr, "")
    with c1:
        a = st.selectbox(f"{label}: attribute", names,
                         index=names.index(cur) if cur in names else 0, key=f"_lf_{key_attr}")
    st.session_state[key_attr] = "" if a == "(none)" else a
    with c2:
        if st.session_state[key_attr]:
            vals = sorted(attrs[st.session_state[key_attr]])
            curv = st.session_state.get(key_val, "")
            st.session_state[key_val] = st.selectbox(
                f"{label}: value", vals, index=vals.index(curv) if curv in vals else 0,
                key=f"_lfv_{key_val}")
        else:
            st.session_state[key_val] = ""


# {name} is URL-encoded, {name:raw} is not; <<...>> is dropped if any of its placeholders is empty
def fill_link_pattern(pattern, fields):
    from urllib.parse import quote
    ph = re.compile(r"\{(\w+)(?::(raw))?\}")

    def optional(m):
        names = [n for n, _ in ph.findall(m.group(1))]
        return m.group(1) if all(fields.get(n) for n in names) else ""

    text = re.sub(r"<<(.*?)>>", optional, pattern or "")
    out, pos = [], 0
    for m in ph.finditer(text):
        out.append(quote(text[pos:m.start()], safe=":/?#[]@!$&'()*+,;=%~"))
        val = fields.get(m.group(1), "") or ""
        out.append(val if m.group(2) else quote(val, safe=""))
        pos = m.end()
    out.append(quote(text[pos:], safe=":/?#[]@!$&'()*+,;=%~"))
    return "".join(out)


# pairs='[] ‹›': remove the delimiters, keep the content
def unwrap_pairs(text, pairs):
    for pair in (pairs or "").split():
        if len(pair) == 2:
            o, c = re.escape(pair[0]), re.escape(pair[1])
            text = re.sub(f"{o}([^{c}]*){c}", r"\1", text)
    return text


# Shared UI components

def require_xml():
    root = st.session_state.get("xml_root")
    fname = st.session_state.get("xml_filename", "")
    if root is None:
        st.warning("No XML file loaded. Please go to the **Home** page and upload your file first.")
        st.stop()
    return root, fname


def sidebar_file_status():
    with st.sidebar:
        st.markdown("## LExport")
        st.markdown("---")
        fname = st.session_state.get("xml_filename", "")
        if st.session_state.get("xml_root") is not None:
            st.success(f"**{fname}**")
        else:
            st.warning("No file loaded.")
            st.page_link("app.py", label="Upload a file")


# with root and entry_tag, a tag found at several paths can be narrowed to one path
def tag_selector(label, key, tags, help_text="", allow_none=False,
                  root=None, entry_tag=None):
    options = (["(none)"] + list(tags)) if allow_none else list(tags)
    current = st.session_state.get(key, "")
    current_tag = current.rsplit("/", 1)[-1] if current else current
    default_idx = options.index(current_tag) if current_tag in options else 0
    choice = st.selectbox(label, options, index=default_idx, help=help_text, key=f"_sel_{key}")
    value = "" if choice == "(none)" else choice

    if value and root is not None and entry_tag is not None:
        paths = find_tag_paths(root, entry_tag, value)
        if len(paths) > 1:
            sorted_paths = sorted(paths.items(), key=lambda kv: -kv[1])
            path_options = [p for p, _ in sorted_paths]
            path_labels = {
                p: f"{p}  ({n} occurrence{'s' if n != 1 else ''})"
                for p, n in sorted_paths
            }
            st.caption(
                f"`<{value}>` appears at **{len(paths)}** different positions "
                "within entries. Choose which one you mean:"
            )
            current_path = current if current in path_options else path_options[0]
            chosen_path = st.selectbox(
                f"Which `<{value}>`?",
                path_options,
                index=path_options.index(current_path),
                format_func=lambda p: path_labels[p],
                key=f"_path_{key}",
            )
            value = chosen_path

    st.session_state[key] = value
    return value


def show_sample_values(root, entry_tag, child_tag, n=5):
    samples = []
    for entry in root.iter(entry_tag):
        v = find_text(entry, child_tag)
        if v:
            samples.append(v)
        if len(samples) >= n:
            break
    if samples:
        st.caption(f"Sample values: {', '.join(samples)}")


def wizard_progress(steps, current_step):
    cols = st.columns(len(steps))
    for i, (col, name) in enumerate(zip(cols, steps)):
        if i < current_step:
            col.markdown(
                f"<div style='text-align:center;color:#4CAF50;font-size:0.72rem'>{i + 1}<br>{name}</div>",
                unsafe_allow_html=True,
            )
        elif i == current_step:
            col.markdown(
                f"<div style='text-align:center;color:#1976D2;font-weight:bold;font-size:0.72rem'>{i + 1}<br>{name}</div>",
                unsafe_allow_html=True,
            )
        else:
            col.markdown(
                f"<div style='text-align:center;color:#bbb;font-size:0.72rem'>{i + 1}<br>{name}</div>",
                unsafe_allow_html=True,
            )
    st.markdown("---")


def nav_buttons(step_key, total_steps, next_label="Next", next_disabled=False, back=True):
    col1, col2 = st.columns([1, 5])
    with col1:
        if back and st.session_state.get(step_key, 0) > 0:
            if st.button("Back", key=f"back_{step_key}_{st.session_state[step_key]}"):
                st.session_state[step_key] -= 1
                st.rerun()
    with col2:
        if st.button(next_label, disabled=next_disabled, type="primary",
                     key=f"next_{step_key}_{st.session_state[step_key]}"):
            st.session_state[step_key] += 1
            st.rerun()


# Text utilities

def ensure_period(text):
    if not text:
        return text
    text = text.rstrip()
    return text if text[-1] in ".!?" else text + "."


def close_unbalanced(text, o, c):
    diff = text.count(o) - text.count(c)
    return text + c * diff if diff > 0 else text


# Bold the headword as a whole word, else a reduplicated form of it (leplep, wuwuh, nonon).
# A prefix (a-) may be followed by letters, a suffix (-ga) preceded by them.
def bold_lemma(text, base):
    form = (base or "").strip("-")
    if not form:
        return text
    letter = r"[^\W\d_\u2080-\u2089]|[\u0300-\u036f]"
    left = f"(?<!{letter})"
    right = f"(?!{letter})"
    patterns = [left + re.escape(form) + right]
    # affixes: first as written after/before a hyphen, then anywhere in a word
    if base.startswith("-"):
        patterns = [f"(?<=-){re.escape(form)}{right}", re.escape(form) + right]
    elif base.endswith("-"):
        patterns = [f"{left}{re.escape(form)}(?=-)", left + re.escape(form)]
    for pat in patterns:
        bolded, n = re.subn(pat, lambda m: f"'''{m.group()}'''",
                            text, count=1, flags=re.IGNORECASE)
        if n:
            return bolded
    if base != form:
        return text
    f = form.lower()
    for m in re.finditer(f"(?:{letter})+", text):
        w = m.group().lower()
        extra = len(w) - len(f)
        if 0 < extra <= len(f) and (
                (w.endswith(f) and f.startswith(w[:extra])) or
                (w.startswith(f) and f.endswith(w[-extra:]))):
            return text[:m.start()] + f"'''{m.group()}'''" + text[m.end():]
    return text


def normalize_lemma(text, pairs=""):
    return unwrap_pairs(text, pairs)


# source document of a corpus link: regex match, else the URL without #fragment and ?query
def corpus_source_id(url, id_regex=""):
    url = (url or "").strip()
    if not url:
        return ""
    if id_regex:
        try:
            m = re.search(id_regex, url)
        except re.error:
            m = None
        if not m:
            return ""
        return m.group(1) if m.groups() else m.group(0)
    return re.split(r"[#?]", url, 1)[0]


def collect_corpus_ids(contexts, link_spec, id_regex=""):
    ids = {}
    for ctx in contexts:
        for url in values_at(ctx, link_spec):
            sid = corpus_source_id(url, id_regex)
            if sid and sid not in ids:
                ids[sid] = url
    return ids
# XML introspection

def collect_all_tags(root):
    return sorted({el.tag for el in root.iter()})


def collect_child_tags(root, entry_tag):
    tags = set()
    for entry in root.iter(entry_tag):
        for child in entry.iter():
            if child is not entry:
                tags.add(child.tag)
    return sorted(tags)


def get_unique_text_values(root, entry_tag, child_tag):
    values = set()
    for entry in root.iter(entry_tag):
        for el in entry.findall(f".//{child_tag}"):
            if el.text and el.text.strip():
                values.add(el.text.strip())
    return sorted(values)


def get_unique_attr_values(root, tag, attr):
    return sorted({el.get(attr) for el in root.iter(tag) if el.get(attr)})


# Attribute-aware field reading

# a final @attr, not the @ of a predicate such as [@lang='en']
_ATTR_SUFFIX = re.compile(r"^(.*)@([A-Za-z_][\w.:-]*)$")


# 'path@attr' -> (path, attr); anything else -> (spec, None)
def parse_field_spec(spec):
    if spec:
        m = _ATTR_SUFFIX.match(spec.strip())
        if m:
            return m.group(1).strip(), m.group(2)
    return spec, None


# text of the element at spec, or the attribute value with 'path@attr'
def get_field_value(elem, spec):
    if not spec or elem is None:
        return ""
    path_part, attr_part = parse_field_spec(spec)
    if attr_part and not path_part:
        return (elem.get(attr_part) or "").strip()
    xpath = to_relative_xpath(path_part)
    if not xpath:
        return ""
    el = elem.find(xpath)
    if el is None:
        return ""
    if attr_part:
        return (el.get(attr_part) or "").strip()
    return (el.text or "").strip()


def get_unique_field_values(root, entry_tag, spec):
    if not spec:
        return []
    path_part, attr_part = parse_field_spec(spec)
    xpath = to_relative_xpath(path_part) if path_part else None
    if not xpath:
        return []
    values = set()
    for entry in root.iter(entry_tag):
        for el in entry.findall(xpath):
            if attr_part:
                v = el.get(attr_part, "").strip()
            else:
                v = (el.text or "").strip()
            if v:
                values.add(v)
    return sorted(values)


def collect_element_attrs(root, entry_tag, tag_or_path):
    path_part, _ = parse_field_spec(tag_or_path)
    xpath = to_relative_xpath(path_part)
    if not xpath:
        return {}
    attrs = defaultdict(set)
    for entry in root.iter(entry_tag):
        for el in entry.findall(xpath):
            for k, v in el.attrib.items():
                if v.strip():
                    attrs[k].add(v.strip())
    return {k: sorted(v) for k, v in attrs.items()}


# Path disambiguation

# bare tag -> './/tag' (anywhere below); paths are left as they are
def to_relative_xpath(tag_or_path):
    if not tag_or_path:
        return None
    if "/" in tag_or_path:
        return tag_or_path
    return f".//{tag_or_path}"


# like root.iter(), but also accepts a relative path from the entry
def iter_path(root, tag_or_path, entry_tag=None):
    if not tag_or_path:
        return
    if "/" not in tag_or_path:
        yield from root.iter(tag_or_path)
        return
    if not entry_tag:
        return
    xpath = to_relative_xpath(tag_or_path)
    for entry in root.iter(entry_tag):
        yield from entry.findall(xpath)


# {relative path: occurrences} for a tag inside entries
def find_tag_paths(root, entry_tag, target_tag):
    path_counts = defaultdict(int)

    def walk(elem, path_so_far):
        for child in elem:
            child_path = path_so_far + [child.tag]
            if child.tag == target_tag:
                path_counts["./" + "/".join(child_path)] += 1
            walk(child, child_path)

    for entry in root.iter(entry_tag):
        walk(entry, [])

    return dict(path_counts)


# Coverage report

# for each field, the entries with a non-empty value, read as the converters read it
def validate_field_coverage(root, entry_tag, field_specs, lemma_path=None):
    entries = list(root.iter(entry_tag)) if entry_tag else []
    total = len(entries)
    report = []

    for spec in field_specs:
        path = spec.get("path")
        if not path:
            continue
        inner = norm_spec(path)
        ctx_path = spec.get("context")
        attr = spec.get("attr") or ""
        value = spec.get("value") or ""
        if not attr or not value:
            attr = value = ""

        matching = 0
        missing_samples = []
        for entry in entries:
            contexts = findall_multi(entry, ctx_path) if ctx_path else [entry]
            if not contexts and spec.get("fallback_to_entry"):
                contexts = [entry]
            if any(value_at(c, inner, attr, value) for c in contexts):
                matching += 1
            elif lemma_path and len(missing_samples) < 5:
                lemma_val = value_at(entry, lemma_path)
                if lemma_val:
                    missing_samples.append(lemma_val)

        missing = total - matching
        report.append({
            "label": spec["label"],
            "total_entries": total,
            "matching_entries": matching,
            "missing_entries": missing,
            "missing_pct": round(100 * missing / total, 1) if total else 0.0,
            "sample_missing": missing_samples,
            "required": spec.get("required", True),
        })
    return report


def render_coverage_report(report, expanded_threshold=0.0, unit="entries"):
    if not report:
        return

    any_missing = any(r["missing_entries"] > 0 for r in report)
    max_missing_pct = max((r["missing_pct"] for r in report if r.get("required", True)),
                          default=0.0)

    if not any_missing:
        st.success(f"All configured fields are present on every one of the "
                   f"{report[0]['total_entries']:,} {unit}.")
        return

    label = f"Coverage check: some fields are missing on some {unit}"
    with st.expander(label, expanded=(max_missing_pct > expanded_threshold)):
        st.caption(
            "Fields marked in yellow are needed for every item of the output; "
            "fields in blue are optional, and are simply omitted where absent. "
            "Conversion can proceed either way."
        )
        for r in report:
            if r["missing_entries"] == 0:
                st.markdown(f"**{r['label']}**: present on all "
                            f"{r['total_entries']:,} {unit}.")
                continue

            severity = st.warning if r.get("required", True) else st.info
            severity(
                f"**{r['label']}**: missing on **{r['missing_entries']:,}** of "
                f"**{r['total_entries']:,}** {unit} ({r['missing_pct']}%)."
            )
            if r["sample_missing"]:
                sample_str = ", ".join(f"`{s}`" for s in r["sample_missing"])
                more = " (showing first 5)" if r["missing_entries"] > 5 else ""
                st.caption(f"e.g. {sample_str}{more}")


def coverage_panel(root, entry_tag, field_specs, lemma_path=None, unit="entries"):
    specs = [s for s in field_specs if s.get("path")]
    st.markdown("#### Coverage check")
    if not entry_tag or not specs:
        st.caption("Nothing to check: no fields configured.")
        return []
    report = validate_field_coverage(root, entry_tag, specs, lemma_path=lemma_path)
    render_coverage_report(report, unit=unit)
    return report


def sample_entries(root, entry_tag, n=2):
    return [
        ET.tostring(entry, encoding="unicode")
        for i, entry in enumerate(root.iter(entry_tag))
        if i < n
    ]


def find_text(entry, path):
    xpath = to_relative_xpath(path)
    if not xpath:
        return ""
    el = entry.find(xpath)
    return el.text.strip() if el is not None and el.text else ""


def get_elem_plain_text(elem):
    parts = [elem.text or ""]
    for child in elem:
        parts.append(child.text or "")
        parts.append(child.tail or "")
    return "".join(parts)


# Value extraction
# A field spec is relative to a context element: '' (the element itself), 'tag' (anywhere
# below), './a/b' (ElementTree XPath, predicates allowed), 'path@attr' or '@attr'.

# all text inside elem; excluded elements given as 'tag' or "tag[@attr='v']"
def plain_text(elem, exclude_tags=()):
    if elem is None:
        return ""
    rules = []
    for item in exclude_tags or ():
        m = re.match(r"^([^\[\s]+)\[@([\w:.-]+)=['\"]([^'\"]*)['\"]\]$", item)
        rules.append((m.group(1), m.group(2), m.group(3)) if m else (item, None, None))

    def excluded(el):
        return any(el.tag == t and (a is None or el.get(a) == v) for t, a, v in rules)

    parts = []

    def walk(el, top):
        if not top and excluded(el):
            parts.append(el.tail or "")
            return
        parts.append(el.text or "")
        for ch in el:
            walk(ch, False)
        if not top:
            parts.append(el.tail or "")

    walk(elem, True)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


# alternatives separated by ' | ', matched in that order
def findall_multi(context, path):
    if context is None or not path:
        return []
    out, seen = [], set()
    for part in [p.strip() for p in path.split(" | ")] if " | " in path else [path]:
        if not part:
            continue
        for el in context.findall(to_relative_xpath(part)):
            if id(el) not in seen:
                seen.add(id(el))
                out.append(el)
    return out


def _spec_matches(context, spec):
    path_part, attr_part = parse_field_spec(spec or "")
    if path_part:
        return findall_multi(context, path_part), attr_part
    return [context], attr_part


def _lang_ok(el, context, lang_attr, lang_val, parents):
    if not lang_attr:
        return True
    node = el
    while node is not None:
        if node.get(lang_attr) is not None:
            return node.get(lang_attr) == lang_val
        if node is context:
            return False
        node = parents.get(node)
    return False


# the language attribute may be on the match or on an ancestor (<form lang><text>)
def values_at(context, spec, lang_attr="", lang_val="", exclude_tags=()):
    if context is None:
        return []
    matches, attr = _spec_matches(context, spec)
    parents = {c: p for p in context.iter() for c in p} if lang_attr else {}
    out = []
    for el in matches:
        if not _lang_ok(el, context, lang_attr, lang_val, parents):
            continue
        v = (el.get(attr) or "").strip() if attr else plain_text(el, exclude_tags)
        if v:
            out.append(v)
    return out


def value_at(context, spec, lang_attr="", lang_val="", exclude_tags=()):
    vals = values_at(context, spec, lang_attr, lang_val, exclude_tags)
    return vals[0] if vals else ""


# one rule per line: 'A => B', 'A =>' (delete A), 're:PATTERN => B'
def parse_rules(text):
    rules = []
    for line in (text or "").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if "=>" in line:
            a, b = line.split("=>", 1)
        else:
            a, b = line, ""
        a, b = a.strip(), b.strip()
        if a.startswith("re:"):
            try:
                rules.append(("re", re.compile(a[3:]), b))
            except re.error:
                continue
        elif a:
            rules.append(("lit", a, b))
    return rules


def apply_rules(text, rules):
    for kind, a, b in rules or []:
        text = a.sub(b, text) if kind == "re" else text.replace(a, b)
    return text


def rules_editor(label, key, help_text="", placeholder=""):
    st.session_state[key] = st.text_area(
        label, value=st.session_state.get(key, ""), key=f"_rules_{key}",
        height=90, placeholder=placeholder,
        help=(help_text + "\n\n" if help_text else "") +
             "One rule per line: `A => B` replaces A by B; `A =>` or a bare `A` "
             "deletes A; prefix with `re:` for a regular expression "
             "(e.g. `re:\\[.*?\\] =>`).")
    bad = [l for l in st.session_state[key].splitlines()
           if l.strip().startswith("re:") and not parse_rules(l)]
    if bad:
        st.error("Invalid regular expression: " + ", ".join(f"`{b}`" for b in bad))


def _relative_paths(elem, attr_value_cap=12):
    out = set()

    def walk(el, path):
        for ch in el:
            p = path + [ch.tag]
            sp = "./" + "/".join(p)
            if ch.text and ch.text.strip():
                out.add(sp)
            for a in ch.attrib:
                out.add(f"{sp}@{a}")
            walk(ch, p)
    for a in elem.attrib:
        out.add(f"@{a}")
    walk(elem, [])
    return out


# relative paths below the elements, with [@attr='v'] variants for attributes taking few values
def path_options(elems, max_samples=200):
    elems = list(elems)[:max_samples]
    paths = set()
    attr_vals = defaultdict(set)

    for e in elems:
        paths |= _relative_paths(e)
        def walk(el, path):
            for ch in el:
                p = path + [ch.tag]
                for a, v in ch.attrib.items():
                    attr_vals[("/".join(p), a)].add(v)
                walk(ch, p)
        walk(e, [])

    for (p, a), vals in attr_vals.items():
        if 2 <= len(vals) <= 12:
            parts = p.split("/")
            for v in vals:
                if "'" in v:
                    continue
                pred = f"{parts[-1]}[@{a}='{v}']"
                base = "./" + "/".join(parts[:-1] + [pred])
                for q in list(paths):
                    if q == "./" + p or q.startswith("./" + p + "/"):
                        paths.add(base + q[len("./" + p):])
    return sorted(paths, key=lambda x: (x.count("/"), x))


def path_picker(label, key, elems, allow_none=True, help_text="", self_label=None):
    elems = list(elems)
    opts = path_options(elems)
    CUSTOM = "Custom path"
    SELF = self_label or "(the element's own text)"
    head = (["(none)"] if allow_none else []) + [SELF]
    options = head + opts + [CUSTOM]
    cur = st.session_state.get(key, "")
    if cur == ".":
        cur_opt = SELF
    elif not cur:
        cur_opt = "(none)" if allow_none else SELF
    elif cur in opts:
        cur_opt = cur
    else:
        cur_opt = CUSTOM
    choice = st.selectbox(label, options, index=options.index(cur_opt),
                          key=f"_pp_{key}", help=help_text)
    if choice == CUSTOM:
        val = st.text_input("Custom path (relative; ElementTree XPath, optional @attr)",
                            value=cur if cur_opt == CUSTOM else "",
                            key=f"_ppc_{key}", placeholder="e.g. ./a/b[@type='x']@value")
    elif choice == "(none)":
        val = ""
    elif choice == SELF:
        val = "."
    else:
        val = choice
    st.session_state[key] = val
    if val and elems:
        hits = sum(1 for e in elems if value_at(e, "" if val == "." else val))
        sample = [value_at(e, "" if val == "." else val) for e in elems[:40]]
        sample = [x for x in sample if x][:4]
        st.caption(f"Found in {hits:,} of {len(elems):,} elements"
                   + (f", e.g. {', '.join(f'`{x[:40]}`' for x in sample)}" if sample else ""))
    return val


def norm_spec(spec):
    return "" if spec in (".", None) else spec


def lang_filter_ui(key_attr, key_val, elems, spec, label="Language filter"):
    attrs = defaultdict(set)
    for e in list(elems)[:300]:
        parents = {c: p for p in e.iter() for c in p}
        matches, _ = _spec_matches(e, norm_spec(spec))
        for m in matches:
            node = m
            while node is not None:
                for a, v in node.attrib.items():
                    attrs[a].add(v)
                if node is e:
                    break
                node = parents.get(node)
    attrs = {a: v for a, v in attrs.items() if 1 <= len(v) <= 50}
    if not attrs:
        st.session_state[key_attr] = ""
        st.session_state[key_val] = ""
        return
    c1, c2 = st.columns(2)
    names = ["(none)"] + sorted(attrs)
    cur = st.session_state.get(key_attr, "")
    with c1:
        a = st.selectbox(f"{label}: attribute", names,
                         index=names.index(cur) if cur in names else 0, key=f"_lf_{key_attr}")
    st.session_state[key_attr] = "" if a == "(none)" else a
    with c2:
        if st.session_state[key_attr]:
            vals = sorted(attrs[st.session_state[key_attr]])
            curv = st.session_state.get(key_val, "")
            st.session_state[key_val] = st.selectbox(
                f"{label}: value", vals, index=vals.index(curv) if curv in vals else 0,
                key=f"_lfv_{key_val}")
        else:
            st.session_state[key_val] = ""


# {name} is URL-encoded, {name:raw} is not; <<...>> is dropped if any of its placeholders is empty
def fill_link_pattern(pattern, fields):
    from urllib.parse import quote
    ph = re.compile(r"\{(\w+)(?::(raw))?\}")

    def optional(m):
        names = [n for n, _ in ph.findall(m.group(1))]
        return m.group(1) if all(fields.get(n) for n in names) else ""

    text = re.sub(r"<<(.*?)>>", optional, pattern or "")
    out, pos = [], 0
    for m in ph.finditer(text):
        out.append(quote(text[pos:m.start()], safe=":/?#[]@!$&'()*+,;=%~"))
        val = fields.get(m.group(1), "") or ""
        out.append(val if m.group(2) else quote(val, safe=""))
        pos = m.end()
    out.append(quote(text[pos:], safe=":/?#[]@!$&'()*+,;=%~"))
    return "".join(out)


# pairs='[] ‹›': remove the delimiters, keep the content
def unwrap_pairs(text, pairs):
    for pair in (pairs or "").split():
        if len(pair) == 2:
            o, c = re.escape(pair[0]), re.escape(pair[1])
            text = re.sub(f"{o}([^{c}]*){c}", r"\1", text)
    return text


# Shared UI components

def require_xml():
    root = st.session_state.get("xml_root")
    fname = st.session_state.get("xml_filename", "")
    if root is None:
        st.warning("No XML file loaded. Please go to the **Home** page and upload your file first.")
        st.stop()
    return root, fname


def sidebar_file_status():
    with st.sidebar:
        st.markdown("## LExport")
        st.markdown("---")
        fname = st.session_state.get("xml_filename", "")
        if st.session_state.get("xml_root") is not None:
            st.success(f"**{fname}**")
        else:
            st.warning("No file loaded.")
            st.page_link("app.py", label="Upload a file")


# with root and entry_tag, a tag found at several paths can be narrowed to one path
def tag_selector(label, key, tags, help_text="", allow_none=False,
                  root=None, entry_tag=None):
    options = (["(none)"] + list(tags)) if allow_none else list(tags)
    current = st.session_state.get(key, "")
    current_tag = current.rsplit("/", 1)[-1] if current else current
    default_idx = options.index(current_tag) if current_tag in options else 0
    choice = st.selectbox(label, options, index=default_idx, help=help_text, key=f"_sel_{key}")
    value = "" if choice == "(none)" else choice

    if value and root is not None and entry_tag is not None:
        paths = find_tag_paths(root, entry_tag, value)
        if len(paths) > 1:
            sorted_paths = sorted(paths.items(), key=lambda kv: -kv[1])
            path_options = [p for p, _ in sorted_paths]
            path_labels = {
                p: f"{p}  ({n} occurrence{'s' if n != 1 else ''})"
                for p, n in sorted_paths
            }
            st.caption(
                f"`<{value}>` appears at **{len(paths)}** different positions "
                "within entries. Choose which one you mean:"
            )
            current_path = current if current in path_options else path_options[0]
            chosen_path = st.selectbox(
                f"Which `<{value}>`?",
                path_options,
                index=path_options.index(current_path),
                format_func=lambda p: path_labels[p],
                key=f"_path_{key}",
            )
            value = chosen_path

    st.session_state[key] = value
    return value


def show_sample_values(root, entry_tag, child_tag, n=5):
    samples = []
    for entry in root.iter(entry_tag):
        v = find_text(entry, child_tag)
        if v:
            samples.append(v)
        if len(samples) >= n:
            break
    if samples:
        st.caption(f"Sample values: {', '.join(samples)}")


def wizard_progress(steps, current_step):
    cols = st.columns(len(steps))
    for i, (col, name) in enumerate(zip(cols, steps)):
        if i < current_step:
            col.markdown(
                f"<div style='text-align:center;color:#4CAF50;font-size:0.72rem'>{i + 1}<br>{name}</div>",
                unsafe_allow_html=True,
            )
        elif i == current_step:
            col.markdown(
                f"<div style='text-align:center;color:#1976D2;font-weight:bold;font-size:0.72rem'>{i + 1}<br>{name}</div>",
                unsafe_allow_html=True,
            )
        else:
            col.markdown(
                f"<div style='text-align:center;color:#bbb;font-size:0.72rem'>{i + 1}<br>{name}</div>",
                unsafe_allow_html=True,
            )
    st.markdown("---")


def nav_buttons(step_key, total_steps, next_label="Next", next_disabled=False, back=True):
    col1, col2 = st.columns([1, 5])
    with col1:
        if back and st.session_state.get(step_key, 0) > 0:
            if st.button("Back", key=f"back_{step_key}_{st.session_state[step_key]}"):
                st.session_state[step_key] -= 1
                st.rerun()
    with col2:
        if st.button(next_label, disabled=next_disabled, type="primary",
                     key=f"next_{step_key}_{st.session_state[step_key]}"):
            st.session_state[step_key] += 1
            st.rerun()


# Text utilities

def ensure_period(text):
    if not text:
        return text
    text = text.rstrip()
    return text if text[-1] in ".!?" else text + "."


def close_unbalanced(text, o, c):
    diff = text.count(o) - text.count(c)
    return text + c * diff if diff > 0 else text


# Bold the headword as a whole word, else a reduplicated form of it (leplep, wuwuh, nonon).
# A prefix (a-) may be followed by letters, a suffix (-ga) preceded by them.
def bold_lemma(text, base):
    form = (base or "").strip("-")
    if not form:
        return text
    letter = r"[^\W\d_\u2080-\u2089]|[\u0300-\u036f]"
    left = f"(?<!{letter})"
    right = f"(?!{letter})"
    patterns = [left + re.escape(form) + right]
    # affixes: first as written after/before a hyphen, then anywhere in a word
    if base.startswith("-"):
        patterns = [f"(?<=-){re.escape(form)}{right}", re.escape(form) + right]
    elif base.endswith("-"):
        patterns = [f"{left}{re.escape(form)}(?=-)", left + re.escape(form)]
    for pat in patterns:
        bolded, n = re.subn(pat, lambda m: f"'''{m.group()}'''",
                            text, count=1, flags=re.IGNORECASE)
        if n:
            return bolded
    if base != form:
        return text
    f = form.lower()
    for m in re.finditer(f"(?:{letter})+", text):
        w = m.group().lower()
        extra = len(w) - len(f)
        if 0 < extra <= len(f) and (
                (w.endswith(f) and f.startswith(w[:extra])) or
                (w.startswith(f) and f.endswith(w[-extra:]))):
            return text[:m.start()] + f"'''{m.group()}'''" + text[m.end():]
    return text


def normalize_lemma(text, pairs=""):
    return unwrap_pairs(text, pairs)


# source document of a corpus link: regex match, else the URL without #fragment and ?query
def corpus_source_id(url, id_regex=""):
    url = (url or "").strip()
    if not url:
        return ""
    if id_regex:
        try:
            m = re.search(id_regex, url)
        except re.error:
            m = None
        if not m:
            return ""
        return m.group(1) if m.groups() else m.group(0)
    return re.split(r"[#?]", url, 1)[0]


def collect_corpus_ids(contexts, link_spec, id_regex=""):
    ids = {}
    for ctx in contexts:
        for url in values_at(ctx, link_spec):
            sid = corpus_source_id(url, id_regex)
            if sid and sid not in ids:
                ids[sid] = url
    return ids

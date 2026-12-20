import json
import time
import xml.etree.ElementTree as ET

import streamlit as st
from lp_utils import (
    require_xml, sidebar_file_status, wizard_progress, nav_buttons,
    render_coverage_report, value_at, path_picker, lang_filter_ui, norm_spec,
)

st.set_page_config(page_title="LExport | DIG4EL", layout="wide")
sidebar_file_status()
root, fname = require_xml()

# Session state
DEFAULTS = {
    "dig4el_mode": "Conversational Questionnaire (CQ)",


    # CQ wizard
    "dig4el_cq_step": 0,
    "dig4el_example_tag": "",
    "dig4el_cq_pivot_path": "",
    "dig4el_cq_pivot_attr": "",
    "dig4el_pivot_lang": "",
    "dig4el_cq_target_path": "",
    "dig4el_cq_target_attr": "",
    "dig4el_target_lang": "",
    "dig4el_pivot_label": "",
    "dig4el_target_label": "",
    "dig4el_delimiters": " .,;:!?…'\u0965",
    "dig4el_interviewer": "",
    "dig4el_interviewee": "",
    "dig4el_owner_name": "",
    "dig4el_owner_orcid": "",
    "dig4el_authorization": "accessed read-only by anyone via DIG4EL tools",
    "dig4el_location": "",
    "dig4el_cq_output": "",

    # Sentence Pairs wizard
    "dig4el_sp_step": 0,
    "dig4el_sp_wrapper_tag": "",
    "dig4el_sp_source_path": "",
    "dig4el_sp_source_attr": "",
    "dig4el_sp_source_lang": "",
    "dig4el_sp_target_path": "",
    "dig4el_sp_target_attr": "",
    "dig4el_sp_target_lang": "",
    "dig4el_sp_comment_tag": "",
    "dig4el_sp_output": "",
}
for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Helpers
# skips elements nested in another element with the same tag
def iter_outermost(root, tag):
    if not tag:
        return

    def walk(el):
        for ch in el:
            if ch.tag == tag:
                yield ch
            else:
                yield from walk(ch)
    if root.tag == tag:
        yield root
    else:
        yield from walk(root)


def iter_cq_examples(root, cfg):
    return iter_outermost(root, cfg["dig4el_example_tag"])


def cq_pair(ex, cfg):
    return (value_at(ex, norm_spec(cfg["dig4el_cq_pivot_path"]),
                     cfg["dig4el_cq_pivot_attr"], cfg["dig4el_pivot_lang"]),
            value_at(ex, norm_spec(cfg["dig4el_cq_target_path"]),
                     cfg["dig4el_cq_target_attr"], cfg["dig4el_target_lang"]))


def sp_pair(wrapper, cfg):
    return (value_at(wrapper, norm_spec(cfg["dig4el_sp_source_path"]),
                     cfg["dig4el_sp_source_attr"], cfg["dig4el_sp_source_lang"]),
            value_at(wrapper, norm_spec(cfg["dig4el_sp_target_path"]),
                     cfg["dig4el_sp_target_attr"], cfg["dig4el_sp_target_lang"]))


# same report format as validate_field_coverage, counted on examples
def pair_coverage(examples, pair_fn, labels):
    examples = list(examples)
    total = len(examples)
    missing = [0, 0]
    samples = [[], []]
    for ex in examples:
        pair = pair_fn(ex)
        for i in (0, 1):
            if not pair[i]:
                missing[i] += 1
                other = pair[1 - i]
                if other and len(samples[i]) < 5:
                    samples[i].append(other[:40] + ("..." if len(other) > 40 else ""))
    return [{
        "label": labels[i],
        "total_entries": total,
        "matching_entries": total - missing[i],
        "missing_entries": missing[i],
        "missing_pct": round(100 * missing[i] / total, 1) if total else 0.0,
        "sample_missing": samples[i],
        "required": True,
    } for i in (0, 1)]


def side_ui(title, path_key, attr_key, val_key, examples):
    st.markdown(f"**{title}**")
    path_picker("Path to the sentence (relative to the example)", path_key, examples,
                allow_none=False)
    lang_filter_ui(attr_key, val_key, examples, st.session_state[path_key],
                   label="Language")
    n = sum(1 for ex in examples
            if value_at(ex, norm_spec(st.session_state[path_key]),
                        st.session_state[attr_key], st.session_state[val_key]))
    st.caption(f"{n:,} of {len(examples):,} examples have this sentence.")


def run_cq_conversion(root, cfg):
    pivot_lang   = cfg["dig4el_pivot_lang"]
    target_lang  = cfg["dig4el_target_lang"]
    pivot_label  = cfg["dig4el_pivot_label"] or pivot_lang
    target_label = cfg["dig4el_target_label"] or target_lang
    delimiters   = list(cfg["dig4el_delimiters"])

    data = {}
    index = 1
    for ex in iter_cq_examples(root, cfg):
        pivot_text, target_text = cq_pair(ex, cfg)
        if not pivot_text or not target_text:
            continue
        data[str(index)] = {
            "legacy index": "",
            "cq": pivot_text,
            "alternate_pivot": "",
            "translation": target_text,
            "concept_words": {},
            "comment": "",
        }
        index += 1

    return {
        "target language": target_label,
        "delimiters": delimiters,
        "pivot language": pivot_label,
        "cq_uid": str(int(time.time())),
        "data": data,
        "interviewer": cfg["dig4el_interviewer"],
        "interviewee": cfg["dig4el_interviewee"],
        "recording_uid": str(int(time.time())),
        "owner name": cfg["dig4el_owner_name"],
        "owner orcid": cfg["dig4el_owner_orcid"],
        "authorization": cfg["dig4el_authorization"],
        "location": cfg["dig4el_location"],
    }


def run_sp_conversion(root, cfg):
    comment_spec = norm_spec(cfg["dig4el_sp_comment_tag"])
    records = []
    for wrapper in iter_outermost(root, cfg["dig4el_sp_wrapper_tag"]):
        source_text, target_text = sp_pair(wrapper, cfg)
        if not source_text or not target_text:
            continue
        comment = value_at(wrapper, comment_spec) if cfg["dig4el_sp_comment_tag"] else ""
        records.append({
            "source": source_text,
            "target": target_text,
            "comments": comment,
        })
    return records


# Page header + mode selector
st.title("DIG4EL JSON Converter")
st.markdown(f"*Working with: **{fname}***")

mode = st.radio(
    "Output format",
    ["Conversational Questionnaire (CQ)", "Sentence Pairs"],
    index=["Conversational Questionnaire (CQ)", "Sentence Pairs"].index(
        st.session_state.dig4el_mode),
    horizontal=True,
)
if mode != st.session_state.dig4el_mode:
    st.session_state.dig4el_mode = mode
    st.rerun()

st.markdown("---")

# MODE A: Conversational Questionnaire
if st.session_state.dig4el_mode == "Conversational Questionnaire (CQ)":

    CQ_STEPS = ["XML structure", "Languages", "Delimiters", "Metadata", "Convert"]
    wizard_progress(CQ_STEPS, st.session_state.dig4el_cq_step)
    step = st.session_state.dig4el_cq_step

    # CQ Step 0: XML structure
    if step == 0:
        st.markdown("### XML structure")
        st.markdown(
            "Tell the converter where to find each example, and, inside it, the "
            "**pivot** sentence (the prompt language, typically the translation) and "
            "the **target** sentence (the language being documented)."
        )
        all_tags = sorted({el.tag for el in root.iter()})
        _opts = ["(choose)"] + all_tags
        _cur = st.session_state.dig4el_example_tag or "(choose)"
        _sel = st.selectbox("Example wrapper tag", _opts,
                            index=_opts.index(_cur) if _cur in _opts else 0,
                            help="Element wrapping each example.")
        st.session_state.dig4el_example_tag = "" if _sel == "(choose)" else _sel

        if st.session_state.dig4el_example_tag:
            _ex = list(iter_cq_examples(root, st.session_state))
            st.info(f"Found **{len(_ex)}** `<{st.session_state.dig4el_example_tag}>` examples.")
            with st.expander("Preview: first 3 examples"):
                for e in _ex[:3]:
                    st.code(ET.tostring(e, encoding="unicode"), language="xml")
            c1, c2 = st.columns(2)
            with c1:
                side_ui("Target sentence (language being documented)", "dig4el_cq_target_path",
                        "dig4el_cq_target_attr", "dig4el_target_lang", _ex)
            with c2:
                side_ui("Pivot sentence (prompt / translation)", "dig4el_cq_pivot_path",
                        "dig4el_cq_pivot_attr", "dig4el_pivot_lang", _ex)

        ready = bool(st.session_state.dig4el_example_tag
                     and st.session_state.dig4el_cq_pivot_path
                     and st.session_state.dig4el_cq_target_path)
        nav_buttons("dig4el_cq_step", len(CQ_STEPS), next_disabled=not ready, back=False)

    # CQ Step 1: Languages
    elif step == 1:
        st.markdown("### Languages")
        st.markdown("Give a human-readable name to each side of the pairs.")
        c1, c2 = st.columns(2)
        with c1:
            st.session_state.dig4el_pivot_label = st.text_input(
                "Pivot language name", value=st.session_state.dig4el_pivot_label
                or st.session_state.dig4el_pivot_lang, placeholder="e.g. English")
        with c2:
            st.session_state.dig4el_target_label = st.text_input(
                "Target language name", value=st.session_state.dig4el_target_label
                or st.session_state.dig4el_target_lang, placeholder="e.g. the documented language")
        n_both = sum(1 for ex in iter_cq_examples(root, st.session_state)
                     if all(cq_pair(ex, st.session_state)))
        st.info(f"**{n_both:,}** examples have both a pivot and a target sentence.")
        nav_buttons("dig4el_cq_step", len(CQ_STEPS))

    # CQ Step 2: Delimiters
    elif step == 2:
        st.markdown("### Delimiters")
        st.markdown(
            "DIG4EL uses these characters to tokenise sentences. "
            "Each character in the string becomes one delimiter entry."
        )
        st.session_state.dig4el_delimiters = st.text_input(
            "Delimiter characters",
            value=st.session_state.dig4el_delimiters,
            help="Default: space, period, comma, semicolon, colon, !, ?, …, apostrophe, ।",
        )
        st.caption("Preview: " + "  |  ".join(
            f"`{c}`" for c in st.session_state.dig4el_delimiters))
        nav_buttons("dig4el_cq_step", len(CQ_STEPS))

    # CQ Step 3: Metadata
    elif step == 3:
        st.markdown("### Metadata")
        st.markdown("These fields are written as-is into the top level of the JSON output.")
        c1, c2 = st.columns(2)
        with c1:
            st.session_state.dig4el_interviewer = st.text_input(
                "Interviewer", value=st.session_state.dig4el_interviewer,
                placeholder="Name")
            st.session_state.dig4el_owner_name = st.text_input(
                "Owner name", value=st.session_state.dig4el_owner_name,
                placeholder="Name")
            st.session_state.dig4el_owner_orcid = st.text_input(
                "Owner ORCID", value=st.session_state.dig4el_owner_orcid,
                placeholder="e.g. 0000-0000-0000-0000")
        with c2:
            st.session_state.dig4el_interviewee = st.text_input(
                "Interviewee", value=st.session_state.dig4el_interviewee,
                placeholder="Name")
            st.session_state.dig4el_location = st.text_input(
                "Location", value=st.session_state.dig4el_location,
                placeholder="e.g. village, region, country")
            st.session_state.dig4el_authorization = st.text_input(
                "Authorization", value=st.session_state.dig4el_authorization)
        nav_buttons("dig4el_cq_step", len(CQ_STEPS))

    # CQ Step 4: Convert
    elif step == 4:
        st.markdown("### Convert & Download")
        cfg = {k: st.session_state[k] for k in DEFAULTS if k != "dig4el_sp_output"}

        with st.expander("Configuration summary"):
            st.json({k: v for k, v in cfg.items()
                     if k not in ("dig4el_cq_output", "dig4el_sp_output")})

        st.markdown("#### Coverage check")
        render_coverage_report(pair_coverage(
            iter_cq_examples(root, cfg), lambda ex: cq_pair(ex, cfg),
            (f"Pivot sentence ({cfg['dig4el_pivot_label'] or cfg['dig4el_pivot_lang'] or 'pivot'})",
             f"Target sentence ({cfg['dig4el_target_label'] or cfg['dig4el_target_lang'] or 'target'})"),
        ), unit="examples")

        c1, c2 = st.columns([1, 5])
        with c1:
            if st.button("Back"):
                st.session_state.dig4el_cq_step -= 1
                st.rerun()
        with c2:
            if st.button("Run conversion", type="primary"):
                with st.spinner("Converting..."):
                    try:
                        result = run_cq_conversion(root, cfg)
                        st.session_state.dig4el_cq_output = json.dumps(
                            result, ensure_ascii=False, indent=None)
                        st.success(f"Done: **{len(result['data'])}** examples exported.")
                    except Exception as e:
                        st.error(f"{e}")
                        import traceback; st.code(traceback.format_exc())

        if st.session_state.dig4el_cq_output:
            tgt = st.session_state.dig4el_target_label.replace(" ", "_")
            pvt = st.session_state.dig4el_pivot_label.replace(" ", "_")
            st.download_button("Download JSON",
                st.session_state.dig4el_cq_output.encode("utf-8"),
                file_name=f"cq_{tgt}_from_{pvt}.json", mime="application/json")
            st.markdown("#### Preview (first 3 entries)")
            preview = json.loads(st.session_state.dig4el_cq_output)
            preview["data"] = dict(list(preview["data"].items())[:3])
            st.code(json.dumps(preview, ensure_ascii=False, indent=2), language="json")


# MODE B: Sentence Pairs
else:

    SP_STEPS = ["XML structure", "Convert"]
    wizard_progress(SP_STEPS, st.session_state.dig4el_sp_step)
    step = st.session_state.dig4el_sp_step

    # SP Step 0: XML structure
    if step == 0:
        st.markdown("### XML structure")
        st.markdown(
            "Configure where the converter should find translated example pairs in your XML. "
            "Each example produces one `{source, target, comments}` entry."
        )
        all_tags = sorted({el.tag for el in root.iter()})
        _opts = ["(choose)"] + all_tags
        _cur = st.session_state.dig4el_sp_wrapper_tag or "(choose)"
        _sel = st.selectbox("Example wrapper tag", _opts,
                            index=_opts.index(_cur) if _cur in _opts else 0,
                            help="Element wrapping each bilingual example.")
        st.session_state.dig4el_sp_wrapper_tag = "" if _sel == "(choose)" else _sel

        if st.session_state.dig4el_sp_wrapper_tag:
            _ex = list(iter_outermost(root, st.session_state.dig4el_sp_wrapper_tag))
            st.info(f"Found **{len(_ex)}** `<{st.session_state.dig4el_sp_wrapper_tag}>` examples.")
            with st.expander("Preview: first 3 examples"):
                for e in _ex[:3]:
                    st.code(ET.tostring(e, encoding="unicode"), language="xml")
            c1, c2 = st.columns(2)
            with c1:
                side_ui("Source sentence", "dig4el_sp_source_path",
                        "dig4el_sp_source_attr", "dig4el_sp_source_lang", _ex)
            with c2:
                side_ui("Target sentence", "dig4el_sp_target_path",
                        "dig4el_sp_target_attr", "dig4el_sp_target_lang", _ex)
            st.markdown("---")
            path_picker("Comment (optional, relative to the example)",
                        "dig4el_sp_comment_tag", _ex)

        ready = bool(st.session_state.dig4el_sp_wrapper_tag
                     and st.session_state.dig4el_sp_source_path
                     and st.session_state.dig4el_sp_target_path
                     and (st.session_state.dig4el_sp_source_path,
                          st.session_state.dig4el_sp_source_lang)
                     != (st.session_state.dig4el_sp_target_path,
                         st.session_state.dig4el_sp_target_lang))
        nav_buttons("dig4el_sp_step", 2, next_disabled=not ready, back=False)

    elif step == 1:
        st.markdown("### Convert & Download")
        cfg = {k: st.session_state[k] for k in DEFAULTS}

        with st.expander("Configuration summary"):
            st.json({k: v for k, v in cfg.items()
                     if k not in ("dig4el_cq_output", "dig4el_sp_output")})

        if cfg["dig4el_sp_wrapper_tag"]:
            st.markdown("#### Coverage check")
            render_coverage_report(pair_coverage(
                iter_outermost(root, cfg["dig4el_sp_wrapper_tag"]), lambda w: sp_pair(w, cfg),
                (f"Source sentence ({cfg['dig4el_sp_source_lang'] or 'source'})",
                 f"Target sentence ({cfg['dig4el_sp_target_lang'] or 'target'})"),
            ), unit="examples")

        c1, c2 = st.columns([1, 5])
        with c1:
            if st.button("Back"):
                st.session_state.dig4el_sp_step -= 1
                st.rerun()
        with c2:
            if st.button("Run conversion", type="primary"):
                with st.spinner("Converting..."):
                    try:
                        result = run_sp_conversion(root, cfg)
                        st.session_state.dig4el_sp_output = json.dumps(
                            result, ensure_ascii=False, indent=2)
                        st.success(f"Done: **{len(result)}** sentence pairs exported.")
                    except Exception as e:
                        st.error(f"{e}")
                        import traceback; st.code(traceback.format_exc())

        if st.session_state.dig4el_sp_output:
            st.download_button(
                "Download JSON",
                st.session_state.dig4el_sp_output.encode("utf-8"),
                file_name="sentence_pairs.json",
                mime="application/json",
            )
            st.markdown("#### Preview (first 3 pairs)")
            preview = json.loads(st.session_state.dig4el_sp_output)
            st.code(json.dumps(preview[:3], ensure_ascii=False, indent=2), language="json")

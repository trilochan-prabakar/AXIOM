"""Streamlit interface for document, RAG, answer history and maintenance workflows."""
from __future__ import annotations
import os
import tempfile
from pathlib import Path
import streamlit as st
from answerpatch.engine import AnswerPatch
from answerpatch.ingestion import read_document

st.set_page_config(page_title="AnswerPatch", page_icon="🧩", layout="wide")
st.title("AnswerPatch")
st.caption("Maintain source-grounded answers as their documents evolve.")
engine = AnswerPatch(os.getenv("ANSWERPATCH_DB", "answerpatch.db"))

with st.sidebar:
    st.header("Knowledge base")
    uploaded = st.file_uploader("Add or revise a source", type=["txt", "md", "pdf", "docx"])
    source_name = st.text_input("Source name", value=Path(uploaded.name).stem if uploaded else "")
    if uploaded and st.button("Ingest source", type="primary"):
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir) / ("upload" + Path(uploaded.name).suffix)
                temp_path.write_bytes(uploaded.getvalue())
                content = read_document(temp_path)
            version_id = engine.add_source(source_name.strip(), content)
            st.success(f"Stored source version (record {version_id}).")
        except Exception as exc:
            st.error(str(exc))

sources = engine.list_sources()
tab_ask, tab_sources, tab_history, tab_maintain = st.tabs(["Ask", "Sources", "Answer history", "Maintenance"])
with tab_ask:
    st.subheader("Ask your knowledge base")
    if not sources:
        st.info("Upload a document to get started.")
    else:
        selected = st.selectbox("Source", [item["name"] for item in sources], key="ask_source")
        question = st.text_input("Question", placeholder="What does the policy say about...")
        if st.button("Generate answer", disabled=not question.strip()):
            result = engine.answer_question(question, selected)
            if result["answer"] is None:
                st.warning("No relevant evidence was retrieved. No answer was generated.")
            else:
                st.markdown(result["answer"])
                st.caption(f"Answer ID: {result['answer_id']} · {result['status']}")
                with st.expander("Evidence used"):
                    for item in result["evidence"]:
                        st.markdown(f"**{item['source_name']} · v{item['version_number']}**")
                        st.write(item["content"]); st.caption(f"Retrieval score: {item['score']}")
with tab_sources:
    st.subheader("Registered sources and versions")
    st.dataframe(sources, use_container_width=True, hide_index=True)
    st.caption("Source versions are immutable. Uploading changed content creates a new version.")
    if sources:
        inspected = st.selectbox("Inspect source history", [item["name"] for item in sources], key="source_history")
        history = engine.source_versions(inspected)
        st.dataframe(
            [{k: row[k] for k in ("version_number", "content_hash", "created_at", "chunks")} for row in history],
            use_container_width=True, hide_index=True,
        )
        with st.expander("View historical source text"):
            version_number = st.selectbox("Version", [row["version_number"] for row in history])
            selected_version = next(row for row in history if row["version_number"] == version_number)
            st.text(selected_version["content"])
with tab_history:
    st.subheader("Previously generated answers")
    answer_id = st.number_input("Answer ID", min_value=1, step=1, value=1, key="history_id")
    if st.button("Load answer"):
        try:
            result = engine.show_answer(int(answer_id))
            st.markdown(f"**Question:** {result['question']}")
            st.markdown(result["answer"]); st.caption(f"Current answer version {result['version']}")
            st.dataframe(result["claims"], use_container_width=True, hide_index=True)
            versions = engine.answer_versions(int(answer_id))
            st.markdown("**Immutable answer versions**")
            selected_version = st.selectbox(
                "Inspect version", [row["version_number"] for row in versions], key="answer_version_select"
            )
            selected = next(row for row in versions if row["version_number"] == selected_version)
            st.markdown(selected["answer_text"])
            st.caption(f"Created: {selected['created_at']}")
        except ValueError as exc:
            st.error(str(exc))
with tab_maintain:
    st.subheader("Revalidate after a source changes")
    answer_id = st.number_input("Answer ID to maintain", min_value=1, step=1, value=1, key="maintain_id")
    if st.button("Run maintenance"):
        try:
            st.json(engine.maintain(int(answer_id)))
        except ValueError as exc:
            st.error(str(exc))
    st.caption("V1 uses a conservative lexical validator. Ambiguous claims are flagged for review, never silently rewritten.")
    st.divider()
    st.markdown("**Approve a claim repair**")
    repair_answer_id = st.number_input("Answer ID for repair", min_value=1, step=1, value=1, key="repair_answer")
    repair_ordinal = st.number_input("Claim ordinal (zero-based)", min_value=0, step=1, value=0)
    repair_source = st.text_input("Current source name", key="repair_source")
    replacement = st.text_area("Replacement sentence (must match the latest source exactly)")
    if st.button("Validate and commit repair", disabled=not (repair_source.strip() and replacement.strip())):
        try:
            result = engine.approve_repair(
                int(repair_answer_id), int(repair_ordinal), replacement, repair_source.strip()
            )
            st.success("New answer version committed.")
            st.json(result)
        except ValueError as exc:
            st.error(str(exc))

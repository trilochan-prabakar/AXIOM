"""Authenticated multi-workspace Streamlit interface for AnswerPatch V3."""
from __future__ import annotations

import os
import time

import streamlit as st

from answerpatch.v3_client import APIError, AnswerPatchV3Client


def _client() -> AnswerPatchV3Client:
    return AnswerPatchV3Client(
        st.session_state.get(
            "v3_api_url", os.getenv("ANSWERPATCH_V3_API_URL", "http://127.0.0.1:8000")
        ),
        st.session_state.get("v3_token"),
    )


def _call(method: str, path: str, payload: dict | None = None):
    return _client().request(method, path, payload)


def main() -> None:
    st.set_page_config(page_title="AnswerPatch V3", page_icon="🧩", layout="wide")
    st.title("AnswerPatch V3")
    st.caption("Authenticated, workspace-isolated source-grounded answer maintenance.")

    with st.sidebar:
        st.subheader("Connection")
        api_url = st.text_input(
            "V3 API URL",
            value=os.getenv("ANSWERPATCH_V3_API_URL", "http://127.0.0.1:8000"),
            key="v3_api_url",
        )
        st.caption(f"Connected target: {api_url}")
        if st.session_state.get("v3_token"):
            st.success("Authenticated")
            if st.button("Sign out", use_container_width=True):
                try:
                    _call("POST", "/v3/auth/logout")
                except APIError:
                    pass
                st.session_state.pop("v3_token", None)
                st.session_state.pop("v3_workspace_id", None)
                st.rerun()
        if st.session_state.get("v3_token"):
            with st.expander("Create another workspace"):
                with st.form("v3_sidebar_create_workspace"):
                    new_workspace_name = st.text_input("New workspace name")
                    create_workspace = st.form_submit_button("Create workspace")
                if create_workspace:
                    try:
                        _call("POST", "/v3/workspaces", {"name": new_workspace_name})
                        st.success("Workspace created.")
                        st.rerun()
                    except APIError as exc:
                        st.error(str(exc))

    if not st.session_state.get("v3_token"):
        login_tab, accept_tab, bootstrap_tab = st.tabs(["Sign in", "Accept invitation", "First-time setup"])
        with login_tab:
            with st.form("v3_login"):
                email = st.text_input("Email address")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign in", type="primary")
            if submitted:
                try:
                    result = AnswerPatchV3Client(api_url).login(email.strip(), password)
                    st.session_state["v3_token"] = result["access_token"]
                    st.success("Signed in.")
                    st.rerun()
                except (APIError, KeyError) as exc:
                    st.error(str(exc))
        with accept_tab:
            with st.form("v3_accept_invitation"):
                invite_email = st.text_input("Invited email address")
                invitation_token = st.text_input("One-time invitation token", type="password")
                invite_password = st.text_input("Account password (12+ characters)", type="password")
                accept_invite = st.form_submit_button("Accept invitation")
            if accept_invite:
                try:
                    client = AnswerPatchV3Client(api_url)
                    result = client.accept_invitation(invite_email.strip(), invitation_token.strip(), invite_password)
                    st.session_state["v3_token"] = result["access_token"]
                    st.success(f"Joined {result['workspace']['name']}.")
                    st.rerun()
                except (APIError, KeyError) as exc:
                    st.error(str(exc))
        with bootstrap_tab:
            st.warning("Bootstrap works only once and requires the operator token configured on the API.")
            with st.form("v3_bootstrap"):
                bootstrap_email = st.text_input("Owner email")
                bootstrap_password = st.text_input("Owner password (12+ characters)", type="password")
                workspace_name = st.text_input("Initial workspace", value="My workspace")
                bootstrap_secret = st.text_input("Operator bootstrap token", type="password")
                create_owner = st.form_submit_button("Create owner and workspace")
            if create_owner:
                try:
                    client = AnswerPatchV3Client(api_url)
                    result = client.bootstrap(
                        bootstrap_email.strip(), bootstrap_password, workspace_name.strip(), bootstrap_secret
                    )
                    st.session_state["v3_token"] = result["access_token"]
                    st.success("Workspace created and signed in.")
                    st.rerun()
                except APIError as exc:
                    st.error(str(exc))
        return

    try:
        me = _call("GET", "/v3/me")
        workspaces = _call("GET", "/v3/workspaces")
    except APIError as exc:
        st.error(str(exc))
        if st.button("Clear expired session"):
            st.session_state.pop("v3_token", None)
            st.rerun()
        return

    st.caption(f"Signed in as {me['email']}")
    if not workspaces:
        st.info("You do not belong to a workspace yet. Create one below.")
        with st.form("v3_create_workspace"):
            name = st.text_input("Workspace name")
            create = st.form_submit_button("Create workspace")
        if create:
            try:
                _call("POST", "/v3/workspaces", {"name": name})
                st.rerun()
            except APIError as exc:
                st.error(str(exc))
        return

    labels = {f"{item['name']} · {item['role']} (#{item['id']})": item for item in workspaces}
    current_label = next(
        (label for label, item in labels.items() if item["id"] == st.session_state.get("v3_workspace_id")),
        next(iter(labels)),
    )
    selected_label = st.selectbox("Active workspace", list(labels), index=list(labels).index(current_label))
    workspace = labels[selected_label]
    workspace_id = int(workspace["id"])
    st.session_state["v3_workspace_id"] = workspace_id
    root = f"/v3/workspaces/{workspace_id}"

    ask_tab, documents_tab, answers_tab, audit_tab, members_tab = st.tabs(
        ["Ask", "Documents", "Answers & maintenance", "Audit", "Workspace"]
    )

    with ask_tab:
        st.subheader("Ask your current knowledge base")
        with st.form("v3_ask"):
            question = st.text_area("Question", placeholder="Ask a question grounded in the uploaded sources.")
            limit = st.slider("Evidence limit", min_value=1, max_value=20, value=5)
            ask = st.form_submit_button("Generate answer", type="primary", disabled=workspace["role"] not in {"owner", "admin", "editor", "member"})
        if ask:
            try:
                result = _call("POST", f"{root}/answers", {"question": question, "limit": limit})
                if result["status"] == "NO_RELEVANT_EVIDENCE":
                    st.warning("No relevant evidence was found. No answer was generated.")
                else:
                    st.success(f"Answer #{result['answer_id']} · {result['generation_mode']} generation")
                    st.markdown(result["answer"])
                    st.dataframe(result.get("claims", []), use_container_width=True, hide_index=True)
                    with st.expander("Evidence used"):
                        for evidence in result.get("evidence", []):
                            st.markdown(f"**{evidence['source_name']} · v{evidence['source_version']} · score {evidence['score']:.3f}**")
                            st.write(evidence["content"])
            except APIError as exc:
                st.error(str(exc))

    with documents_tab:
        st.subheader("Workspace documents")
        if workspace["role"] in {"owner", "admin", "editor", "member"}:
            with st.form("v3_upload"):
                uploaded = st.file_uploader("Upload TXT, Markdown, PDF or DOCX", type=["txt", "md", "pdf", "docx"])
                upload = st.form_submit_button("Ingest document", disabled=uploaded is None)
            if upload and uploaded is not None:
                try:
                    result = _client().upload(workspace_id, uploaded.name, uploaded.getvalue())
                    st.session_state["v3_last_ingest_job_id"] = result["job_id"]
                    st.session_state["v3_last_ingest_workspace_id"] = workspace_id
                    st.success(f"Upload queued as job #{result['job_id']}. Extraction will run in the background.")
                    st.rerun()
                except APIError as exc:
                    st.error(str(exc))
        if st.session_state.get("v3_last_ingest_workspace_id") == workspace_id:
            ingest_job_id = st.session_state.get("v3_last_ingest_job_id")
            if ingest_job_id:
                st.caption(f"Latest ingestion job: #{ingest_job_id}")
                if st.button("Refresh ingestion status", key=f"refresh_ingest_{ingest_job_id}"):
                    try:
                        st.session_state["v3_ingest_job_detail"] = _call("GET", f"{root}/jobs/{ingest_job_id}")
                    except APIError as exc:
                        st.error(str(exc))
                if st.session_state.get("v3_ingest_job_detail"):
                    st.json(st.session_state["v3_ingest_job_detail"])
        try:
            documents = _call("GET", f"{root}/documents")
            st.dataframe(documents, use_container_width=True, hide_index=True)
            if documents:
                selected_doc = st.selectbox("Inspect document versions", documents, format_func=lambda d: f"{d['name']} · latest v{d['latest_version']}")
                versions = _call("GET", f"{root}/documents/{selected_doc['id']}/versions")
                st.dataframe(versions, use_container_width=True, hide_index=True)
                with st.expander("Inspect extracted evidence"):
                    evidence = _call("GET", f"{root}/documents/{selected_doc['id']}/evidence")
                    st.dataframe(evidence, use_container_width=True, hide_index=True)
        except APIError as exc:
            st.error(str(exc))

    with answers_tab:
        st.subheader("Answer history and maintenance")
        try:
            answers = _call("GET", f"{root}/answers")
            st.dataframe(answers, use_container_width=True, hide_index=True)
            if answers:
                selected_answer = st.selectbox(
                    "Open answer", answers,
                    format_func=lambda a: f"#{a['id']} · {a['question'][:100]}",
                )
                answer_id = int(selected_answer["id"])
                detail = _call("GET", f"{root}/answers/{answer_id}")
                st.markdown(f"**Question:** {detail['question']}")
                st.markdown(detail["answer"])
                st.caption(f"Current immutable version: {detail['version']}")
                st.markdown("**Atomic claims and validation status**")
                st.dataframe(
                    [{"ordinal": i, **claim} for i, claim in enumerate(detail["claims"])],
                    use_container_width=True, hide_index=True,
                )
                versions = _call("GET", f"{root}/answers/{answer_id}/versions")
                with st.expander("Immutable answer versions"):
                    st.dataframe(
                        [{"version": v["version_number"], "created_at": v["created_at"], "text": v["answer_text"]}
                         for v in versions],
                        use_container_width=True, hide_index=True,
                    )
                with st.expander("Revalidation jobs"):
                    if workspace["role"] in {"owner", "admin", "editor", "member"}:
                        if st.button("Queue selective revalidation", key=f"revalidate_{answer_id}"):
                            try:
                                key = f"ui-{answer_id}-{time.time_ns()}"
                                job = _call("POST", f"{root}/answers/{answer_id}/revalidate", {"idempotency_key": key})
                                st.success(f"Job #{job['job_id']} queued ({job['status']}).")
                                st.session_state["v3_last_job_id"] = job["job_id"]
                            except APIError as exc:
                                st.error(str(exc))
                    job_id = st.session_state.get("v3_last_job_id")
                    if job_id:
                        if st.button("Refresh latest job status"):
                            try:
                                st.session_state["v3_job_detail"] = _call("GET", f"{root}/jobs/{job_id}")
                            except APIError as exc:
                                st.error(str(exc))
                        if st.session_state.get("v3_job_detail"):
                            st.json(st.session_state["v3_job_detail"])
                with st.expander("Evidence provenance"):
                    for ordinal, claim in enumerate(detail["claims"]):
                        with st.expander(f"Claim {ordinal}: {claim['status']}"):
                            try:
                                evidence = _call("GET", f"{root}/answers/{answer_id}/claims/{ordinal}/evidence")
                                st.dataframe(evidence, use_container_width=True, hide_index=True)
                            except APIError as exc:
                                st.error(str(exc))
                if workspace["role"] in {"owner", "admin", "editor"}:
                    unresolved = [
                        {"ordinal": i, "text": claim["text"]}
                        for i, claim in enumerate(detail["claims"]) if claim["status"] == "UNRESOLVED"
                    ]
                    if unresolved:
                        with st.expander("Human-approved claim repair"):
                            with st.form(f"v3_repair_{answer_id}"):
                                chosen = st.selectbox("Unresolved claim", unresolved, format_func=lambda c: f"{c['ordinal']}: {c['text']}")
                                docs = _call("GET", f"{root}/documents")
                                source_doc = st.selectbox("Latest source document", docs, format_func=lambda d: d["name"]) if docs else None
                                replacement = st.text_area("Replacement text (must be present in the latest source version)")
                                commit_repair = st.form_submit_button("Validate and commit repair", disabled=source_doc is None or not replacement.strip())
                            if commit_repair:
                                try:
                                    result = _call("POST", f"{root}/answers/{answer_id}/repair", {
                                        "claim_ordinal": chosen["ordinal"],
                                        "document_id": source_doc["id"],
                                        "replacement_text": replacement,
                                    })
                                    st.success(f"Repair committed as answer version {result['answer_version']}.")
                                    st.rerun()
                                except APIError as exc:
                                    st.error(str(exc))
        except APIError as exc:
            st.error(str(exc))

    with audit_tab:
        st.subheader("Tamper-evident audit")
        if st.button("Verify workspace audit chain"):
            try:
                st.json(_call("GET", f"{root}/audit/verify"))
            except APIError as exc:
                st.error(str(exc))
        if st.button("Load audit events"):
            try:
                st.dataframe(_call("GET", f"{root}/audit/events"), use_container_width=True, hide_index=True)
            except APIError as exc:
                st.error(str(exc))
        if workspace["role"] in {"owner", "admin"}:
            external_ref = st.text_input("External checkpoint reference (optional)")
            if st.button("Create signed audit checkpoint"):
                try:
                    st.json(_call("POST", f"{root}/audit/checkpoints", {"external_reference": external_ref or None}))
                except APIError as exc:
                    st.error(str(exc))

    with members_tab:
        st.subheader(f"{workspace['name']} · {workspace['role']}")
        if workspace["role"] in {"owner", "admin"}:
            try:
                members = _call("GET", f"{root}/members")
                st.dataframe(members, use_container_width=True, hide_index=True)
                with st.form("v3_invite"):
                    invite_email = st.text_input("Invite email")
                    allowed_roles = ["viewer", "member", "editor", "admin"] if workspace["role"] == "owner" else ["viewer", "member", "editor"]
                    invite_role = st.selectbox("Role", allowed_roles)
                    invite = st.form_submit_button("Create invitation")
                if invite:
                    result = _call("POST", f"{root}/invitations", {"email": invite_email, "role": invite_role})
                    st.success("Invitation created. Share this one-time token through a secure channel.")
                    st.code(result["invitation_token"])
            except APIError as exc:
                st.error(str(exc))


if __name__ == "__main__":
    main()

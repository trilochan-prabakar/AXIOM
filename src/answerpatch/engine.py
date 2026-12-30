"""Deterministic AnswerPatch baseline workflow."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path

from .storage import connect, initialize
from .retrieval import rank_chunks
from .text import normalize, overlap_score, split_sentences
from .llm import configured as llm_configured, generate_grounded_answer


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class AnswerPatch:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        initialize(self.db_path)

    def _db(self) -> sqlite3.Connection:
        return connect(self.db_path)

    def add_source(self, name: str, content: str) -> int:
        name = name.strip()
        if not name:
            raise ValueError("Source name cannot be empty")
        if not content.strip():
            raise ValueError("Source content cannot be empty")
        with self._db() as db:
            row = db.execute("SELECT id FROM documents WHERE name=?", (name,)).fetchone()
            if row is None:
                cur = db.execute("INSERT INTO documents(name) VALUES (?)", (name,))
                doc_id = cur.lastrowid
            else:
                doc_id = row["id"]
            current = db.execute("SELECT id, content_hash, version_number FROM document_versions WHERE document_id=? ORDER BY version_number DESC LIMIT 1", (doc_id,)).fetchone()
            content_hash = digest(content)
            if current and current["content_hash"] == content_hash:
                return current["id"]
            version = (current["version_number"] + 1) if current else 1
            cur = db.execute("INSERT INTO document_versions(document_id,version_number,content_hash,content) VALUES (?,?,?,?)", (doc_id, version, content_hash, content))
            version_id = cur.lastrowid
            chunks = split_sentences(content) or [content.strip()]
            for idx, chunk in enumerate(chunks):
                db.execute("INSERT INTO evidence_chunks(document_version_id,chunk_index,content,content_hash) VALUES (?,?,?,?)", (version_id, idx, chunk, digest(chunk)))
            return version_id

    def create_answer(
        self, question: str, answer_text: str, source_name: str,
        retrieved_evidence: list[dict] | None = None,
    ) -> int:
        claims = split_sentences(answer_text)
        if not claims:
            raise ValueError("Answer text cannot be empty")
        with self._db() as db:
            doc = db.execute("SELECT id FROM documents WHERE name=?", (source_name,)).fetchone()
            if not doc:
                raise ValueError(f"Unknown source: {source_name}")
            version = db.execute("SELECT id FROM document_versions WHERE document_id=? ORDER BY version_number DESC LIMIT 1", (doc["id"],)).fetchone()
            chunks = db.execute("SELECT * FROM evidence_chunks WHERE document_version_id=?", (version["id"],)).fetchall()
            answer_id = db.execute("INSERT INTO answers(question) VALUES (?)", (question,)).lastrowid
            av_id = db.execute("INSERT INTO answer_versions(answer_id,version_number,answer_text) VALUES (?,?,?)", (answer_id, 1, answer_text)).lastrowid
            db.execute("UPDATE answers SET current_version_id=? WHERE id=?", (av_id, answer_id))
            for idx, claim_text in enumerate(claims):
                claim_id = db.execute("INSERT INTO claims DEFAULT VALUES").lastrowid
                occ_id = db.execute("INSERT INTO claim_occurrences(claim_id,answer_version_id,claim_text,ordinal) VALUES (?,?,?,?)", (claim_id, av_id, claim_text, idx)).lastrowid
                cited = re.search(r"\[E(\d+)\]", claim_text)
                chosen = None
                if cited and retrieved_evidence:
                    evidence_index = int(cited.group(1)) - 1
                    if 0 <= evidence_index < len(retrieved_evidence):
                        candidate = retrieved_evidence[evidence_index]
                        if candidate.get("source_name") == source_name and candidate.get("document_version_id") == version["id"]:
                            chosen = next((chunk for chunk in chunks if chunk["id"] == candidate.get("id")), None)
                if chosen is None:
                    ranked = sorted(chunks, key=lambda c: overlap_score(claim_text, c["content"]), reverse=True)
                    if ranked and overlap_score(claim_text, ranked[0]["content"]) > 0:
                        chosen = ranked[0]
                if chosen is not None:
                    db.execute(
                        "INSERT INTO evidence_snapshots(occurrence_id,evidence_chunk_id,captured_text,captured_hash) "
                        "VALUES (?,?,?,?)",
                        (occ_id, chosen["id"], chosen["content"], chosen["content_hash"]),
                    )
            db.execute("INSERT INTO maintenance_events(answer_id,event_type,payload) VALUES (?,?,?)", (answer_id, "ANSWER_CREATED", json.dumps({"source": source_name, "claims": len(claims)})))
            return answer_id

    def retrieve(self, question: str, source_name: str | None = None, limit: int = 5) -> list[dict]:
        """Retrieve ranked chunks from the latest version of indexed sources."""
        with self._db() as db:
            params = []
            where = ""
            if source_name is not None:
                where = "WHERE d.name = ?"
                params.append(source_name)
            rows = db.execute(
                "SELECT ec.id, ec.content, ec.chunk_index, d.name AS source_name, "
                "dv.version_number, dv.id AS document_version_id "
                "FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id "
                "JOIN documents d ON d.id=dv.document_id " + where +
                " AND dv.version_number=(SELECT MAX(v2.version_number) FROM document_versions v2 "
                "WHERE v2.document_id=d.id)" if where else
                "SELECT ec.id, ec.content, ec.chunk_index, d.name AS source_name, "
                "dv.version_number, dv.id AS document_version_id "
                "FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id "
                "JOIN documents d ON d.id=dv.document_id WHERE dv.version_number=(SELECT MAX(v2.version_number) "
                "FROM document_versions v2 WHERE v2.document_id=d.id)",
                params,
            ).fetchall()
            chunks = [dict(row) for row in rows]
        return rank_chunks(question, chunks, limit)

    def answer_question(self, question: str, source_name: str, limit: int = 3) -> dict:
        """Create an extractive, source-grounded answer from one selected source."""
        retrieved = self.retrieve(question, source_name=source_name, limit=limit)
        if not retrieved:
            return {"question": question, "answer": None, "answer_id": None,
                    "status": "NO_RELEVANT_EVIDENCE", "evidence": []}
        if llm_configured():
            answer_text = generate_grounded_answer(question, retrieved)
            status = "ANSWERED_WITH_CONFIGURED_LLM"
        else:
            answer_text = " ".join(item["content"] for item in retrieved)
            status = "ANSWERED_EXTRACTIVELY"
        answer_id = self.create_answer(question, answer_text, source_name, retrieved_evidence=retrieved)
        return {"question": question, "answer": answer_text, "answer_id": answer_id,
                "status": status, "evidence": retrieved}

    def revise_source(self, name: str, content: str) -> dict:
        with self._db() as db:
            doc = db.execute("SELECT id FROM documents WHERE name=?", (name,)).fetchone()
            if not doc:
                raise ValueError(f"Unknown source: {name}")
            previous = db.execute("SELECT id,content_hash,version_number FROM document_versions WHERE document_id=? ORDER BY version_number DESC LIMIT 1", (doc["id"],)).fetchone()
            old_chunks = db.execute("SELECT content_hash,content FROM evidence_chunks WHERE document_version_id=?", (previous["id"],)).fetchall()
            old_ids = {r["content_hash"] for r in old_chunks}
            new_hash = digest(content)
            if previous["content_hash"] == new_hash:
                return {"version_id": previous["id"], "changed": False, "added": 0, "removed": 0}
            new_version = previous["version_number"] + 1
        version_id = self.add_source(name, content)
        with self._db() as db:
            new_chunks = db.execute("SELECT content_hash,content FROM evidence_chunks WHERE document_version_id=?", (version_id,)).fetchall()
            new_ids = {r["content_hash"] for r in new_chunks}
            added, removed = new_ids - old_ids, old_ids - new_ids
            return {"version_id": version_id, "version_number": new_version, "changed": True, "added": len(added), "removed": len(removed), "added_hashes": sorted(added), "removed_hashes": sorted(removed)}

    def maintain(self, answer_id: int) -> dict:
        with self._db() as db:
            answer = db.execute("SELECT * FROM answers WHERE id=?", (answer_id,)).fetchone()
            if not answer:
                raise ValueError(f"Unknown answer id: {answer_id}")
            current_av = db.execute("SELECT * FROM answer_versions WHERE id=?", (answer["current_version_id"],)).fetchone()
            occurrences = db.execute("SELECT co.*, es.id AS snapshot_id, es.evidence_chunk_id, es.captured_hash, es.captured_text, ev.document_version_id, dv.document_id FROM claim_occurrences co LEFT JOIN evidence_snapshots es ON es.occurrence_id=co.id LEFT JOIN evidence_chunks ev ON ev.id=es.evidence_chunk_id LEFT JOIN document_versions dv ON dv.id=ev.document_version_id WHERE co.answer_version_id=? ORDER BY co.ordinal", (current_av["id"],)).fetchall()
            decisions=[]
            replacements={}
            for occ in occurrences:
                if not occ["snapshot_id"]:
                    decisions.append({"claim":occ["claim_text"],"status":"UNRESOLVED","reason":"No evidence snapshot was recorded"})
                    continue
                latest = db.execute("SELECT id FROM document_versions WHERE document_id=? ORDER BY version_number DESC LIMIT 1", (occ["document_id"],)).fetchone()
                if latest["id"] == occ["document_version_id"]:
                    decisions.append({"claim":occ["claim_text"],"status":"UNCHANGED","reason":"Supporting source version is current","source_version_id":latest["id"]})
                    continue
                latest_chunks=db.execute("SELECT content FROM evidence_chunks WHERE document_version_id=?",(latest["id"],)).fetchall()
                best=max((overlap_score(occ["claim_text"],c["content"]) for c in latest_chunks),default=0.0)
                exact=any(normalize(occ["claim_text"]) == normalize(c["content"]) for c in latest_chunks)
                if exact or best >= 0.9:
                    decisions.append({"claim":occ["claim_text"],"status":"REVALIDATED_SUPPORTED","reason":"Current source retains a close lexical match","score":round(best,3),"source_version_id":latest["id"]})
                else:
                    decisions.append({"claim":occ["claim_text"],"status":"UNRESOLVED","reason":"Previous evidence changed or disappeared; baseline cannot safely infer a replacement","score":round(best,3),"source_version_id":latest["id"]})
            changed = any(d["status"] == "UNRESOLVED" for d in decisions)
            payload={"decisions":decisions,"selective":True,"method":"deterministic_lexical_baseline"}
            serialized = json.dumps(payload, sort_keys=True)
            previous = db.execute(
                "SELECT payload FROM maintenance_events WHERE answer_id=? AND event_type=? "
                "ORDER BY id DESC LIMIT 1", (answer_id, "REVALIDATION_COMPLETED")
            ).fetchone()
            if previous is None or previous["payload"] != serialized:
                db.execute(
                    "INSERT INTO maintenance_events(answer_id,event_type,payload) VALUES (?,?,?)",
                    (answer_id, "REVALIDATION_COMPLETED", serialized),
                )
            # Repeating maintenance against the same source versions is idempotent.
            return {"answer_id":answer_id,"answer_version":current_av["version_number"],"decisions":decisions,"new_answer_version":None,"status":"REVIEW_REQUIRED" if changed else "REVALIDATED","event_recorded":previous is None or previous["payload"] != serialized}

    def approve_repair(
        self, answer_id: int, claim_ordinal: int, replacement_text: str, source_name: str
    ) -> dict:
        """Commit a user-approved replacement only when it exactly matches current source evidence."""
        replacement_text = replacement_text.strip()
        if not replacement_text or len(split_sentences(replacement_text)) != 1:
            raise ValueError("A repair must be exactly one non-empty sentence")
        with self._db() as db:
            answer = db.execute("SELECT * FROM answers WHERE id=?", (answer_id,)).fetchone()
            if answer is None:
                raise ValueError(f"Unknown answer id: {answer_id}")
            current = db.execute(
                "SELECT * FROM answer_versions WHERE id=?", (answer["current_version_id"],)
            ).fetchone()
            occurrences = db.execute(
                "SELECT * FROM claim_occurrences WHERE answer_version_id=? ORDER BY ordinal",
                (current["id"],),
            ).fetchall()
            target = next((row for row in occurrences if row["ordinal"] == claim_ordinal), None)
            if target is None:
                raise ValueError(f"Unknown claim ordinal: {claim_ordinal}")
            document = db.execute("SELECT id FROM documents WHERE name=?", (source_name,)).fetchone()
            if document is None:
                raise ValueError(f"Unknown source: {source_name}")
            latest = db.execute(
                "SELECT id, version_number FROM document_versions WHERE document_id=? "
                "ORDER BY version_number DESC LIMIT 1", (document["id"],)
            ).fetchone()
            review = db.execute(
                "SELECT payload FROM maintenance_events WHERE answer_id=? AND event_type=? "
                "ORDER BY id DESC LIMIT 1", (answer_id, "REVALIDATION_COMPLETED")
            ).fetchone()
            if review is None:
                raise ValueError("Run maintenance and review the claim before approving a repair")
            review_payload = json.loads(review["payload"])
            reviewed = review_payload.get("decisions", [])
            if claim_ordinal >= len(reviewed):
                raise ValueError("The selected claim was not included in the latest maintenance review")
            decision = reviewed[claim_ordinal]
            if decision.get("status") != "UNRESOLVED" or decision.get("source_version_id") != latest["id"]:
                raise ValueError("Repair rejected: claim is not unresolved against the current source version")
            evidence = db.execute(
                "SELECT * FROM evidence_chunks WHERE document_version_id=? ORDER BY chunk_index",
                (latest["id"],),
            ).fetchall()
            matched = next(
                (row for row in evidence if normalize(row["content"]) == normalize(replacement_text)),
                None,
            )
            if matched is None:
                raise ValueError("Repair rejected: replacement must exactly match a sentence in the latest source")
            canonical_replacement = matched["content"]
            cursor = 0
            target_span = None
            for occurrence in occurrences:
                start = current["answer_text"].find(occurrence["claim_text"], cursor)
                if start < 0:
                    raise ValueError("Stored claim text could not be located in its answer version")
                end = start + len(occurrence["claim_text"])
                if occurrence["id"] == target["id"]:
                    target_span = (start, end)
                    break
                cursor = end
            if target_span is None:
                raise ValueError("Target claim could not be located in its answer version")
            start, end = target_span
            new_text = current["answer_text"][:start] + canonical_replacement + current["answer_text"][end:]
            if new_text == current["answer_text"]:
                raise ValueError("Repair did not change the answer")
            next_number = current["version_number"] + 1
            new_version_id = db.execute(
                "INSERT INTO answer_versions(answer_id,version_number,answer_text,parent_version_id) "
                "VALUES (?,?,?,?)",
                (answer_id, next_number, new_text, current["id"]),
            ).lastrowid
            for occurrence in occurrences:
                is_target = occurrence["id"] == target["id"]
                claim_id = (
                    db.execute("INSERT INTO claims DEFAULT VALUES").lastrowid
                    if is_target else occurrence["claim_id"]
                )
                claim_text = canonical_replacement if is_target else occurrence["claim_text"]
                status = "REPAIRED" if is_target else occurrence["status"]
                new_occurrence_id = db.execute(
                    "INSERT INTO claim_occurrences(claim_id,answer_version_id,claim_text,ordinal,status) "
                    "VALUES (?,?,?,?,?)",
                    (claim_id, new_version_id, claim_text, occurrence["ordinal"], status),
                ).lastrowid
                if is_target:
                    db.execute(
                        "INSERT INTO evidence_snapshots(occurrence_id,evidence_chunk_id,captured_text,captured_hash) "
                        "VALUES (?,?,?,?)",
                        (new_occurrence_id, matched["id"], matched["content"], matched["content_hash"]),
                    )
                else:
                    snapshots = db.execute(
                        "SELECT evidence_chunk_id,captured_text,captured_hash FROM evidence_snapshots "
                        "WHERE occurrence_id=?", (occurrence["id"],)
                    ).fetchall()
                    for snapshot in snapshots:
                        db.execute(
                            "INSERT INTO evidence_snapshots(occurrence_id,evidence_chunk_id,captured_text,captured_hash) "
                            "VALUES (?,?,?,?)",
                            (new_occurrence_id, snapshot["evidence_chunk_id"],
                             snapshot["captured_text"], snapshot["captured_hash"]),
                        )
            db.execute("UPDATE answers SET current_version_id=? WHERE id=?", (new_version_id, answer_id))
            event = {
                "claim_ordinal": claim_ordinal,
                "previous_claim": target["claim_text"],
                "replacement_claim": canonical_replacement,
                "source": source_name,
                "source_version": latest["version_number"],
                "evidence_chunk_id": matched["id"],
                "answer_version": next_number,
                "approval": "user",
            }
            db.execute(
                "INSERT INTO maintenance_events(answer_id,event_type,payload) VALUES (?,?,?)",
                (answer_id, "CLAIM_REPAIR_APPROVED", json.dumps(event, sort_keys=True)),
            )
            return {
                "answer_id": answer_id,
                "answer_version": next_number,
                "answer": new_text,
                "repaired_claim": canonical_replacement,
                "evidence_chunk_id": matched["id"],
                "status": "REPAIR_COMMITTED",
            }

    def show_answer(self, answer_id: int) -> dict:
        with self._db() as db:
            answer=db.execute("SELECT * FROM answers WHERE id=?",(answer_id,)).fetchone()
            if not answer:
                raise ValueError(f"Unknown answer id: {answer_id}")
            version=db.execute("SELECT * FROM answer_versions WHERE id=?",(answer["current_version_id"],)).fetchone()
            claims=db.execute("SELECT claim_text,status FROM claim_occurrences WHERE answer_version_id=? ORDER BY ordinal",(version["id"],)).fetchall()
            return {"answer_id":answer_id,"question":answer["question"],"version":version["version_number"],"answer":version["answer_text"],"claims":[dict(c) for c in claims]}

    def list_sources(self) -> list[dict]:
        """Return each source and its latest immutable version."""
        with self._db() as db:
            rows = db.execute(
                "SELECT d.name, dv.version_number, dv.content_hash, dv.created_at, "
                "(SELECT COUNT(*) FROM evidence_chunks ec WHERE ec.document_version_id=dv.id) AS chunks "
                "FROM documents d JOIN document_versions dv ON dv.document_id=d.id "
                "WHERE dv.version_number=(SELECT MAX(v2.version_number) FROM document_versions v2 "
                "WHERE v2.document_id=d.id) ORDER BY d.name"
            ).fetchall()
            return [dict(row) for row in rows]

    def source_versions(self, source_name: str) -> list[dict]:
        """Return immutable version metadata for a registered source."""
        with self._db() as db:
            rows = db.execute(
                "SELECT dv.id, d.name, dv.version_number, dv.content_hash, dv.created_at, "
                "dv.content, (SELECT COUNT(*) FROM evidence_chunks ec "
                "WHERE ec.document_version_id=dv.id) AS chunks "
                "FROM document_versions dv JOIN documents d ON d.id=dv.document_id "
                "WHERE d.name=? ORDER BY dv.version_number", (source_name,)
            ).fetchall()
            if not rows:
                raise ValueError(f"Unknown source: {source_name}")
            return [dict(row) for row in rows]

    def answer_versions(self, answer_id: int) -> list[dict]:
        """Return immutable answer history in version order."""
        with self._db() as db:
            if not db.execute("SELECT 1 FROM answers WHERE id=?", (answer_id,)).fetchone():
                raise ValueError(f"Unknown answer id: {answer_id}")
            rows = db.execute(
                "SELECT id, version_number, answer_text, created_at FROM answer_versions "
                "WHERE answer_id=? ORDER BY version_number", (answer_id,)
            ).fetchall()
            return [dict(row) for row in rows]

    def events(self, answer_id: int) -> list[dict]:
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM maintenance_events WHERE answer_id=? ORDER BY id", (answer_id,)
            ).fetchall()]

"""V2 advanced claim/evidence reasoning, selective revalidation and audit services."""
from __future__ import annotations
import json
import os
from pathlib import Path
from .audit import append_audit_event, verify_audit_chain
from .claims import AtomicClaim, extract_atomic_claims, infer_lineage
from .nli import NLIValidator, lexical_baseline
from .llm import extract_atomic_claims as llm_extract_atomic_claims
from .storage import connect, initialize
from .text import normalize

V2_SCHEMA = """
CREATE TABLE IF NOT EXISTS v2_claims (
 id INTEGER PRIMARY KEY, answer_id INTEGER NOT NULL REFERENCES answers(id),
 logical_key TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS v2_claim_versions (
 id INTEGER PRIMARY KEY, v2_claim_id INTEGER NOT NULL REFERENCES v2_claims(id),
 claim_text TEXT NOT NULL, text_hash TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS v2_claim_occurrences (
 id INTEGER PRIMARY KEY, v2_claim_version_id INTEGER NOT NULL REFERENCES v2_claim_versions(id),
 answer_version_id INTEGER NOT NULL REFERENCES answer_versions(id),
 ordinal INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING',
 start_offset INTEGER, end_offset INTEGER,
 UNIQUE(answer_version_id, ordinal)
);
CREATE TABLE IF NOT EXISTS v2_claim_lineage (
 id INTEGER PRIMARY KEY, answer_id INTEGER NOT NULL REFERENCES answers(id),
 from_claim_version_id INTEGER REFERENCES v2_claim_versions(id),
 to_claim_version_id INTEGER REFERENCES v2_claim_versions(id),
 relation TEXT NOT NULL, score REAL NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS v2_evidence_groups (
 id INTEGER PRIMARY KEY, claim_occurrence_id INTEGER NOT NULL REFERENCES v2_claim_occurrences(id),
 group_type TEXT NOT NULL CHECK(group_type IN ('ALTERNATIVE','JOINT')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS v2_evidence_group_members (
 id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES v2_evidence_groups(id),
 evidence_chunk_id INTEGER NOT NULL REFERENCES evidence_chunks(id),
 relationship TEXT NOT NULL CHECK(relationship IN ('SUPPORTS','CONTRADICTS','CONTEXTUALIZES')),
 UNIQUE(group_id,evidence_chunk_id)
);
CREATE TABLE IF NOT EXISTS v2_claim_validations (
 id INTEGER PRIMARY KEY, claim_occurrence_id INTEGER NOT NULL REFERENCES v2_claim_occurrences(id),
 group_id INTEGER REFERENCES v2_evidence_groups(id), evidence_chunk_id INTEGER NOT NULL REFERENCES evidence_chunks(id),
 entailment REAL NOT NULL, contradiction REAL NOT NULL, neutral REAL NOT NULL,
 predicted TEXT NOT NULL, method TEXT NOT NULL, calibrated INTEGER NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS v2_audit_events (
 sequence INTEGER PRIMARY KEY, answer_id INTEGER REFERENCES answers(id), event_type TEXT NOT NULL,
 payload TEXT NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE,
 created_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS immutable_v2_audit_update BEFORE UPDATE ON v2_audit_events
BEGIN SELECT RAISE(ABORT,'V2 audit events are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_audit_delete BEFORE DELETE ON v2_audit_events
BEGIN SELECT RAISE(ABORT,'V2 audit events are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_claims_update BEFORE UPDATE ON v2_claims
BEGIN SELECT RAISE(ABORT,'V2 logical claims are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_claims_delete BEFORE DELETE ON v2_claims
BEGIN SELECT RAISE(ABORT,'V2 logical claims are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_claim_versions_update BEFORE UPDATE ON v2_claim_versions
BEGIN SELECT RAISE(ABORT,'V2 claim versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_claim_versions_delete BEFORE DELETE ON v2_claim_versions
BEGIN SELECT RAISE(ABORT,'V2 claim versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_claim_occurrences_update BEFORE UPDATE ON v2_claim_occurrences
BEGIN SELECT RAISE(ABORT,'V2 claim occurrences are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_claim_occurrences_delete BEFORE DELETE ON v2_claim_occurrences
BEGIN SELECT RAISE(ABORT,'V2 claim occurrences are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_lineage_update BEFORE UPDATE ON v2_claim_lineage
BEGIN SELECT RAISE(ABORT,'V2 claim lineage is immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_lineage_delete BEFORE DELETE ON v2_claim_lineage
BEGIN SELECT RAISE(ABORT,'V2 claim lineage is immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_evidence_groups_update BEFORE UPDATE ON v2_evidence_groups
BEGIN SELECT RAISE(ABORT,'V2 evidence groups are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_evidence_groups_delete BEFORE DELETE ON v2_evidence_groups
BEGIN SELECT RAISE(ABORT,'V2 evidence groups are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_group_members_update BEFORE UPDATE ON v2_evidence_group_members
BEGIN SELECT RAISE(ABORT,'V2 evidence group members are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_group_members_delete BEFORE DELETE ON v2_evidence_group_members
BEGIN SELECT RAISE(ABORT,'V2 evidence group members are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_validations_update BEFORE UPDATE ON v2_claim_validations
BEGIN SELECT RAISE(ABORT,'V2 claim validations are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_v2_validations_delete BEFORE DELETE ON v2_claim_validations
BEGIN SELECT RAISE(ABORT,'V2 claim validations are immutable'); END;
"""

class AnswerPatchV2:
    def __init__(self, db_path: str | Path, nli_model: str | None = None, temperature: float = 1.0):
        self.db_path = str(db_path)
        initialize(self.db_path)
        with connect(self.db_path) as db:
            db.executescript(V2_SCHEMA)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(v2_claim_occurrences)").fetchall()}
            if "start_offset" not in columns:
                db.execute("ALTER TABLE v2_claim_occurrences ADD COLUMN start_offset INTEGER")
            if "end_offset" not in columns:
                db.execute("ALTER TABLE v2_claim_occurrences ADD COLUMN end_offset INTEGER")
        self.validator = NLIValidator(nli_model, temperature)
        self.claim_extraction_mode = os.getenv("ANSWERPATCH_CLAIM_EXTRACTION_MODE", "deterministic").lower()
        if self.claim_extraction_mode not in {"deterministic", "semantic"}:
            raise ValueError("ANSWERPATCH_CLAIM_EXTRACTION_MODE must be deterministic or semantic")

    def _extract(self, text: str, question: str = ""):
        if self.claim_extraction_mode == "semantic":
            values = llm_extract_atomic_claims(question, text)
            claims=[]
            cursor=0
            for index,value in enumerate(values):
                start=text.find(value,cursor)
                end=start+len(value) if start >= 0 else -1
                claims.append(AtomicClaim(value,index,start,end))
                if start >= 0:
                    cursor=end
            return claims
        return extract_atomic_claims(text)

    def extract_claims(self, text: str, question: str = "") -> list[dict]:
        return [claim.__dict__ for claim in self._extract(text, question)]

    def register_answer_claims(self, answer_id: int) -> dict:
        with connect(self.db_path) as db:
            answer = db.execute("SELECT current_version_id,question FROM answers WHERE id=?", (answer_id,)).fetchone()
            if answer is None:
                raise ValueError(f"Unknown answer id: {answer_id}")
            av_id = answer["current_version_id"]
            av = db.execute("SELECT answer_text FROM answer_versions WHERE id=?", (av_id,)).fetchone()
            claims = self._extract(av["answer_text"], answer["question"])
            existing = db.execute("SELECT COUNT(*) FROM v2_claim_occurrences WHERE answer_version_id=?", (av_id,)).fetchone()[0]
            if existing:
                rows = db.execute("""SELECT cv.claim_text FROM v2_claim_occurrences co
                    JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                    WHERE co.answer_version_id=? ORDER BY co.ordinal""", (av_id,)).fetchall()
                return {"answer_id": answer_id, "answer_version_id": av_id,
                        "claims": [r["claim_text"] for r in rows], "lineage": [], "already_registered": True}
            previous_av = db.execute("""SELECT id FROM answer_versions WHERE answer_id=? AND version_number < (
                SELECT version_number FROM answer_versions WHERE id=?) ORDER BY version_number DESC LIMIT 1""",
                (answer_id, av_id)).fetchone()
            old = []
            if previous_av:
                old = db.execute("""SELECT cv.id,cv.v2_claim_id,cv.claim_text FROM v2_claim_occurrences co
                    JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                    WHERE co.answer_version_id=? ORDER BY co.ordinal""", (previous_av["id"],)).fetchall()
            old_texts = [r["claim_text"] for r in old]
            new_texts = [item.text for item in claims]
            lineage = infer_lineage(old_texts, new_texts) if old_texts else []
            prior_targets = {}
            for rel in lineage:
                if rel["target_index"] is not None and rel["relation"] in {"SAME_CLAIM","SAME_FACT_REPHRASED","MERGED_FROM"}:
                    prior_targets.setdefault(rel["target_index"], old[rel["source_index"]]["v2_claim_id"])
            for item in claims:
                logical_id = prior_targets.get(item.ordinal)
                if logical_id is None:
                    logical_id = db.execute("INSERT INTO v2_claims(answer_id,logical_key) VALUES (?,?)",
                                             (answer_id, f"claim-{item.ordinal+1}")).lastrowid
                version_id = db.execute("INSERT INTO v2_claim_versions(v2_claim_id,claim_text,text_hash) VALUES (?,?,?)",
                    (logical_id, item.text, __import__("hashlib").sha256(normalize(item.text).encode()).hexdigest())).lastrowid
                db.execute("INSERT INTO v2_claim_occurrences(v2_claim_version_id,answer_version_id,ordinal,start_offset,end_offset) VALUES (?,?,?,?,?)",
                           (version_id, av_id, item.ordinal, item.start_offset, item.end_offset))
            for relation in lineage:
                source = old[relation["source_index"]]["id"]
                target = db.execute("SELECT v2_claim_version_id FROM v2_claim_occurrences WHERE answer_version_id=? AND ordinal=?",
                                    (av_id, relation["target_index"])).fetchone() if relation["target_index"] is not None else None
                db.execute("INSERT INTO v2_claim_lineage(answer_id,from_claim_version_id,to_claim_version_id,relation,score) VALUES (?,?,?,?,?)",
                           (answer_id, source, target["v2_claim_version_id"] if target else None, relation["relation"], relation["score"]))
            append_audit_event(db, answer_id, "V2_CLAIMS_REGISTERED",
                               {"answer_version_id": av_id, "claims": new_texts, "lineage": lineage})
            return {"answer_id": answer_id, "answer_version_id": av_id, "claims": new_texts, "lineage": lineage}

    def add_evidence_group(self, answer_id: int, claim_ordinal: int, group_type: str,
                           members: list[dict]) -> int:
        if group_type not in {"ALTERNATIVE", "JOINT"}:
            raise ValueError("group_type must be ALTERNATIVE or JOINT")
        if not members:
            raise ValueError("at least one evidence member is required")
        with connect(self.db_path) as db:
            row = db.execute("""SELECT co.id FROM v2_claim_occurrences co
                JOIN answers a ON a.current_version_id=co.answer_version_id
                WHERE a.id=? AND co.ordinal=?""", (answer_id, claim_ordinal)).fetchone()
            if row is None:
                raise ValueError("V2 claim occurrence not found; register answer claims first")
            group_id = db.execute("INSERT INTO v2_evidence_groups(claim_occurrence_id,group_type) VALUES (?,?)",
                                  (row["id"], group_type)).lastrowid
            seen=set()
            seen_documents=set()
            for member in members:
                chunk_id=int(member["evidence_chunk_id"])
                relationship=member.get("relationship","SUPPORTS")
                if relationship not in {"SUPPORTS","CONTRADICTS","CONTEXTUALIZES"}:
                    raise ValueError(f"invalid evidence relationship: {relationship}")
                if chunk_id in seen:
                    raise ValueError("duplicate evidence chunk in group")
                exists=db.execute("""SELECT ec.id,dv.document_id FROM evidence_chunks ec
                    JOIN document_versions dv ON dv.id=ec.document_version_id WHERE ec.id=?""",(chunk_id,)).fetchone()
                if exists is None:
                    raise ValueError(f"unknown evidence chunk: {chunk_id}")
                if group_type=="ALTERNATIVE" and exists["document_id"] in seen_documents:
                    raise ValueError("ALTERNATIVE groups require independent logical source documents; use JOINT for same-source evidence")
                seen.add(chunk_id)
                seen_documents.add(exists["document_id"])
                db.execute("INSERT INTO v2_evidence_group_members(group_id,evidence_chunk_id,relationship) VALUES (?,?,?)",
                           (group_id,chunk_id,relationship))
            append_audit_event(db,answer_id,"V2_EVIDENCE_GROUP_CREATED",
                               {"group_id":group_id,"claim_ordinal":claim_ordinal,"group_type":group_type,"members":members})
            return group_id

    def validate_claim(self, answer_id: int, claim_ordinal: int, use_nli: bool = True) -> dict:
        with connect(self.db_path) as db:
            claim=db.execute("""SELECT co.id,cv.claim_text FROM v2_claim_occurrences co
                JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                JOIN answers a ON a.current_version_id=co.answer_version_id
                WHERE a.id=? AND co.ordinal=?""",(answer_id,claim_ordinal)).fetchone()
            if claim is None:
                raise ValueError("V2 claim occurrence not found; register answer claims first")
            groups=db.execute("""SELECT g.id,g.group_type,m.evidence_chunk_id,m.relationship,ec.content,dv.id AS evidence_version,
                EXISTS(SELECT 1 FROM document_versions latest JOIN evidence_chunks current_ec
                    ON current_ec.document_version_id=latest.id
                    WHERE latest.document_id=dv.document_id
                    AND latest.version_number=(SELECT MAX(vn.version_number) FROM document_versions vn WHERE vn.document_id=dv.document_id)
                    AND current_ec.content_hash=ec.content_hash) AS survives_latest
                FROM v2_evidence_groups g JOIN v2_evidence_group_members m ON m.group_id=g.id
                JOIN evidence_chunks ec ON ec.id=m.evidence_chunk_id
                JOIN document_versions dv ON dv.id=ec.document_version_id
                WHERE g.claim_occurrence_id=? ORDER BY g.id,m.id""",(claim["id"],)).fetchall()
            if not groups:
                return {"status":"UNRESOLVED","reason":"No evidence groups are registered","groups":[]}
            if not any(row["survives_latest"] for row in groups):
                return {"claim":claim["claim_text"],"status":"UNRESOLVED",
                        "reason":"All registered evidence is stale; no current evidence group is available",
                        "groups":[],"evidence_results":[]}
            results=[]
            group_types={row["id"]:row["group_type"] for row in groups}
            stale_required={}
            for row in groups:
                if not row["survives_latest"]:
                    if row["relationship"]=="SUPPORTS":
                        stale_required[row["id"]]=stale_required.get(row["id"],0)+1
                    continue
                if use_nli and self.validator.available:
                    result=self.validator.validate(claim["claim_text"],row["content"])
                else:
                    result=lexical_baseline(claim["claim_text"],row["content"])
                db.execute("""INSERT INTO v2_claim_validations(claim_occurrence_id,group_id,evidence_chunk_id,
                    entailment,contradiction,neutral,predicted,method,calibrated) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (claim["id"],row["id"],row["evidence_chunk_id"],result.entailment,result.contradiction,
                     result.neutral,result.predicted,result.method,int(result.calibrated)))
                results.append({"group_id":row["id"],"group_type":row["group_type"],
                    "evidence_chunk_id":row["evidence_chunk_id"],"relationship":row["relationship"],
                    "entailment":result.entailment,"contradiction":result.contradiction,
                    "neutral":result.neutral,"predicted":result.predicted,"method":result.method,"relevance":result.relevance,"calibrated":result.calibrated})
            by_group={}
            for item in results: by_group.setdefault(item["group_id"],[]).append(item)
            group_decisions=[]
            for gid,gtype in group_types.items():
                items=by_group.get(gid,[])
                supporting=[x for x in items if x["relationship"]=="SUPPORTS" and
                            x["entailment"] >= 0.80 and x["contradiction"] < 0.20]
                contradicting=[x for x in items if x["contradiction"] >= 0.80]
                required=[x for x in items if x["relationship"]=="SUPPORTS"]
                required_count=len(required)+stale_required.get(gid,0)
                if gtype=="ALTERNATIVE":
                    passed=bool(supporting)
                else:
                    passed=bool(required_count) and len(supporting)==required_count and stale_required.get(gid,0)==0
                group_decisions.append({"group_id":gid,"group_type":gtype,"supported":passed,
                                        "support_count":len(supporting),"required_support_count":required_count,
                                        "stale_required_count":stale_required.get(gid,0),
                                        "contradiction_count":len(contradicting)})
            any_support=any(x["supported"] for x in group_decisions)
            any_contradiction=any(x["contradiction_count"] for x in group_decisions)
            status="CONFLICTED" if any_support and any_contradiction else ("SUPPORTED" if any_support else ("CONTRADICTED" if any_contradiction else "UNRESOLVED"))
            append_audit_event(db,answer_id,"V2_CLAIM_VALIDATED",
                {"claim_ordinal":claim_ordinal,"status":status,"results":results,"groups":group_decisions})
            return {"claim":claim["claim_text"],"status":status,"groups":group_decisions,"evidence_results":results}

    def revalidate_answer(self, answer_id: int) -> dict:
        """Revalidate only claims whose registered evidence groups reference superseded versions."""
        with connect(self.db_path) as db:
            answer=db.execute("SELECT current_version_id FROM answers WHERE id=?",(answer_id,)).fetchone()
            if answer is None:
                raise ValueError(f"Unknown answer id: {answer_id}")
            av_id=answer["current_version_id"]
            claims=db.execute("""SELECT co.ordinal,cv.claim_text,co.id FROM v2_claim_occurrences co
                JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                WHERE co.answer_version_id=? ORDER BY co.ordinal""",(av_id,)).fetchall()
            if not claims:
                raise ValueError("Register V2 claims before revalidation")
            impacted=[]
            unchanged=[]
            missing_evidence=[]
            for claim in claims:
                refs=db.execute("""SELECT DISTINCT dv.document_id,
                    EXISTS(SELECT 1 FROM document_versions latest JOIN evidence_chunks current_ec
                        ON current_ec.document_version_id=latest.id
                        WHERE latest.document_id=dv.document_id
                        AND latest.version_number=(SELECT MAX(vn.version_number) FROM document_versions vn WHERE vn.document_id=dv.document_id)
                        AND current_ec.content_hash=ec.content_hash) AS survives_latest
                    FROM v2_evidence_groups g JOIN v2_evidence_group_members m ON m.group_id=g.id
                    JOIN evidence_chunks ec ON ec.id=m.evidence_chunk_id
                    JOIN document_versions dv ON dv.id=ec.document_version_id
                    WHERE g.claim_occurrence_id=?""",(claim["id"],)).fetchall()
                if not refs:
                    missing_evidence.append(claim["ordinal"])
                elif any(not row["survives_latest"] for row in refs):
                    impacted.append(claim["ordinal"])
                else:
                    unchanged.append(claim["ordinal"])
        decisions=[]
        for ordinal in impacted:
            with connect(self.db_path) as db:
                claim_row=db.execute("""SELECT co.id,cv.claim_text FROM v2_claim_occurrences co
                    JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                    JOIN answers a ON a.current_version_id=co.answer_version_id
                    WHERE a.id=? AND co.ordinal=?""",(answer_id,ordinal)).fetchone()
                latest_chunks=db.execute("""SELECT ec.id,ec.content,ec.chunk_index,d.name AS source_name,
                    dv.version_number,dv.id AS document_version_id
                    FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id
                    JOIN documents d ON d.id=dv.document_id
                    WHERE dv.version_number=(SELECT MAX(v2.version_number) FROM document_versions v2
                        WHERE v2.document_id=d.id) ORDER BY d.name,ec.chunk_index""").fetchall()
                current_group=db.execute("""SELECT COUNT(*) FROM v2_evidence_groups g
                    JOIN v2_evidence_group_members m ON m.group_id=g.id
                    JOIN evidence_chunks ec ON ec.id=m.evidence_chunk_id
                    JOIN document_versions dv ON dv.id=ec.document_version_id
                    WHERE g.claim_occurrence_id=? AND g.group_type='ALTERNATIVE' AND EXISTS(
                        SELECT 1 FROM document_versions latest JOIN evidence_chunks current_ec
                        ON current_ec.document_version_id=latest.id
                        WHERE latest.document_id=dv.document_id
                        AND latest.version_number=(SELECT MAX(vn.version_number) FROM document_versions vn WHERE vn.document_id=dv.document_id)
                        AND current_ec.content_hash=ec.content_hash)""",
                    (claim_row["id"],)).fetchone()[0]
                if not current_group and latest_chunks:
                    from .retrieval import rank_chunks
                    ranked=rank_chunks(claim_row["claim_text"],[dict(row) for row in latest_chunks],limit=20)
                    independent=[]
                    seen_sources=set()
                    for candidate in ranked:
                        if candidate["source_name"] not in seen_sources:
                            independent.append(candidate)
                            seen_sources.add(candidate["source_name"])
                        if len(independent)>=5:
                            break
                    if independent:
                        group_id=db.execute("INSERT INTO v2_evidence_groups(claim_occurrence_id,group_type) VALUES (?,?)",
                                            (claim_row["id"],"ALTERNATIVE")).lastrowid
                        for candidate in independent:
                            db.execute("INSERT INTO v2_evidence_group_members(group_id,evidence_chunk_id,relationship) VALUES (?,?,?)",
                                       (group_id,candidate["id"],"SUPPORTS"))
                        append_audit_event(db,answer_id,"V2_ALTERNATIVE_EVIDENCE_RETRIEVED",
                            {"claim_ordinal":ordinal,"group_id":group_id,"evidence_chunk_ids":[x["id"] for x in independent]})
            decision=self.validate_claim(answer_id,ordinal)
            decision["claim_ordinal"]=ordinal
            decisions.append(decision)
        with connect(self.db_path) as db:
            current_answer=db.execute("SELECT current_version_id FROM answers WHERE id=?",(answer_id,)).fetchone()
        result={"answer_id":answer_id,"answer_version_id":current_answer["current_version_id"],"selective":True,"method":"dependency_aware_nli_or_explicit_lexical_baseline",
                "total_claims":len(claims),"revalidated_claims":len(impacted),
                "preserved_without_revalidation":len(unchanged),"full_regeneration_claims":len(claims),
                "avoided_revalidations":len(unchanged),"missing_evidence_claim_ordinals":missing_evidence,
                "decisions":decisions,
                "status":"REVIEW_REQUIRED" if missing_evidence or any(d["status"]!="SUPPORTED" for d in decisions) else "REVALIDATED"}
        with connect(self.db_path) as db:
            append_audit_event(db,answer_id,"V2_SELECTIVE_REVALIDATION_COMPLETED",result)
        return result

    def propose_repairs(self, answer_id: int, claim_ordinal: int, limit: int = 5,
                        use_nli: bool = True) -> dict:
        """Rank current-source sentences that may repair a claim; proposals never auto-commit."""
        if limit < 1:
            raise ValueError("limit must be positive")
        with connect(self.db_path) as db:
            claim=db.execute("""SELECT cv.claim_text FROM v2_claim_occurrences co
                JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                JOIN answers a ON a.current_version_id=co.answer_version_id
                WHERE a.id=? AND co.ordinal=?""",(answer_id,claim_ordinal)).fetchone()
            if claim is None:
                raise ValueError("V2 claim occurrence not found")
            chunks=db.execute("""SELECT ec.id,ec.content,ec.content_hash,d.name AS source_name,dv.version_number
                FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id
                JOIN documents d ON d.id=dv.document_id
                WHERE dv.version_number=(SELECT MAX(v2.version_number) FROM document_versions v2
                    WHERE v2.document_id=d.id) ORDER BY d.name,ec.chunk_index""").fetchall()
        from .text import overlap_score
        if not self.validator.available:
            return {"claim":claim["claim_text"],"candidates":[],"requires_human_approval":True,
                    "status":"NLI_REQUIRED","reason":"Configure an NLI model before proposing semantic repairs."}
        ranked=sorted(chunks,key=lambda row:overlap_score(claim["claim_text"],row["content"]),reverse=True)
        candidates=[]
        for row in ranked:
            result=self.validator.validate(row["content"],row["content"]) if use_nli and self.validator.available else lexical_baseline(row["content"],row["content"])
            if result.entailment >= 0.80 and result.contradiction < 0.20:
                candidates.append({"evidence_chunk_id":row["id"],"replacement":row["content"],
                    "source_name":row["source_name"],"source_version":row["version_number"],
                    "entailment":result.entailment,"contradiction":result.contradiction,
                    "method":result.method})
            if len(candidates)>=limit:
                break
        with connect(self.db_path) as db:
            append_audit_event(db,answer_id,"V2_REPAIR_PROPOSALS_GENERATED",
                {"claim_ordinal":claim_ordinal,"candidate_count":len(candidates),"candidates":candidates})
        return {"claim":claim["claim_text"],"candidates":candidates,
                "requires_human_approval":True,"status":"CANDIDATES_FOUND" if candidates else "NO_SAFE_CANDIDATE"}

    def commit_repair(self, answer_id: int, claim_ordinal: int, evidence_chunk_id: int) -> dict:
        """Commit one human-approved atomic-claim repair in a single transaction."""
        import re
        from .engine import digest
        from .text import split_sentences

        with connect(self.db_path) as db:
            answer=db.execute("""SELECT a.current_version_id,a.question,av.answer_text,av.version_number
                FROM answers a JOIN answer_versions av ON av.id=a.current_version_id WHERE a.id=?""",
                (answer_id,)).fetchone()
            claim=db.execute("""SELECT co.id,co.start_offset,co.end_offset,cv.id AS claim_version_id,
                cv.v2_claim_id,cv.claim_text FROM v2_claim_occurrences co
                JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                WHERE co.answer_version_id=? AND co.ordinal=?""",
                (answer["current_version_id"],claim_ordinal)).fetchone() if answer else None
            evidence=db.execute("""SELECT ec.id,ec.content,ec.content_hash,d.name AS source_name,
                dv.id AS version_id,(SELECT id FROM document_versions latest
                    WHERE latest.document_id=d.id ORDER BY version_number DESC LIMIT 1) AS latest_id
                FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id
                JOIN documents d ON d.id=dv.document_id WHERE ec.id=?""",(evidence_chunk_id,)).fetchone()
            if answer is None or claim is None or evidence is None:
                raise ValueError("Unknown answer, V2 claim or evidence chunk")
            if evidence["version_id"] != evidence["latest_id"]:
                raise ValueError("Repair candidate is not from the current source version")
            prior_review=db.execute("""SELECT payload FROM v2_audit_events
                WHERE answer_id=? AND event_type='V2_SELECTIVE_REVALIDATION_COMPLETED'
                ORDER BY sequence DESC LIMIT 1""",(answer_id,)).fetchone()
            if prior_review is None:
                raise ValueError("Run V2 selective revalidation and review the claim before repair")
            review_payload=json.loads(prior_review["payload"])
            if review_payload.get("answer_version_id") != answer["current_version_id"]:
                raise ValueError("Answer changed after the latest V2 revalidation; revalidate again")
            reviewed=next((item for item in review_payload.get("decisions",[])
                           if item.get("claim_ordinal")==claim_ordinal),None)
            if reviewed is None or reviewed.get("status") == "SUPPORTED":
                raise ValueError("Repair rejected: the latest V2 review does not identify this claim as unresolved")
            linked=db.execute("""SELECT COUNT(*) FROM v2_evidence_groups g
                JOIN v2_evidence_group_members m ON m.group_id=g.id
                WHERE g.claim_occurrence_id=? AND m.evidence_chunk_id=?""",
                (claim["id"],evidence_chunk_id)).fetchone()[0]
            if not linked:
                raise ValueError("Repair evidence must be part of the claim's reviewed evidence groups")
            old_text=answer["answer_text"]
            start_offset=claim["start_offset"]
            end_offset=claim["end_offset"]
            if start_offset is None or end_offset is None or old_text[start_offset:end_offset] != claim["claim_text"]:
                raise ValueError("Atomic claim span is unavailable or no longer matches the answer; re-register claims")
            old_v2=db.execute("""SELECT co.id,co.ordinal,co.start_offset,co.end_offset,
                cv.id AS claim_version_id,cv.v2_claim_id,cv.claim_text
                FROM v2_claim_occurrences co JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                WHERE co.answer_version_id=? ORDER BY co.ordinal""",(answer["current_version_id"],)).fetchall()
            old_v1=db.execute("""SELECT * FROM claim_occurrences WHERE answer_version_id=?
                ORDER BY ordinal""",(answer["current_version_id"],)).fetchall()
            question=answer["question"]
            current_version_id=answer["current_version_id"]
            next_version=answer["version_number"]+1
            source_name=evidence["source_name"]
            replacement=evidence["content"]
            target_claim_text=claim["claim_text"]
            target_claim_id=claim["v2_claim_id"]

        validation=self.validator.validate(replacement,evidence["content"]) if self.validator.available else lexical_baseline(replacement,evidence["content"])
        if self.validator.available:
            if validation.entailment < 0.80 or validation.contradiction >= 0.20:
                raise ValueError("Repair rejected: NLI does not provide sufficient support")
        elif normalize(replacement) != normalize(evidence["content"]):
            raise ValueError("Repair rejected: lexical baseline cannot validate a non-verbatim candidate; configure NLI")

        suffix=old_text[end_offset:]
        replacement_for_span=replacement.rstrip(".!?") if re.match(r"\s+(?:and|but|while)\b",suffix,re.I) else replacement
        new_text=old_text[:start_offset]+replacement_for_span+old_text[end_offset:]
        new_claims=self._extract(new_text,question)
        if not new_claims:
            raise ValueError("Repair would produce an answer without extractable claims")
        repaired_target_index=next((index for index,item in enumerate(new_claims)
            if item.start_offset <= start_offset < item.end_offset),None)
        if repaired_target_index is None:
            raise ValueError("Atomic extractor did not preserve the repaired claim span; repair was not committed")
        new_texts=[item.text for item in new_claims]
        old_texts=[row["claim_text"] for row in old_v2]
        lineage=infer_lineage(old_texts,new_texts) if old_texts else []
        prior_targets={}
        for relation in lineage:
            if relation["target_index"] is not None and relation["relation"] in {"SAME_CLAIM","SAME_FACT_REPHRASED","MERGED_FROM"}:
                prior_targets.setdefault(relation["target_index"],old_v2[relation["source_index"]]["v2_claim_id"])

        with connect(self.db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            current=db.execute("SELECT current_version_id FROM answers WHERE id=?",(answer_id,)).fetchone()
            latest_evidence=db.execute("""SELECT dv.id FROM evidence_chunks ec
                JOIN document_versions dv ON dv.id=ec.document_version_id
                WHERE ec.id=?""",(evidence_chunk_id,)).fetchone()
            if current is None or current["current_version_id"] != current_version_id:
                raise ValueError("Answer changed during repair; retry after revalidation")
            if latest_evidence is None:
                raise ValueError("Repair evidence disappeared")
            latest_doc=db.execute("SELECT document_id FROM document_versions WHERE id=?",(latest_evidence["id"],)).fetchone()
            current_source=db.execute("SELECT id FROM document_versions WHERE document_id=? ORDER BY version_number DESC LIMIT 1",
                                      (latest_doc["document_id"],)).fetchone()
            if current_source["id"] != latest_evidence["id"]:
                raise ValueError("Source changed during repair; revalidate before retrying")
            new_av=db.execute("""INSERT INTO answer_versions(answer_id,version_number,answer_text,parent_version_id)
                VALUES (?,?,?,?)""",(answer_id,next_version,new_text,current_version_id)).lastrowid

            new_sentence_occurrences=[]
            for ordinal,sentence in enumerate(split_sentences(new_text)):
                old_match=next((row for row in old_v1 if normalize(row["claim_text"])==normalize(sentence)),None)
                claim_id=old_match["claim_id"] if old_match else db.execute("INSERT INTO claims DEFAULT VALUES").lastrowid
                occ_id=db.execute("""INSERT INTO claim_occurrences(claim_id,answer_version_id,claim_text,ordinal,status)
                    VALUES (?,?,?,?,?)""",(claim_id,new_av,sentence,ordinal,"REPAIRED" if replacement_for_span in sentence else "SUPPORTED")).lastrowid
                new_sentence_occurrences.append((sentence,occ_id,old_match))
                copied=set()
                if old_match:
                    snapshots=db.execute("SELECT evidence_chunk_id,captured_text,captured_hash FROM evidence_snapshots WHERE occurrence_id=?",
                                         (old_match["id"],)).fetchall()
                    for snapshot in snapshots:
                        db.execute("""INSERT INTO evidence_snapshots(occurrence_id,evidence_chunk_id,captured_text,captured_hash)
                            VALUES (?,?,?,?)""",(occ_id,snapshot["evidence_chunk_id"],snapshot["captured_text"],snapshot["captured_hash"]))
                        copied.add(snapshot["evidence_chunk_id"])
                if replacement_for_span in sentence and evidence_chunk_id not in copied:
                    db.execute("""INSERT INTO evidence_snapshots(occurrence_id,evidence_chunk_id,captured_text,captured_hash)
                        VALUES (?,?,?,?)""",(occ_id,evidence_chunk_id,evidence["content"],evidence["content_hash"]))

            new_v2_occurrences=[]
            for item in new_claims:
                logical_id=prior_targets.get(item.ordinal)
                if logical_id is None:
                    logical_id=db.execute("INSERT INTO v2_claims(answer_id,logical_key) VALUES (?,?)",
                                           (answer_id,f"claim-{next_version}-{item.ordinal+1}")).lastrowid
                version_id=db.execute("""INSERT INTO v2_claim_versions(v2_claim_id,claim_text,text_hash)
                    VALUES (?,?,?)""",(logical_id,item.text,digest(normalize(item.text)))).lastrowid
                occurrence_id=db.execute("""INSERT INTO v2_claim_occurrences(v2_claim_version_id,answer_version_id,
                    ordinal,start_offset,end_offset,status) VALUES (?,?,?,?,?,?)""",
                    (version_id,new_av,item.ordinal,item.start_offset,item.end_offset,
                     "REPAIRED" if item.start_offset <= start_offset < item.end_offset else "PENDING")).lastrowid
                new_v2_occurrences.append(occurrence_id)

            for relation in lineage:
                target_index=relation["target_index"]
                if target_index is None:
                    continue
                source_occ=old_v2[relation["source_index"]]
                target_occ_id=new_v2_occurrences[target_index]
                target_item=new_claims[target_index]
                is_repaired=target_item.start_offset <= start_offset < target_item.end_offset
                if is_repaired:
                    group_id=db.execute("INSERT INTO v2_evidence_groups(claim_occurrence_id,group_type) VALUES (?,?)",
                                         (target_occ_id,"ALTERNATIVE")).lastrowid
                    db.execute("INSERT INTO v2_evidence_group_members(group_id,evidence_chunk_id,relationship) VALUES (?,?,?)",
                               (group_id,evidence_chunk_id,"SUPPORTS"))
                else:
                    groups=db.execute("SELECT id,group_type FROM v2_evidence_groups WHERE claim_occurrence_id=?",
                                      (source_occ["id"],)).fetchall()
                    for old_group in groups:
                        new_group=db.execute("INSERT INTO v2_evidence_groups(claim_occurrence_id,group_type) VALUES (?,?)",
                                             (target_occ_id,old_group["group_type"])).lastrowid
                        members=db.execute("SELECT evidence_chunk_id,relationship FROM v2_evidence_group_members WHERE group_id=?",
                                           (old_group["id"],)).fetchall()
                        for member in members:
                            db.execute("INSERT INTO v2_evidence_group_members(group_id,evidence_chunk_id,relationship) VALUES (?,?,?)",
                                       (new_group,member["evidence_chunk_id"],member["relationship"]))
                db.execute("""INSERT INTO v2_claim_lineage(answer_id,from_claim_version_id,to_claim_version_id,relation,score)
                    VALUES (?,?,?,?,?)""",(answer_id,source_occ["claim_version_id"],
                    db.execute("SELECT v2_claim_version_id FROM v2_claim_occurrences WHERE id=?",(target_occ_id,)).fetchone()[0],
                    relation["relation"],relation["score"]))

            for index,item in enumerate(new_claims):
                if item.start_offset <= start_offset < item.end_offset:
                    target_occurrence=new_v2_occurrences[index]
                    existing_group=db.execute("SELECT COUNT(*) FROM v2_evidence_groups WHERE claim_occurrence_id=?",
                                               (target_occurrence,)).fetchone()[0]
                    if not existing_group:
                        group_id=db.execute("INSERT INTO v2_evidence_groups(claim_occurrence_id,group_type) VALUES (?,?)",
                                             (target_occurrence,"ALTERNATIVE")).lastrowid
                        db.execute("INSERT INTO v2_evidence_group_members(group_id,evidence_chunk_id,relationship) VALUES (?,?,?)",
                                   (group_id,evidence_chunk_id,"SUPPORTS"))
            db.execute("UPDATE answers SET current_version_id=? WHERE id=?",(new_av,answer_id))
            event_payload={"claim_ordinal":claim_ordinal,"claim":target_claim_text,"replacement":replacement,
                "evidence_chunk_id":evidence_chunk_id,"source":source_name,"validation_method":validation.method,
                "entailment":validation.entailment,"contradiction":validation.contradiction,
                "answer_version":next_version}
            db.execute("INSERT INTO maintenance_events(answer_id,event_type,payload) VALUES (?,?,?)",
                       (answer_id,"V2_REPAIR_COMMITTED",json.dumps(event_payload,sort_keys=True)))
            append_audit_event(db,answer_id,"V2_REPAIR_COMMITTED",event_payload)
        return {"status":"REPAIR_COMMITTED","answer_id":answer_id,"answer_version":next_version,
                "answer":new_text,"claim_ordinal":claim_ordinal,"replacement":replacement,
                "validation_method":validation.method,"entailment":validation.entailment,
                "contradiction":validation.contradiction,"lineage":lineage}

    def evidence_catalog(self, source_name: str | None = None) -> list[dict]:
        with connect(self.db_path) as db:
            params=[]
            where=""
            if source_name:
                where="WHERE d.name=?"
                params.append(source_name)
            rows=db.execute("""SELECT ec.id,ec.content,d.name AS source_name,dv.version_number
                FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id
                JOIN documents d ON d.id=dv.document_id """ + where + """
                AND dv.version_number=(SELECT MAX(v2.version_number) FROM document_versions v2
                    WHERE v2.document_id=d.id) ORDER BY d.name,ec.chunk_index""" if where else
                """SELECT ec.id,ec.content,d.name AS source_name,dv.version_number
                FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id
                JOIN documents d ON d.id=dv.document_id
                WHERE dv.version_number=(SELECT MAX(v2.version_number) FROM document_versions v2
                    WHERE v2.document_id=d.id) ORDER BY d.name,ec.chunk_index""",params).fetchall()
            return [dict(row) for row in rows]

    def list_claims(self, answer_id: int) -> list[dict]:
        with connect(self.db_path) as db:
            rows=db.execute("""SELECT co.ordinal,cv.claim_text,co.id AS occurrence_id
                FROM v2_claim_occurrences co JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                JOIN answers a ON a.current_version_id=co.answer_version_id
                WHERE a.id=? ORDER BY co.ordinal""",(answer_id,)).fetchall()
            return [dict(row) for row in rows]

    def verify_audit(self) -> dict:
        with connect(self.db_path) as db:
            return verify_audit_chain(db)

    def audit_events(self, answer_id: int | None = None) -> list[dict]:
        with connect(self.db_path) as db:
            if answer_id is None:
                rows=db.execute("SELECT * FROM v2_audit_events ORDER BY sequence").fetchall()
            else:
                rows=db.execute("SELECT * FROM v2_audit_events WHERE answer_id=? ORDER BY sequence",(answer_id,)).fetchall()
            return [dict(row) for row in rows]

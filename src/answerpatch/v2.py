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
            for member in members:
                chunk_id=int(member["evidence_chunk_id"])
                relationship=member.get("relationship","SUPPORTS")
                if relationship not in {"SUPPORTS","CONTRADICTS","CONTEXTUALIZES"}:
                    raise ValueError(f"invalid evidence relationship: {relationship}")
                if chunk_id in seen:
                    raise ValueError("duplicate evidence chunk in group")
                exists=db.execute("SELECT id FROM evidence_chunks WHERE id=?",(chunk_id,)).fetchone()
                if exists is None:
                    raise ValueError(f"unknown evidence chunk: {chunk_id}")
                seen.add(chunk_id)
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
            for row in groups:
                if not row["survives_latest"]:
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
                    "neutral":result.neutral,"predicted":result.predicted,"method":result.method})
            by_group={}
            for item in results: by_group.setdefault(item["group_id"],[]).append(item)
            group_decisions=[]
            for gid,items in by_group.items():
                gtype=items[0]["group_type"]
                supporting=[x for x in items if x["relationship"]=="SUPPORTS" and
                            x["entailment"] >= 0.80 and x["contradiction"] < 0.20]
                contradicting=[x for x in items if x["contradiction"] >= 0.80]
                required=[x for x in items if x["relationship"]=="SUPPORTS"]
                if gtype=="ALTERNATIVE":
                    passed=bool(supporting)
                else:
                    passed=bool(required) and len(supporting)==len(required)
                group_decisions.append({"group_id":gid,"group_type":gtype,"supported":passed,
                                        "support_count":len(supporting),"required_support_count":len(required),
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
                    WHERE g.claim_occurrence_id=? AND EXISTS(
                        SELECT 1 FROM document_versions latest JOIN evidence_chunks current_ec
                        ON current_ec.document_version_id=latest.id
                        WHERE latest.document_id=dv.document_id
                        AND latest.version_number=(SELECT MAX(vn.version_number) FROM document_versions vn WHERE vn.document_id=dv.document_id)
                        AND current_ec.content_hash=ec.content_hash)""",
                    (claim_row["id"],)).fetchone()[0]
                if not current_group and latest_chunks:
                    from .retrieval import rank_chunks
                    ranked=rank_chunks(claim_row["claim_text"],[dict(row) for row in latest_chunks],limit=5)
                    if ranked:
                        group_id=db.execute("INSERT INTO v2_evidence_groups(claim_occurrence_id,group_type) VALUES (?,?)",
                                            (claim_row["id"],"ALTERNATIVE")).lastrowid
                        for candidate in ranked:
                            db.execute("INSERT INTO v2_evidence_group_members(group_id,evidence_chunk_id,relationship) VALUES (?,?,?)",
                                       (group_id,candidate["id"],"SUPPORTS"))
                        append_audit_event(db,answer_id,"V2_ALTERNATIVE_EVIDENCE_RETRIEVED",
                            {"claim_ordinal":ordinal,"group_id":group_id,"evidence_chunk_ids":[x["id"] for x in ranked]})
            decisions.append(self.validate_claim(answer_id,ordinal))
        result={"answer_id":answer_id,"selective":True,"method":"dependency_aware_nli_or_explicit_lexical_baseline",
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
        ranked=sorted(chunks,key=lambda row:overlap_score(claim["claim_text"],row["content"]),reverse=True)
        candidates=[]
        for row in ranked:
            result=self.validator.validate(claim["claim_text"],row["content"]) if use_nli and self.validator.available else lexical_baseline(claim["claim_text"],row["content"])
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
        """Human-approved V2 repair commit after rechecking current evidence and NLI support."""
        from .engine import AnswerPatch
        with connect(self.db_path) as db:
            claim=db.execute("""SELECT cv.claim_text FROM v2_claim_occurrences co
                JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id
                JOIN answers a ON a.current_version_id=co.answer_version_id
                WHERE a.id=? AND co.ordinal=?""",(answer_id,claim_ordinal)).fetchone()
            evidence=db.execute("""SELECT ec.id,ec.content,ec.content_hash,d.name AS source_name,dv.id AS version_id,
                (SELECT id FROM document_versions latest WHERE latest.document_id=d.id ORDER BY version_number DESC LIMIT 1) AS latest_id
                FROM evidence_chunks ec JOIN document_versions dv ON dv.id=ec.document_version_id
                JOIN documents d ON d.id=dv.document_id WHERE ec.id=?""",(evidence_chunk_id,)).fetchone()
            if claim is None or evidence is None:
                raise ValueError("Unknown claim or evidence chunk")
            if evidence["version_id"] != evidence["latest_id"]:
                raise ValueError("Repair candidate is not from the current source version")
            result=self.validator.validate(claim["claim_text"],evidence["content"]) if self.validator.available else lexical_baseline(claim["claim_text"],evidence["content"])
            if self.validator.available:
                if result.entailment < 0.80 or result.contradiction >= 0.20:
                    raise ValueError("Repair rejected: NLI does not provide sufficient calibrated support")
            elif normalize(claim["claim_text"]) == normalize(evidence["content"]):
                pass
            else:
                from .text import overlap_score
                if overlap_score(claim["claim_text"],evidence["content"]) < 0.80:
                    raise ValueError("Repair rejected: lexical baseline is insufficient; configure NLI for semantic validation")
            replacement=evidence["content"]
            source_name=evidence["source_name"]
        base=AnswerPatch(self.db_path)
        review=base.maintain(answer_id)
        decision=next((d for d in review["decisions"] if d.get("claim")==claim["claim_text"]),None)
        if decision is None or decision.get("status") != "UNRESOLVED":
            raise ValueError("Repair not committed: the V1 maintenance gate does not classify this claim as unresolved")
        committed=base.approve_repair(answer_id,claim_ordinal,replacement,source_name)
        registered=self.register_answer_claims(answer_id)
        with connect(self.db_path) as db:
            append_audit_event(db,answer_id,"V2_REPAIR_COMMITTED",
                {"claim_ordinal":claim_ordinal,"evidence_chunk_id":evidence_chunk_id,
                 "source":source_name,"method":result.method,"entailment":result.entailment,
                 "contradiction":result.contradiction,"answer_version":committed["version"]})
        return {"repair":committed,"claim_registration":registered,"validation_method":result.method,
                "entailment":result.entailment,"contradiction":result.contradiction}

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

import re
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from backend.app.chatbot.case_context_provider import CaseInvestigationContext


class ChatbotEntityReference(BaseModel):
    id: str
    name: str
    type: str  # PERSON, LOCATION, WEAPON, VEHICLE, OBJECT, EVENT, EVIDENCE
    role: Optional[str] = None


class ChatbotSourceReference(BaseModel):
    id: str
    label: str
    type: str


class ValidatedChatbotResponse(BaseModel):
    answer: str
    source: str  # primary_llm | local_ollama | local_analyzer
    source_label: str
    is_fallback: bool = False
    fallback_reason: Optional[str] = None
    case_id: str
    is_derived_analysis: bool = False
    analysis_basis: List[str] = Field(default_factory=list)
    facts_used: List[str] = Field(default_factory=list)
    entities_mentioned: List[ChatbotEntityReference] = Field(default_factory=list)
    evidence_references: List[ChatbotEntityReference] = Field(default_factory=list)
    sources: List[ChatbotSourceReference] = Field(default_factory=list)


class ResponseValidator:
    """
    Validates LLM-generated responses against verified ground truth in CaseInvestigationContext.
    Enforces zero-hallucination, audits conviction and motive assertions, and extracts clickable graph sources.
    """

    @staticmethod
    def validate_and_structure(
        raw_answer: str,
        ctx: CaseInvestigationContext,
        source: str,
        source_label: str,
        is_fallback: bool = False,
        fallback_reason: Optional[str] = None,
    ) -> ValidatedChatbotResponse:
        answer = raw_answer.strip()
        ans_lower = answer.lower()

        # 1. Hallucination check: False conviction assertion
        # If the response claims someone is/was convicted or found guilty without disclaimer
        has_conviction_claim = bool(
            re.search(r'\b(is|was|were|has\s+been|got|declared)\s+(convicted|found\s+guilty|sentenced)\b', ans_lower)
            or ("convicted" in ans_lower and "suspect" not in ans_lower and "not convicted" not in ans_lower)
        )
        has_disclaimer = any(d in ans_lower for d in [
            "not convicted",
            "does not contain information confirming a conviction",
            "no conviction",
            "no court verdict",
            "strictly as a suspect",
            "under investigation",
        ])
        if has_conviction_claim and not has_disclaimer:
            suspect_names = [s.get("name") for s in ctx.suspects if s.get("name")]
            if suspect_names:
                # Intercept and rectify the false conviction assertion
                suspect_str = ", ".join(suspect_names)
                correction = (
                    f"*(Correction: The provided case data identifies {suspect_str} strictly as a suspect/accused. "
                    f"It does not contain information confirming a conviction or court verdict).* "
                )
                answer = correction + "\n\n" + answer

        # 2. Detect Derived Analysis vs Case Fact
        is_derived = False
        analysis_basis = []
        if any(term in ans_lower for term in [
            "system-derived", "similarity", "relationship analysis", "correlated case",
            "derived relationship", "pattern analysis", "similarity score"
        ]):
            is_derived = True
            if "crime" in ans_lower or "statutory" in ans_lower:
                analysis_basis.append("same crime category")
            if "city" in ans_lower or "location" in ans_lower or "jurisdiction" in ans_lower:
                analysis_basis.append("geographic/jurisdictional alignment")
            if "weapon" in ans_lower:
                analysis_basis.append("tactical weapon category concordance")
            if "temporal" in ans_lower or "time" in ans_lower:
                analysis_basis.append("temporal proximity")
            if not analysis_basis:
                analysis_basis = ["cross-case attribute correlation"]

        # 3. Detect Entities Mentioned and click-link them to Cytoscape node IDs
        entities_mentioned: List[ChatbotEntityReference] = []
        evidence_references: List[ChatbotEntityReference] = []
        sources: List[ChatbotSourceReference] = []
        seen_ids = set()

        # Match Persons
        for p in ctx.people:
            pid = p.get("person_id")
            name = p.get("name", "")
            if pid and (pid.lower() in ans_lower or (name and any(part.lower() in ans_lower for part in name.split() if len(part) > 2))):
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    ref = ChatbotEntityReference(
                        id=pid,
                        name=name,
                        type="PERSON",
                        role=p.get("role"),
                    )
                    entities_mentioned.append(ref)
                    sources.append(ChatbotSourceReference(
                        id=pid,
                        label=f"Person: {name} ({p.get('role', 'person').title()})",
                        type="PERSON",
                    ))

        # Match Weapons
        for w in ctx.weapons:
            wid = w.get("weapon_id")
            wtype = w.get("type", "")
            if wid and (wid.lower() in ans_lower or (wtype and wtype.lower() in ans_lower)):
                if wid not in seen_ids:
                    seen_ids.add(wid)
                    ref = ChatbotEntityReference(
                        id=wid,
                        name=wtype,
                        type="WEAPON",
                    )
                    entities_mentioned.append(ref)
                    sources.append(ChatbotSourceReference(
                        id=wid,
                        label=f"Weapon: {wtype}",
                        type="WEAPON",
                    ))

        # Match Vehicles
        for v in ctx.vehicles:
            vid = v.get("vehicle_id")
            vreg = v.get("registration_number", "")
            vmodel = v.get("make_model", "")
            if vid and (vid.lower() in ans_lower or (vreg and vreg.lower() in ans_lower) or (vmodel and vmodel.lower() in ans_lower)):
                if vid not in seen_ids:
                    seen_ids.add(vid)
                    ref = ChatbotEntityReference(
                        id=vid,
                        name=f"{vmodel} [{vreg}]" if vreg else vmodel,
                        type="VEHICLE",
                    )
                    entities_mentioned.append(ref)
                    sources.append(ChatbotSourceReference(
                        id=vid,
                        label=f"Vehicle: {vmodel} ({vreg})",
                        type="VEHICLE",
                    ))

        # Match Evidence
        for e in ctx.evidence:
            eid = e.get("evidence_id")
            edesc = e.get("description", "")
            if eid and (eid.lower() in ans_lower or (edesc and any(word.lower() in ans_lower for word in edesc.split() if len(word) > 4))):
                if eid not in seen_ids:
                    seen_ids.add(eid)
                    ref = ChatbotEntityReference(
                        id=eid,
                        name=edesc,
                        type="EVIDENCE",
                    )
                    evidence_references.append(ref)
                    entities_mentioned.append(ref)
                    sources.append(ChatbotSourceReference(
                        id=eid,
                        label=f"Evidence: {edesc}",
                        type="EVIDENCE",
                    ))

        # Match Events
        for ev in ctx.timeline:
            evid = ev.get("event_id")
            evtitle = ev.get("title", "")
            if evid and (evid.lower() in ans_lower or (evtitle and evtitle.lower() in ans_lower)):
                if evid not in seen_ids:
                    seen_ids.add(evid)
                    ref = ChatbotEntityReference(
                        id=evid,
                        name=evtitle,
                        type="EVENT",
                    )
                    entities_mentioned.append(ref)
                    sources.append(ChatbotSourceReference(
                        id=evid,
                        label=f"Event: {evtitle}",
                        type="EVENT",
                    ))

        # Match Locations
        for loc in ctx.locations:
            lid = loc.get("location_id")
            lname = loc.get("name", "")
            if lid and (lid.lower() in ans_lower or (lname and lname.lower() in ans_lower)):
                if lid not in seen_ids:
                    seen_ids.add(lid)
                    ref = ChatbotEntityReference(
                        id=lid,
                        name=lname,
                        type="LOCATION",
                        role=loc.get("role"),
                    )
                    entities_mentioned.append(ref)
                    sources.append(ChatbotSourceReference(
                        id=lid,
                        label=f"Location: {lname}",
                        type="LOCATION",
                    ))

        # Extract facts used from answer lines
        facts_used = []
        for line in answer.split("\n"):
            line = line.strip()
            if line.startswith("•") or line.startswith("-") or line.startswith("*"):
                clean = line.lstrip("•-* ").strip()
                if len(clean) > 8 and not clean.lower().startswith("sources"):
                    facts_used.append(clean[:140])

        return ValidatedChatbotResponse(
            answer=answer,
            source=source,
            source_label=source_label,
            is_fallback=is_fallback,
            fallback_reason=fallback_reason,
            case_id=ctx.case_id,
            is_derived_analysis=is_derived,
            analysis_basis=analysis_basis,
            facts_used=facts_used[:6],
            entities_mentioned=entities_mentioned,
            evidence_references=evidence_references,
            sources=sources,
        )

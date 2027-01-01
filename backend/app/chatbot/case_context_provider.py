import json
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from backend.app.state import app_state
from backend.app.services.case_entity_graph_provider import intelligence_provider


class CaseInvestigationContext(BaseModel):
    """
    Standardized, format-agnostic structured investigation context for any case.
    Can be populated from JSON files today, or from PDF Document Extraction in the future.
    """
    case_id: str
    is_synthetic_demo: bool = False
    crime_type: str = "Unknown"
    status: str = "Under Investigation"
    severity: Optional[str] = None
    incident_date: Optional[str] = None
    incident_time: Optional[str] = None
    reported_date: Optional[str] = None
    police_station: Optional[str] = None
    investigating_unit: Optional[str] = None
    police_deployed: Optional[int] = None
    city: Optional[str] = None
    summary: str = ""

    # Structured dimensions
    locations: List[Dict[str, Any]] = Field(default_factory=list)
    people: List[Dict[str, Any]] = Field(default_factory=list)
    victims: List[Dict[str, Any]] = Field(default_factory=list)
    suspects: List[Dict[str, Any]] = Field(default_factory=list)
    witnesses: List[Dict[str, Any]] = Field(default_factory=list)
    other_people: List[Dict[str, Any]] = Field(default_factory=list)
    weapons: List[Dict[str, Any]] = Field(default_factory=list)
    vehicles: List[Dict[str, Any]] = Field(default_factory=list)
    objects: List[Dict[str, Any]] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    events: List[Dict[str, Any]] = Field(default_factory=list)
    timeline: List[Dict[str, Any]] = Field(default_factory=list)

    # Relationships & connections
    explicit_relationships: List[Dict[str, Any]] = Field(default_factory=list)
    derived_relationships: List[Dict[str, Any]] = Field(default_factory=list)
    relationship_explanations: List[str] = Field(default_factory=list)

    # Fast entity lookup map (ID and lowercase Name -> entity dict)
    entity_id_map: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class CaseContextProvider(ABC):
    """
    Abstract interface for retrieving a standardized case investigation context.
    Decouples the chatbot from physical storage formats.
    """

    @abstractmethod
    def get_case_context(self, case_id: str) -> Optional[CaseInvestigationContext]:
        """Build and return normalized investigation context for the specified case."""
        pass


class UnifiedCaseContextProvider(CaseContextProvider):
    """
    Unified implementation resolving both:
    1. Detailed Synthetic / Demonstration Cases (DETAIL-CASE-001 - 015, or CASE-001)
    2. Real Indian Crime Incident Records (IND-CASE-00001 - 40160)
    """

    def get_case_context(self, case_id: str) -> Optional[CaseInvestigationContext]:
        clean_id = case_id.strip()

        # 1. Try detailed case record from intelligence_provider (real judgments OR synthetic demo)
        raw_record = intelligence_provider.get_raw_case(clean_id)
        if raw_record:
            if "case" not in raw_record and ("summary" in raw_record or "accused_or_appellant" in raw_record):
                return self._build_from_judgment(raw_record)
            return self._build_from_synthetic(raw_record)

        # 2. Try real crime case catalog
        if clean_id in app_state.case_map:
            return self._build_from_real(clean_id)

        # Try prefix variation (e.g. "IND-CASE-00001" vs "00001" or "CASE-001")
        if clean_id.startswith("CASE-") and not clean_id.startswith("DETAIL-CASE-"):
            alt_synth = intelligence_provider.get_raw_case("DETAIL-" + clean_id)
            if alt_synth:
                return self._build_from_synthetic(alt_synth)

        if not clean_id.startswith("IND-CASE-") and clean_id.isdigit():
            padded_id = f"IND-CASE-{clean_id.zfill(5)}"
            if padded_id in app_state.case_map:
                return self._build_from_real(padded_id)

        return None

    def _build_from_judgment(self, r: Dict[str, Any]) -> CaseInvestigationContext:
        cid = r.get("case_id", "SC-UNKNOWN")
        crime_type = (r.get("case_type") or "Criminal Matter").split(",")[0].strip()
        ct_low = crime_type.lower()
        if any(k in ct_low for k in ["murder", "homicide", "sexual", "dacoity"]):
            severity = "Critical"
        elif any(k in ct_low for k in ["attempt", "robbery", "kidnapping", "assault", "hurt"]):
            severity = "High"
        else:
            severity = "Medium"

        state = r.get("location_state") or "India"
        dates = r.get("dates_mentioned") or []
        weapons_raw = r.get("weapons_mentioned") or []
        sections_raw = r.get("sections_cited") or []

        suspects = []
        other_people = []
        people = []
        if r.get("accused_or_appellant"):
            p = {"id": f"PERSON:{cid}:accused", "name": r["accused_or_appellant"], "role": "Accused / Appellant"}
            suspects.append(p)
            people.append(p)
        if r.get("respondent"):
            p = {"id": f"PERSON:{cid}:respondent", "name": r["respondent"], "role": "Respondent / State"}
            other_people.append(p)
            people.append(p)

        locations = [{"id": f"LOC:{cid}:{state}", "name": state, "city": state, "role": "Jurisdiction / State"}]
        weapons = [{"id": f"WEAPON:{cid}:{i}", "name": w.title(), "type": w} for i, w in enumerate(weapons_raw)]
        evidence = [
            {"id": f"SEC:{cid}:{s}", "name": f"Section {s}", "type": "Statutory Section", "description": f"Section {s} cited in judgment"}
            for s in sections_raw[:10]
        ]
        timeline = [
            {"event_id": f"EV:{cid}:{i}", "timestamp": dt, "title": f"Date Referenced: {dt}", "description": f"Date {dt} mentioned in {cid}"}
            for i, dt in enumerate(dates[:5])
        ]

        derived_rels = []
        rel_explanations = []
        if app_state.engine is not None and cid in app_state.case_map:
            try:
                rels = app_state.engine.get_related_cases(cid, limit=5)
                for rel in rels:
                    derived_rels.append(rel.model_dump() if hasattr(rel, "model_dump") else rel)
                    target = getattr(rel, "target_case", "")
                    conf = getattr(rel, "confidence", 0.0)
                    label = getattr(rel, "relationship_type_label", "Similar Incident Profile")
                    rel_explanations.append(f"{target} ({int(conf * 100)}% match) - {label}")
            except Exception:
                pass

        return CaseInvestigationContext(
            case_id=cid,
            is_synthetic_demo=False,
            crime_type=crime_type,
            status=r.get("disposal_nature") or "Decided",
            severity=severity,
            incident_date=dates[0] if dates else r.get("decision_date"),
            reported_date=r.get("decision_date"),
            city=state,
            summary=f"{r.get('title', cid)}. {r.get('summary', '')}".strip(),
            locations=locations,
            people=people,
            suspects=suspects,
            other_people=other_people,
            weapons=weapons,
            evidence=evidence,
            events=timeline,
            timeline=timeline,
            derived_relationships=derived_rels,
            relationship_explanations=rel_explanations,
        )

    def _build_from_synthetic(self, c: Dict[str, Any]) -> CaseInvestigationContext:
        case_info = c.get("case", {})
        cid = c.get("case_id", "DETAIL-CASE-UNKNOWN")

        persons = c.get("persons", [])
        victims = [p for p in persons if (p.get("role") or "").lower() == "victim"]
        suspects = [
            p for p in persons
            if (p.get("role") or "").lower() in ("suspect", "accused", "person_of_interest")
        ]
        witnesses = [p for p in persons if (p.get("role") or "").lower() == "witness"]
        other_people = [
            p for p in persons
            if p not in victims and p not in suspects and p not in witnesses
        ]

        locations = c.get("locations", [])
        primary_city = locations[0].get("city") if locations else "Unknown"

        # Explicit edges from the dataset
        explicit_rels: List[Dict[str, Any]] = []
        for r in c.get("relationships", []):
            explicit_rels.append({
                "source": r.get("source"),
                "target": r.get("target"),
                "type": r.get("type"),
                "explanation": r.get("explanation", ""),
                "mode": "explicit",
            })

        # Build chronological timeline
        events = c.get("events", [])
        sorted_events = sorted(events, key=lambda ev: ev.get("timestamp", ""))

        entity_id_map: Dict[str, Dict[str, Any]] = {}
        for p in persons:
            p_data = {"id": p.get("person_id"), "name": p.get("name"), "type": "PERSON", "role": p.get("role"), "details": p}
            entity_id_map[p.get("person_id")] = p_data
            if p.get("name"):
                entity_id_map[p.get("name").lower()] = p_data

        for loc in locations:
            loc_data = {"id": loc.get("location_id"), "name": loc.get("name"), "type": "LOCATION", "role": loc.get("role"), "details": loc}
            entity_id_map[loc.get("location_id")] = loc_data
            if loc.get("name"):
                entity_id_map[loc.get("name").lower()] = loc_data

        for w in c.get("weapons", []):
            w_name = f"{w.get('type', 'Weapon')} ({w.get('model') or w.get('caliber') or 'Recovered'})"
            w_data = {"id": w.get("weapon_id"), "name": w_name, "type": "WEAPON", "details": w}
            entity_id_map[w.get("weapon_id")] = w_data
            entity_id_map[w.get("type", "").lower()] = w_data

        for v in c.get("vehicles", []):
            v_reg = v.get("registration_number", "Vehicle")
            v_data = {"id": v.get("vehicle_id"), "name": f"{v.get('make_model', 'Vehicle')} [{v_reg}]", "type": "VEHICLE", "details": v}
            entity_id_map[v.get("vehicle_id")] = v_data
            if v_reg:
                entity_id_map[v_reg.lower()] = v_data

        for obj in c.get("objects", []):
            obj_data = {"id": obj.get("object_id"), "name": obj.get("description", "Object"), "type": "OBJECT", "details": obj}
            entity_id_map[obj.get("object_id")] = obj_data

        for ev in events:
            ev_data = {"id": ev.get("event_id"), "name": ev.get("title", "Event"), "type": "EVENT", "details": ev}
            entity_id_map[ev.get("event_id")] = ev_data

        for evi in c.get("evidence", []):
            evi_data = {"id": evi.get("evidence_id"), "name": evi.get("description", "Evidence"), "type": "EVIDENCE", "details": evi}
            entity_id_map[evi.get("evidence_id")] = evi_data

        # Linked synthetic cases relationships
        derived_rels: List[Dict[str, Any]] = []
        rel_explanations: List[str] = []
        for other_c in intelligence_provider.get_cases():
            if other_c.case_id != cid:
                same_crime = (other_c.crime_type.lower() == case_info.get("crime_type", "").lower())
                same_loc = False
                if other_c.location and primary_city and primary_city.lower() in other_c.location.lower():
                    same_loc = True
                
                if same_crime or same_loc:
                    score = 0.75 if (same_crime and same_loc) else 0.45
                    reasons = []
                    if same_crime:
                        reasons.append(f"Matching crime category: {other_c.crime_type}")
                    if same_loc:
                        reasons.append(f"Geographic proximity in jurisdiction: {primary_city}")
                    expl = " • ".join(reasons)
                    derived_rels.append({
                        "target_case": other_c.case_id,
                        "confidence": score,
                        "category": "HIGH" if score >= 0.70 else "MODERATE",
                        "evidence": reasons,
                        "score_breakdown": {
                            "crime_code_match": 0.25 if same_crime else 0.0,
                            "same_city": 0.20 if same_loc else 0.0,
                        },
                    })
                    rel_explanations.append(f"Derived connection to {other_c.case_id}: {expl}")

        return CaseInvestigationContext(
            case_id=cid,
            is_synthetic_demo=True,
            crime_type=case_info.get("crime_type", "Unknown"),
            status=case_info.get("status", "Under Investigation"),
            severity=case_info.get("severity", "Critical"),
            incident_date=case_info.get("incident_date"),
            incident_time=case_info.get("incident_time"),
            reported_date=case_info.get("reported_date"),
            police_station=case_info.get("police_station"),
            investigating_unit=case_info.get("investigating_unit"),
            police_deployed=None,
            city=primary_city,
            summary=case_info.get("summary", ""),
            locations=locations,
            people=persons,
            victims=victims,
            suspects=suspects,
            witnesses=witnesses,
            other_people=other_people,
            weapons=c.get("weapons", []),
            vehicles=c.get("vehicles", []),
            objects=c.get("objects", []),
            evidence=c.get("evidence", []),
            events=sorted_events,
            timeline=sorted_events,
            explicit_relationships=explicit_rels,
            derived_relationships=derived_rels,
            relationship_explanations=rel_explanations,
            entity_id_map=entity_id_map,
        )

    def _build_from_real(self, case_id: str) -> CaseInvestigationContext:
        case = app_state.case_map[case_id]

        # In real public municipal records, victims have structured demographics
        victim_entry = {
            "person_id": f"{case_id}-VIC-01",
            "name": f"Victim ({case.victim.gender or 'Unspecified'}, Age {case.victim.age if case.victim.age is not None else 'Unrecorded'})",
            "role": "victim",
            "age": case.victim.age,
            "gender": case.victim.gender,
            "notes": "Empirical municipal incident report record (individual identity redacted for privacy)",
        }

        # Suspects / accused in real dataset are tracked by status/investigation
        suspects: List[Dict[str, Any]] = []
        is_closed = case.investigation.case_closed
        status_label = "Closed / Solved" if is_closed else "Under Investigation / Unsolved"

        locations = [{
            "location_id": f"{case_id}-LOC-01",
            "name": f"{case.location.city} Municipal District",
            "city": case.location.city,
            "role": "crime_scene",
        }]

        weapons = []
        if case.weapon.used and case.weapon.used.lower() not in ("none", "unspecified", "physical force"):
            weapons.append({
                "weapon_id": f"{case_id}-WEA-01",
                "type": case.weapon.used,
                "description": f"Tactical weapon logged in police report: {case.weapon.used}",
                "status": "Logged in Incident Register",
            })

        # Events / timeline from incident & reporting timestamps
        events = []
        if case.incident.date_of_occurrence:
            events.append({
                "event_id": f"{case_id}-EVT-01",
                "timestamp": f"{case.incident.date_of_occurrence} {case.incident.time_of_occurrence or '00:00'}",
                "time_display": case.incident.time_of_occurrence or "Approximate",
                "date_display": case.incident.date_of_occurrence,
                "title": f"Incident Occurred: {case.incident.crime_description}",
                "location_name": case.location.city,
                "description": f"Empirical occurrence of {case.incident.crime_description} reported in {case.location.city}.",
            })
        if case.incident.date_reported:
            events.append({
                "event_id": f"{case_id}-EVT-02",
                "timestamp": f"{case.incident.date_reported} 12:00",
                "time_display": "Official Filing",
                "date_display": case.incident.date_reported,
                "title": f"Formal FIR / Police Report Registered",
                "location_name": f"{case.location.city} Police Station",
                "description": f"Case recorded into municipal database (Reporting delay: {getattr(case.derived_features, 'report_delay_hours', 0) or 0} hours).",
            })

        # Get correlated related cases from RelationshipEngine
        derived_rels: List[Dict[str, Any]] = []
        rel_explanations: List[str] = []
        if app_state.engine:
            top_rels = app_state.engine.get_related_cases(case_id, min_confidence=0.35, limit=10)
            for r in top_rels:
                target_id = r.target_case if r.target_case != case_id else r.source_case
                derived_rels.append({
                    "target_case": target_id,
                    "confidence": r.confidence,
                    "category": r.category,
                    "evidence": r.evidence,
                    "score_breakdown": r.score_breakdown,
                })
                rel_explanations.append(
                    f"Correlated case {target_id} ({int(r.confidence * 100)}% match, {r.category}): "
                    + "; ".join(r.evidence)
                )

        entity_id_map: Dict[str, Dict[str, Any]] = {
            victim_entry["person_id"]: {"id": victim_entry["person_id"], "name": victim_entry["name"], "type": "PERSON", "role": "victim"},
            locations[0]["location_id"]: {"id": locations[0]["location_id"], "name": locations[0]["name"], "type": "LOCATION", "role": "crime_scene"},
        }
        for w in weapons:
            entity_id_map[w["weapon_id"]] = {"id": w["weapon_id"], "name": w["type"], "type": "WEAPON"}
        for ev in events:
            entity_id_map[ev["event_id"]] = {"id": ev["event_id"], "name": ev["title"], "type": "EVENT"}

        narrative_summary = (
            f"Case {case_id} is an empirical police incident report for {case.incident.crime_description} "
            f"(Crime Code: {case.incident.crime_code}, Domain: {case.incident.crime_domain}) occurring in "
            f"{case.location.city} on {case.incident.date_of_occurrence or 'an unspecified date'}. "
            f"Weapon used: {case.weapon.used or 'Unspecified'}. "
            f"Victim profile: {case.victim.gender or 'Unspecified'}, Age {case.victim.age if case.victim.age is not None else 'Unrecorded'}. "
            f"Status: {status_label} with {case.investigation.police_deployed or 0} officers deployed."
        )
        if case.derived_features.semantic_text:
            narrative_summary += f" Profile descriptor: {case.derived_features.semantic_text}."

        return CaseInvestigationContext(
            case_id=case_id,
            is_synthetic_demo=False,
            crime_type=case.incident.crime_description,
            status=status_label,
            severity="Closed" if is_closed else "Active",
            incident_date=case.incident.date_of_occurrence,
            incident_time=case.incident.time_of_occurrence,
            reported_date=case.incident.date_reported,
            police_station=f"{case.location.city} Central Division",
            investigating_unit=f"{case.location.city} Police Department",
            police_deployed=case.investigation.police_deployed,
            city=case.location.city,
            summary=narrative_summary,
            locations=locations,
            people=[victim_entry],
            victims=[victim_entry],
            suspects=[],
            witnesses=[],
            other_people=[],
            weapons=weapons,
            vehicles=[],
            objects=[],
            evidence=[],
            events=events,
            timeline=events,
            explicit_relationships=[],
            derived_relationships=derived_rels,
            relationship_explanations=rel_explanations,
            entity_id_map=entity_id_map,
        )


unified_context_provider = UnifiedCaseContextProvider()

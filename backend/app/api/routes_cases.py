from typing import List, Optional, Dict, Any, Literal
from fastapi import APIRouter, HTTPException, Query
from backend.app.models.case_models import (
    CaseModel,
    CaseDetailResponse,
    SourceInfo,
    IncidentInfo,
    LocationInfo,
    VictimInfo,
    WeaponInfo,
    InvestigationInfo,
    DerivedFeatures,
    GraphEntities,
)
from backend.app.models.relationship_models import (
    RelationshipExplanation,
    RelationshipDebugResponse,
    RelationshipScoreBreakdown,
)
from backend.app.models.graph_models import GraphData, GraphNode, GraphEdge
from backend.app.state import app_state
from backend.app.services.case_entity_graph_provider import intelligence_provider

router = APIRouter(prefix="/api/cases", tags=["Cases"])



@router.get("", response_model=dict)
def list_cases(
    q: Optional[str] = None,
    city: Optional[str] = None,
    crime_description: Optional[str] = None,
    crime_domain: Optional[str] = None,
    weapon: Optional[str] = None,
    status: Optional[str] = None,
    sort_by: Literal["case_id", "incident_date", "police_deployed", "closure_duration_days"] = Query("case_id"),
    sort_order: Literal["asc", "desc"] = Query("asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    cases = app_state.cases

    # Text search
    if q:
        q_lower = q.lower().strip()
        filtered = []
        for c in cases:
            if (
                q_lower in c.case_id.lower()
                or q_lower in str(c.source.source_report_number)
                or q_lower in c.location.city.lower()
                or q_lower in c.incident.crime_description.lower()
                or q_lower in str(c.incident.crime_code)
                or q_lower in c.incident.crime_domain.lower()
                or (c.weapon.used and q_lower in c.weapon.used.lower())
                or (c.victim.gender and q_lower == c.victim.gender.lower())
            ):
                filtered.append(c)
        cases = filtered

    # Structural filters
    if city and city.lower() != "all":
        city_lower = city.lower()
        cases = [c for c in cases if c.location.city.lower() == city_lower]

    if crime_description and crime_description.lower() != "all":
        crime_lower = crime_description.lower()
        cases = [c for c in cases if c.incident.crime_description.lower() == crime_lower]

    if crime_domain and crime_domain.lower() != "all":
        domain_lower = crime_domain.lower()
        cases = [c for c in cases if c.incident.crime_domain.lower() == domain_lower]

    if weapon and weapon.lower() != "all":
        weap_lower = weapon.lower()
        cases = [c for c in cases if (c.weapon.used or "").lower() == weap_lower]

    if status and status.lower() != "all":
        is_closed = (status.lower() == "closed")
        cases = [c for c in cases if c.investigation.case_closed == is_closed]

    # Sorting
    reverse = (sort_order == "desc")
    if sort_by == "incident_date":
        cases = sorted(cases, key=lambda c: (c.incident.date_of_occurrence or c.incident.time_of_occurrence or ""), reverse=reverse)
    elif sort_by == "police_deployed":
        cases = sorted(cases, key=lambda c: (c.investigation.police_deployed or 0), reverse=reverse)
    elif sort_by == "closure_duration_days":
        cases = sorted(cases, key=lambda c: (c.investigation.closure_duration_days or 0.0), reverse=reverse)
    else:
        cases = sorted(cases, key=lambda c: c.case_id, reverse=reverse)

    total_count = len(cases)
    start_idx = (page - 1) * page_size
    paged_cases = cases[start_idx : start_idx + page_size]

    return {
        "total": total_count,
        "page": page,
        "page_size": page_size,
        "total_pages": (total_count + page_size - 1) // page_size if total_count > 0 else 1,
        "cases": [c.model_dump() for c in paged_cases],
    }


@router.get("/{case_id}", response_model=CaseDetailResponse)
def get_case_detail(case_id: str):
    # Check synthetic cases first if matching pattern or not in real map
    if case_id not in app_state.case_map:
        raw_synth = intelligence_provider.get_raw_case(case_id)
        if raw_synth:
            case_info = raw_synth.get("case", {})
            locations = raw_synth.get("locations", [])
            city = locations[0].get("city", "Mumbai") if locations else "Mumbai"
            persons = raw_synth.get("persons", [])
            victim = next((p for p in persons if (p.get("role") or "").lower() == "victim"), {})
            weapons = raw_synth.get("weapons", [])
            weapon_used = weapons[0].get("type") if weapons else None

            synth_case = CaseModel(
                case_id=raw_synth["case_id"],
                source=SourceInfo(source_report_number=1001, data_type="synthetic_demo_record"),
                incident=IncidentInfo(
                    crime_code=999,
                    crime_description=case_info.get("crime_type", "Unknown"),
                    crime_domain="Violent Crime" if "murder" in case_info.get("crime_type", "").lower() or "assault" in case_info.get("crime_type", "").lower() else "General Crime",
                    date_of_occurrence=case_info.get("incident_date"),
                    date_reported=case_info.get("reported_date"),
                    time_of_occurrence=case_info.get("incident_time"),
                ),
                location=LocationInfo(city=city),
                victim=VictimInfo(
                    age=victim.get("age"),
                    gender=victim.get("gender"),
                    age_band="Adult",
                ),
                weapon=WeaponInfo(used=weapon_used),
                investigation=InvestigationInfo(
                    police_deployed=12,
                    case_closed=(case_info.get("status") or "").lower() in ("closed", "solved"),
                ),
                derived_features=DerivedFeatures(
                    semantic_text=case_info.get("summary"),
                ),
                graph_entities=GraphEntities(
                    case_node=raw_synth["case_id"],
                    city_node=city,
                    crime_node=case_info.get("crime_type", "Unknown"),
                ),
                tags=["synthetic_demo", "intelligence_case"],
            )
            return CaseDetailResponse(
                case=synth_case,
                dimension_info={
                    "city_total_cases": 1,
                    "crime_description": case_info.get("crime_type", "Unknown"),
                    "crime_code": 999,
                    "crime_domain": "Violent Crime",
                },
                related_cases_count=3,
            )
        raise HTTPException(status_code=404, detail=f"Case with ID '{case_id}' not found")

    case = app_state.case_map[case_id]
    related = app_state.engine.get_related_cases(case_id, min_confidence=0.35, limit=20)

    dim_info = {
        "city_total_cases": sum(1 for c in app_state.entities.cities if c.name == case.location.city),
        "crime_description": case.incident.crime_description,
        "crime_code": case.incident.crime_code,
        "crime_domain": case.incident.crime_domain,
    }

    return CaseDetailResponse(
        case=case,
        dimension_info=dim_info,
        related_cases_count=len(related),
    )


@router.get("/{case_id}/relationships", response_model=List[RelationshipExplanation])
def get_case_relationships(
    case_id: str,
    min_confidence: float = Query(0.35, ge=0.0, le=1.0),
    limit: int = Query(20, ge=1, le=100),
):
    if case_id not in app_state.case_map:
        raw_synth = intelligence_provider.get_raw_case(case_id)
        if raw_synth:
            results = []
            for other in intelligence_provider.get_cases():
                if other.case_id != raw_synth["case_id"]:
                    same_crime = (other.crime_type.lower() == (raw_synth.get("case", {}).get("crime_type") or "").lower())
                    same_loc = other.location and raw_synth.get("locations") and raw_synth.get("locations")[0].get("city", "").lower() in other.location.lower()
                    if same_crime or same_loc:
                        conf = 0.78 if (same_crime and same_loc) else 0.48
                        ev = []
                        if same_crime:
                            ev.append(f"Matching statutory crime type: {other.crime_type}")
                        if same_loc:
                            ev.append(f"Jurisdiction proximity in {other.location}")
                        results.append(RelationshipExplanation(
                            source_case=raw_synth["case_id"],
                            target_case=other.case_id,
                            relationship_type="similar_incident_profile",
                            confidence=conf,
                            category="HIGH" if conf >= 0.70 else "MODERATE",
                            evidence=ev,
                            score_breakdown=RelationshipScoreBreakdown(
                                crime_code_match=0.25 if same_crime else 0.0,
                                same_city=0.20 if same_loc else 0.0,
                            ),
                        ))
            return results[:limit]
        raise HTTPException(status_code=404, detail=f"Case with ID '{case_id}' not found")

    return app_state.engine.get_related_cases(case_id, min_confidence=min_confidence, limit=limit)


@router.get("/{case_id}/graph", response_model=GraphData)
def get_case_subgraph(
    case_id: str,
    max_related: int = Query(10, ge=1, le=50),
    min_confidence: float = Query(0.35, ge=0.0, le=1.0),
):
    if case_id not in app_state.case_map:
        raw_synth = intelligence_provider.get_raw_case(case_id)
        if raw_synth:
            # Build ego graph for synthetic case
            root_node = GraphNode(
                id=raw_synth["case_id"],
                label=raw_synth["case_id"],
                type="case",
                category="CASE",
                properties={"crime_type": raw_synth.get("case", {}).get("crime_type", "Unknown")},
            )
            return GraphData(nodes=[root_node], edges=[])
        raise HTTPException(status_code=404, detail=f"Case with ID '{case_id}' not found")

    related = app_state.engine.get_related_cases(case_id, min_confidence=min_confidence, limit=max_related)
    return app_state.graph_service.get_case_ego_graph(case_id, related, max_related=max_related)



@router.get("/{case_id}/relationship-debug/{target_case_id}", response_model=RelationshipDebugResponse)
def debug_case_relationship(case_id: str, target_case_id: str):
    if case_id not in app_state.case_map:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found")
    if target_case_id not in app_state.case_map:
        raise HTTPException(status_code=404, detail=f"Target Case '{target_case_id}' not found")

    case_a = app_state.case_map[case_id]
    case_b = app_state.case_map[target_case_id]
    engine = app_state.engine

    features = engine.extract_features(case_a, case_b)
    final_score, breakdown = engine.score_features(features)
    threshold = engine.thresholds.get("minimum_confidence_for_ui", 0.35)
    decision = "ACCEPT - Statistically Significant Profile Match" if final_score >= threshold else "REJECT - Below Confidence Threshold"

    from backend.app.services.relationship_explanation_service import RelationshipExplanationService
    explanation = RelationshipExplanationService.generate_explanation_bullets(features, case_a, case_b)

    cand_reasons = []
    if features.same_city:
        cand_reasons.append("same_city")
    if features.crime_code_match:
        cand_reasons.append("same_crime_code")
    if features.weapon_match:
        cand_reasons.append("same_weapon")

    return RelationshipDebugResponse(
        case_a_id=case_id,
        case_b_id=target_case_id,
        candidate_reasons=cand_reasons,
        features=features,
        weights=engine.weights,
        score_breakdown=breakdown.model_dump(),
        final_score=final_score,
        threshold=threshold,
        decision=decision,
        explanation=explanation,
    )

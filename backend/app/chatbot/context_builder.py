from typing import Dict, Any, List, Optional
from backend.app.chatbot.case_context_provider import CaseInvestigationContext


class ContextBuilder:
    """
    Constructs an authoritative, structured textual representation of a case
    for prompt injection into the Case Investigation Assistant.
    """

    @staticmethod
    def build_structured_context(ctx: CaseInvestigationContext) -> str:
        lines: List[str] = []
        lines.append("=" * 68)
        lines.append(f"CASE INVESTIGATION DOSSIER: {ctx.case_id}")
        lines.append("=" * 68)

        # 1. CASE INFORMATION
        lines.append("\n[CASE INFORMATION]")
        lines.append(f"- Case Identifier: {ctx.case_id}")
        lines.append(f"- Crime Type: {ctx.crime_type}")
        lines.append(f"- Current Status: {ctx.status}")
        if ctx.severity:
            lines.append(f"- Priority / Severity: {ctx.severity}")
        lines.append(f"- Incident Date: {ctx.incident_date or 'Not recorded'}")
        lines.append(f"- Incident Time: {ctx.incident_time or 'Not recorded'}")
        lines.append(f"- Formal Report Date: {ctx.reported_date or 'Not recorded'}")
        lines.append(f"- Police Station / Jurisdiction: {ctx.police_station or ctx.city or 'Not recorded'}")
        if ctx.investigating_unit:
            lines.append(f"- Investigating Unit: {ctx.investigating_unit}")
        if ctx.police_deployed is not None:
            lines.append(f"- Police Personnel Deployed: {ctx.police_deployed} officers")
        if ctx.city:
            lines.append(f"- Municipal Jurisdiction / City: {ctx.city}")

        # 2. CASE SUMMARY
        lines.append("\n[CASE SUMMARY]")
        lines.append(ctx.summary if ctx.summary else "No narrative summary provided in record.")

        # 3. PEOPLE & ROLES
        lines.append("\n[PEOPLE & ROLES]")
        if not ctx.people:
            lines.append("- No individual person records explicitly listed in this dataset.")
        else:
            for p in ctx.people:
                role = (p.get("role") or "Individual").upper()
                name = p.get("name") or "Unknown Identity"
                pid = p.get("person_id") or "N/A"
                age_str = f", Age: {p['age']}" if p.get("age") is not None else ""
                gender_str = f", Gender: {p['gender']}" if p.get("gender") else ""
                occ_str = f", Occupation: {p['occupation']}" if p.get("occupation") else ""
                notes = f" (Notes: {p['statement_summary']})" if p.get("statement_summary") else ""
                lines.append(f"- [{role}] {name} (ID: {pid}{age_str}{gender_str}{occ_str}){notes}")

        # 4. LOCATIONS
        lines.append("\n[LOCATIONS]")
        if not ctx.locations:
            lines.append(f"- Incident Location: {ctx.city or 'Unspecified'}")
        else:
            for loc in ctx.locations:
                lid = loc.get("location_id") or "N/A"
                name = loc.get("name") or "Unknown Location"
                role = loc.get("role") or "Locus"
                city = loc.get("city") or ctx.city or ""
                lines.append(f"- [{role.upper()}] {name} (ID: {lid}, City: {city})")

        # 5. WEAPONS
        lines.append("\n[WEAPONS]")
        if not ctx.weapons:
            lines.append("- No weapons recovered or recorded in the incident register.")
        else:
            for w in ctx.weapons:
                wid = w.get("weapon_id") or "N/A"
                wtype = w.get("type") or "Weapon"
                desc = w.get("description") or w.get("model") or "Recovered"
                rec = "Yes" if w.get("recovered") else "Not marked recovered / in report"
                lines.append(f"- {wtype} (ID: {wid}): {desc} [Recovered: {rec}]")

        # 6. VEHICLES
        lines.append("\n[VEHICLES]")
        if not ctx.vehicles:
            lines.append("- No vehicles documented in connection with this case.")
        else:
            for v in ctx.vehicles:
                vid = v.get("vehicle_id") or "N/A"
                reg = v.get("registration_number") or "No plate"
                model = v.get("make_model") or v.get("type") or "Vehicle"
                color = v.get("color") or ""
                role = v.get("role") or "Associated"
                lines.append(f"- [{role.upper()}] {color} {model} (Reg: {reg}, ID: {vid})")

        # 7. OBJECTS
        lines.append("\n[OBJECTS]")
        if not ctx.objects:
            lines.append("- No physical objects cataloged.")
        else:
            for obj in ctx.objects:
                oid = obj.get("object_id") or "N/A"
                desc = obj.get("description") or obj.get("type") or "Item"
                lines.append(f"- Object {oid}: {desc}")

        # 8. EVENTS & TIMELINE
        lines.append("\n[EVENTS & CHRONOLOGICAL TIMELINE]")
        if not ctx.timeline:
            lines.append("- Chronological events not individually itemized.")
        else:
            for idx, ev in enumerate(ctx.timeline, 1):
                eid = ev.get("event_id") or f"EVT-{idx}"
                t_disp = ev.get("time_display") or ev.get("timestamp") or "N/A"
                d_disp = ev.get("date_display") or ""
                title = ev.get("title") or "Event"
                desc = ev.get("description") or ""
                persons = ", ".join(ev.get("person_names", []))
                person_info = f" | Involving: {persons}" if persons else ""
                lines.append(f"{idx}. [{d_disp} {t_disp}] {title} (ID: {eid}){person_info}")
                if desc:
                    lines.append(f"   Details: {desc}")

        # 9. FORENSIC EVIDENCE
        lines.append("\n[FORENSIC EVIDENCE]")
        if not ctx.evidence:
            lines.append("- No forensic evidence entries attached.")
        else:
            for evi in ctx.evidence:
                eid = evi.get("evidence_id") or "N/A"
                etype = evi.get("type") or "Evidence"
                desc = evi.get("description") or ""
                coll = f" | Collected by: {evi['collected_by']}" if evi.get("collected_by") else ""
                cust = f" | Chain of custody: {evi['chain_of_custody']}" if evi.get("chain_of_custody") else ""
                lines.append(f"- [{etype.upper()}] {desc} (ID: {eid}){coll}{cust}")

        # 10. EXPLICIT RELATIONSHIPS (Facts in record)
        lines.append("\n[EXPLICIT RELATIONSHIPS (CASE FACTS)]")
        if not ctx.explicit_relationships:
            lines.append("- No explicit entity-to-entity relations annotated.")
        else:
            for rel in ctx.explicit_relationships:
                lines.append(f"- {rel.get('source')} --({rel.get('type')})--> {rel.get('target')}: {rel.get('explanation')}")

        # 11. DERIVED RELATIONSHIPS & RELATED CASES (System-Derived Analysis)
        lines.append("\n[SYSTEM-DERIVED RELATIONSHIPS & RELATED CASES (EMPIRICAL ANALYSIS)]")
        if not ctx.derived_relationships:
            lines.append("- No correlated incident profiles discovered above similarity threshold.")
        else:
            for r in ctx.derived_relationships[:4]:
                t_case = r.get("target_case")
                conf = int((r.get("confidence") or 0.0) * 100)
                cat = r.get("category") or "MATCH"
                ev_str = "; ".join(r.get("evidence", []))
                lines.append(f"- Related Case {t_case} [{conf}% similarity, Category: {cat}]: {ev_str}")

        lines.append("\n" + "=" * 68)
        return "\n".join(lines)

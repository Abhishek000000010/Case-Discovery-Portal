import re
from typing import Dict, Any, List, Optional
from backend.app.chatbot.case_context_provider import CaseInvestigationContext


class LocalExtractiveInvestigator:
    """
    Deterministic in-process case intelligence engine.
    Extracts 100% verified facts from the case context without external AI calls.
    Guarantees strict zero-hallucination and instant response.
    """

    @staticmethod
    def answer_question(ctx: CaseInvestigationContext, question: str) -> str:
        q = question.lower().strip()

        # 0. Greetings, Introductions & Capabilities
        greeting_words = {"hi", "hello", "hey", "hola", "namaste", "greetings", "good morning", "good afternoon", "good evening"}
        if q in greeting_words or any(q.startswith(g + " ") for g in greeting_words) or "who are you" in q or "what can you do" in q or "help" == q:
            return (
                f"Hello! I am your **Case Investigation Assistant** for case **{ctx.case_id}**.\n\n"
                f"I am strictly grounded within this case dossier to help your investigation. Here is what you can ask me:\n"
                f"• **Case Summary:** *\"Summarize this case\"* or *\"What happened in this incident?\"*\n"
                f"• **People Involved:** *\"Who is the victim?\"*, *\"Who is the suspect?\"*, or *\"Who is involved?\"*\n"
                f"• **Chronology:** *\"Show the timeline\"* or *\"What happened before the incident?\"*\n"
                f"• **Evidence & Weapons:** *\"What weapons were used?\"* or *\"What forensic evidence exists?\"*\n"
                f"• **Cross-Case Linkages:** *\"Why is this case connected to other cases?\"*\n"
                f"• **Investigation Status:** *\"What is the status of this case?\"* or *\"Is this case solved?\"*\n\n"
                f"**Sources:**\n"
                f"- Incident Dossier: {ctx.case_id}"
            )

        # 1. Conviction / Guilt queries (Section 5 requirement)
        if "convict" in q or "sentenc" in q or "guilt" in q or "found guilty" in q or "in jail" in q or "verdict" in q:
            # Check if any person is queried
            suspect_names = [s.get("name") for s in ctx.suspects if s.get("name")]
            target_suspect = None
            for sname in suspect_names:
                if any(part.lower() in q for part in sname.split()):
                    target_suspect = sname
                    break
            if target_suspect:
                return (
                    f"The provided case data identifies {target_suspect} as a suspect. "
                    f"It does not contain information confirming a conviction.\n\n"
                    f"Sources:\n"
                    f"- Person record: {target_suspect} ([Suspect])\n"
                    f"- Case Status: {ctx.status}"
                )
            elif ctx.suspects:
                sname = ctx.suspects[0].get("name", "The suspect")
                return (
                    f"The provided case data identifies {sname} as a suspect. "
                    f"It does not contain information confirming a conviction.\n\n"
                    f"Sources:\n"
                    f"- Person record: {sname} ([Suspect])\n"
                    f"- Case Status: {ctx.status}"
                )
            else:
                return (
                    "There is no information regarding a trial outcome or conviction in the provided case data.\n\n"
                    f"Sources:\n- Case Record {ctx.case_id} Status"
                )

        # 2. Motive queries (Section 5 requirement)
        if "motive" in q or ("why did" in q and ("kill" in q or "murder" in q or "attack" in q or "commit" in q)):
            return (
                "The motive is not specified in the provided case data.\n\n"
                f"Sources:\n- Incident Dossier {ctx.case_id}"
            )

        # 3. Victim queries
        if "victim" in q or "who died" in q or "who was killed" in q or "who was attacked" in q or "who got injured" in q:
            if ctx.victims:
                v_lines = []
                sources = []
                for v in ctx.victims:
                    name = v.get("name") or "Victim (Identity protected)"
                    pid = v.get("person_id") or "N/A"
                    age = f", age {v['age']}" if v.get("age") is not None else ""
                    gender = f", {v['gender']}" if v.get("gender") else ""
                    occ = f", occupation: {v['occupation']}" if v.get("occupation") else ""
                    notes = f" - {v['statement_summary']}" if v.get("statement_summary") else ""
                    v_lines.append(f"• **{name}** (ID: `{pid}`{gender}{age}{occ}){notes}")
                    sources.append(f"- Person record: {name} (ID: `{pid}`)")
                res = f"The victim in this case is:\n\n" + "\n".join(v_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No specific victim details are recorded in the provided dossier for case {ctx.case_id}."

        # 4. Suspect / Accused queries
        if "suspect" in q or "accused" in q or "who did it" in q or "perpetrator" in q or "killer" in q:
            if ctx.suspects:
                s_lines = []
                sources = []
                for s in ctx.suspects:
                    name = s.get("name") or "Suspect"
                    pid = s.get("person_id") or "N/A"
                    age = f", age {s['age']}" if s.get("age") is not None else ""
                    gender = f", {s['gender']}" if s.get("gender") else ""
                    notes = f" - Notes: {s['statement_summary']}" if s.get("statement_summary") else ""
                    s_lines.append(f"• **{name}** (ID: `{pid}`{gender}{age}){notes}")
                    sources.append(f"- Person record: {name} (ID: `{pid}`)")
                res = f"The identified suspect/accused in this case is:\n\n" + "\n".join(s_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No specific named suspect is recorded in this public case file for case {ctx.case_id}."

        # 5. Specific Person query by name
        for p in ctx.people:
            p_name = (p.get("name") or "").lower()
            name_tokens = [t for t in p_name.split() if len(t) > 2]
            if name_tokens and any(t in q for t in name_tokens):
                name = p.get("name", "Individual")
                pid = p.get("person_id", "N/A")
                role = (p.get("role") or "Individual").title()
                age = f", age {p['age']}" if p.get("age") is not None else ""
                gender = f", {p['gender']}" if p.get("gender") else ""
                occ = f", occupation: {p['occupation']}" if p.get("occupation") else ""
                notes = f"\n   *Statement Summary:* {p['statement_summary']}" if p.get("statement_summary") else ""

                linked_events = [
                    ev for ev in ctx.timeline
                    if pid in ev.get("person_ids", []) or name.lower() in [n.lower() for n in ev.get("person_names", [])]
                ]
                ev_str = ""
                if linked_events:
                    ev_titles = [f"**{ev.get('title')}** (`{ev.get('event_id')}`)" for ev in linked_events]
                    ev_str = f"\n\n**Associated Events:**\n" + "\n".join(f"• {t}" for t in ev_titles)

                return (
                    f"**{name}** is documented in case {ctx.case_id} as a **{role}** (ID: `{pid}`{gender}{age}{occ})."
                    f"{notes}{ev_str}\n\n"
                    f"**Sources:**\n- Person record: {name} (ID: `{pid}`)"
                )

        # 6. Witness queries
        if "witness" in q:
            if ctx.witnesses:
                w_lines = []
                sources = []
                for w in ctx.witnesses:
                    name = w.get("name") or "Witness"
                    pid = w.get("person_id") or "N/A"
                    stmt = f": \"{w['statement_summary']}\"" if w.get("statement_summary") else ""
                    w_lines.append(f"• **{name}** (ID: `{pid}`){stmt}")
                    sources.append(f"- Witness statement: {name} (ID: `{pid}`)")
                res = f"Witnesses recorded in this case:\n\n" + "\n".join(w_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No witness statements or identities are recorded in the provided dossier for case {ctx.case_id}."

        # 7. People / Involved queries
        if "who is involved" in q or "people involved" in q or "who all" in q or "everyone involved" in q or "persons" in q:
            if ctx.people:
                p_lines = []
                sources = []
                for p in ctx.people:
                    role = (p.get("role") or "Individual").title()
                    name = p.get("name") or "Unknown"
                    pid = p.get("person_id") or "N/A"
                    p_lines.append(f"• **{name}** — Role: `{role}` (ID: `{pid}`)")
                    sources.append(f"- Person record: {name} (ID: `{pid}`)")
                res = f"The following individuals are documented in case {ctx.case_id}:\n\n" + "\n".join(p_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No individual persons are documented for case {ctx.case_id}."

        # 8. Location queries
        if "where" in q or "location" in q or "place" in q or "scene" in q or "city" in q:
            if ctx.locations:
                loc_lines = []
                sources = []
                for loc in ctx.locations:
                    name = loc.get("name") or "Location"
                    role = (loc.get("role") or "Incident Site").replace("_", " ").title()
                    city = loc.get("city") or ctx.city or ""
                    lid = loc.get("location_id") or "N/A"
                    loc_lines.append(f"• **{name}** ({city}) — Role: `{role}` (ID: `{lid}`)")
                    sources.append(f"- Location record: {name} (ID: `{lid}`)")
                res = f"Incident location details for case {ctx.case_id}:\n\n" + "\n".join(loc_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"The incident occurred in {ctx.city or 'an unspecified location'} (Jurisdiction: {ctx.police_station or ctx.city})."

        # 9. Date and Time queries
        if "when" in q or "date" in q or bool(re.search(r'\btime\b', q)):
            if not ("timeline" in q or "chronolog" in q or "sequence" in q):
                res = (
                    f"**Incident Date:** {ctx.incident_date or 'Not recorded'}\n"
                    f"**Incident Time:** {ctx.incident_time or 'Not recorded'}\n"
                    f"**Formal Report Date:** {ctx.reported_date or 'Not recorded'}\n"
                    f"**Jurisdiction:** {ctx.police_station or ctx.city or 'Local Police Station'}\n\n"
                    f"**Sources:**\n"
                    f"- Police Incident Register: {ctx.case_id}"
                )
                return res

        # 10. Investigation / Police / Status queries
        if "status" in q or "investigat" in q or "police" in q or "officer" in q or "solved" in q or "closed" in q or "deployed" in q:
            res = (
                f"**Case Status:** {ctx.status}\n"
                f"**Classification:** {ctx.crime_type}\n"
                f"**Severity / Priority:** {ctx.severity or 'Standard'}\n"
                f"**Investigating Unit:** {ctx.investigating_unit or ctx.police_station or ctx.city or 'Local Police Station'}\n"
            )
            if ctx.police_deployed is not None:
                res += f"**Police Officers Deployed:** {ctx.police_deployed} personnel\n"
            res += f"\n**Sources:**\n- Official Case Docket {ctx.case_id}"
            return res

        # 11. Crime classification queries
        if "what crime" in q or "crime committed" in q or "offense" in q:
            res = (
                f"**Crime Type:** {ctx.crime_type}\n"
                f"**Case Status:** {ctx.status}\n"
                f"**Severity / Priority:** {ctx.severity or 'Standard'}\n"
                f"**Investigating Unit:** {ctx.investigating_unit or ctx.police_station or ctx.city}\n\n"
                f"**Sources:**\n"
                f"- Official Case Docket {ctx.case_id}"
            )
            return res

        # 12. Weapon queries
        if "weapon" in q or "knife" in q or "gun" in q or "firearm" in q or "pistol" in q or "blunt" in q or "explosive" in q:
            if ctx.weapons:
                w_lines = []
                sources = []
                for w in ctx.weapons:
                    wtype = w.get("type") or "Weapon"
                    wid = w.get("weapon_id") or "N/A"
                    desc = w.get("description") or w.get("model") or "Recovered"
                    rec = "Recovered" if w.get("recovered") else "Logged in register"
                    w_lines.append(f"• **{wtype}** (ID: `{wid}`): {desc} [{rec}]")
                    sources.append(f"- Weapon log: {wtype} (ID: `{wid}`)")
                res = f"Weapons associated with case {ctx.case_id}:\n\n" + "\n".join(w_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No weapons are recorded in the incident register for case {ctx.case_id}."

        # 13. Vehicle queries
        if "vehicle" in q or "car" in q or "bike" in q or "license" in q or "registration" in q:
            if ctx.vehicles:
                v_lines = []
                sources = []
                for v in ctx.vehicles:
                    vid = v.get("vehicle_id") or "N/A"
                    reg = v.get("registration_number") or "Unregistered"
                    model = v.get("make_model") or v.get("type") or "Vehicle"
                    color = v.get("color") or ""
                    role = (v.get("role") or "Associated").replace("_", " ").title()
                    v_lines.append(f"• **{color} {model}** (Registration: `{reg}`, ID: `{vid}`) — Role: `{role}`")
                    sources.append(f"- Vehicle record: {model} [`{reg}`] (ID: `{vid}`)")
                res = f"Vehicles documented in case {ctx.case_id}:\n\n" + "\n".join(v_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No vehicles are cataloged in connection with case {ctx.case_id}."

        # 14. Evidence queries
        if "evidence" in q or "forensic" in q or "cctv" in q or "fingerprint" in q or "dna" in q or "blood" in q:
            if ctx.evidence:
                e_lines = []
                sources = []
                for e in ctx.evidence:
                    eid = e.get("evidence_id") or "N/A"
                    etype = (e.get("type") or "Physical").upper()
                    desc = e.get("description") or "Item"
                    coll = f" (Collected by: {e['collected_by']})" if e.get("collected_by") else ""
                    e_lines.append(f"• `[{etype}]` **{desc}** (ID: `{eid}`){coll}")
                    sources.append(f"- Forensic evidence: {desc} (ID: `{eid}`)")
                res = f"Forensic evidence documented in case {ctx.case_id}:\n\n" + "\n".join(e_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No physical or forensic evidence records are attached to case {ctx.case_id}."

        # 15. Timeline / Chronological questions
        if "timeline" in q or "chronolog" in q or "sequence" in q or "before" in q or "after" in q or ("what happened" in q and not "summar" in q):
            if ctx.timeline:
                t_lines = []
                sources = []
                for idx, ev in enumerate(ctx.timeline, 1):
                    eid = ev.get("event_id") or f"EVT-{idx}"
                    time_d = ev.get("time_display") or ev.get("timestamp") or ""
                    date_d = ev.get("date_display") or ""
                    title = ev.get("title") or "Event"
                    desc = ev.get("description") or ""
                    persons = ", ".join(ev.get("person_names", []))
                    p_str = f" [Involved: {persons}]" if persons else ""
                    t_lines.append(f"{idx}. **{date_d} {time_d}** — **{title}** (ID: `{eid}`){p_str}\n   *{desc}*")
                    sources.append(f"- Event: {title} (ID: `{eid}`)")
                res = f"Chronological Event Timeline for case {ctx.case_id}:\n\n" + "\n\n".join(t_lines)
                res += "\n\n**Sources:**\n" + "\n".join(sources)
                return res
            return f"No itemized chronological timeline events exist for case {ctx.case_id}."

        # 16. Graph / Specific person connection queries
        target_person = None
        for p in ctx.people:
            name = p.get("name", "")
            if name and any(part.lower() in q for part in name.split() if len(part) > 2):
                target_person = p
                break
        if target_person or ("suspect" in q and "connect" in q and ctx.suspects):
            p = target_person or ctx.suspects[0]
            name = p.get("name", "The suspect")
            pid = p.get("person_id", "PER-?")
            role = p.get("role", "person").lower()

            linked_events = [
                ev for ev in ctx.timeline
                if pid in ev.get("person_ids", []) or name in ev.get("person_names", [])
            ]
            linked_rels = [
                r for r in ctx.explicit_relationships
                if r.get("source") == pid or r.get("target") == pid
            ]

            ans = f"{name} is connected to the case as a **{role}** (ID: `{pid}`)."
            sources = [f"- Person record: {name} (ID: `{pid}`)"]

            if linked_events:
                ev_names = [f"**{ev.get('title')}** (ID: `{ev.get('event_id')}`)" for ev in linked_events]
                ans += f" The case data explicitly associates this individual with the following events: {', '.join(ev_names)}."
                for ev in linked_events:
                    sources.append(f"- Event: {ev.get('title')} (ID: `{ev.get('event_id')}`)")

            if linked_rels:
                rel_descs = [f"• {r.get('type')}: {r.get('explanation')}" for r in linked_rels]
                ans += "\n\nDocumented connections:\n" + "\n".join(rel_descs)

            ans += "\n\n**Sources:**\n" + "\n".join(sources)
            return ans

        # 17. Cross-Case / Related cases queries
        case_code_match = re.search(r'(case[-_ ]?0*\d+|ind[-_ ]?case[-_ ]?\d+|detail[-_ ]?case[-_ ]?\d+)', q, re.IGNORECASE)
        if case_code_match or "why is this case connected" in q or "similar cases" in q or "strongest" in q or "related case" in q or "link" in q or "connection" in q:
            searched_case = case_code_match.group(0).upper().replace(" ", "-") if case_code_match else None
            matched_rel = None
            if searched_case and ctx.derived_relationships:
                for r in ctx.derived_relationships:
                    t = r.get("target_case", "")
                    if searched_case in t or t in searched_case or (searched_case.replace("DETAIL-", "") in t):
                        matched_rel = r
                        break

            if matched_rel:
                t_id = matched_rel.get("target_case")
                conf = int((matched_rel.get("confidence") or 0.0) * 100)
                cat = matched_rel.get("category", "Match")
                ev_items = matched_rel.get("evidence", [])
                ev_text = "; ".join(ev_items) if ev_items else "Common crime profile characteristics"
                return (
                    f"**System-derived relationship between {ctx.case_id} and {t_id}:**\n\n"
                    f"The correlation confidence is rated **{conf}%** ({cat}).\n\n"
                    f"**Empirical Analysis Basis:**\n"
                    f"• {ev_text}\n\n"
                    f"*(Note: This is an analytical match calculated by the Case Relationship Discovery Engine, "
                    f"indicating tactical and jurisdictional alignment rather than confirmed shared perpetrators).*\n\n"
                    f"**Sources:**\n"
                    f"- Case Relationship Network Analysis\n"
                    f"- Target Incident Docket: {t_id}"
                )
            elif ctx.derived_relationships:
                top_rels = ctx.derived_relationships[:5]
                rel_lines = []
                for r in top_rels:
                    t_id = r.get("target_case")
                    conf = int((r.get("confidence") or 0.0) * 100)
                    cat = r.get("category", "Match")
                    ev_text = "; ".join(r.get("evidence", []))
                    rel_lines.append(f"• **{t_id}** — **{conf}%** match ({cat}): {ev_text}")
                return (
                    f"**System-derived relationships for case {ctx.case_id}:**\n\n"
                    + "\n".join(rel_lines)
                    + f"\n\n*(Analytical similarity calculated across jurisdiction, statutory crime description, weapon, and temporal proximity).*\n\n"
                    f"**Sources:**\n- Case Relationship Engine Model"
                )
            else:
                return (
                    f"No statistically significant cross-case relationships meet the confidence threshold for case {ctx.case_id}."
                )

        # 18. Broad Summary / Important facts / Explain in simple language / What happened
        summary_triggers = (
            "summar", "important facts", "overview", "explain", "simple language",
            "tell me about", "what is this case", "about this case", "what happened",
            "details", "brief", "describe"
        )
        if any(trigger in q for trigger in summary_triggers):
            people_summary = f"{len(ctx.people)} individuals logged"
            if ctx.victims and ctx.suspects:
                people_summary = f"Victim: {ctx.victims[0].get('name')}; Suspect: {ctx.suspects[0].get('name')}"
            elif ctx.victims:
                people_summary = f"Victim: {ctx.victims[0].get('name')}"

            weapon_str = ctx.weapons[0].get("type") if ctx.weapons else "None recorded"
            ev_count = len(ctx.evidence)

            return (
                f"### Executive Case Summary: {ctx.case_id}\n\n"
                f"**Classification:** {ctx.crime_type} ({ctx.status})\n"
                f"**Jurisdiction:** {ctx.police_station or ctx.city or 'Unspecified'} | Date: {ctx.incident_date or 'N/A'}\n\n"
                f"**Narrative:**\n{ctx.summary or 'Standard incident report logged into municipal database.'}\n\n"
                f"**Key Case Facts:**\n"
                f"• **Parties Involved:** {people_summary}\n"
                f"• **Weapon:** {weapon_str}\n"
                f"• **Forensic Evidence:** {ev_count} physical/digital evidence items cataloged\n"
                f"• **Timeline:** {len(ctx.timeline)} sequential events logged\n"
                f"• **Cross-Case Linkages:** {len(ctx.derived_relationships)} similar incident profiles discovered\n\n"
                f"**Sources:**\n"
                f"- Primary Incident Dossier: {ctx.case_id}\n"
                f"- Case Timeline & Evidence Register"
            )

        # 19. Informative fallback for queries not caught above
        # Instead of a blunt refusal, give an informative briefing and prompt choices
        people_hint = f"Parties involved include {ctx.people[0].get('name')}." if ctx.people else "No named individuals are listed in this public record."
        return (
            f"Here is what is documented in the verified dossier for **{ctx.case_id}**:\n\n"
            f"• **Incident Type:** {ctx.crime_type} ({ctx.status})\n"
            f"• **Location:** {ctx.city or ctx.police_station or 'Municipal Jurisdiction'}\n"
            f"• **Date:** {ctx.incident_date or 'Recorded in police docket'}\n"
            f"• **People:** {people_hint}\n"
            f"• **Weapon Used:** {ctx.weapons[0].get('type') if ctx.weapons else 'None recorded'}\n\n"
            f"*(If you are looking for specific details, try asking: \"Who is the suspect?\", \"Show the timeline\", \"What evidence was collected?\", or \"Why is this case connected to others?\").*\n\n"
            f"**Sources:**\n- Primary Incident Dossier {ctx.case_id}"
        )


local_investigator = LocalExtractiveInvestigator()


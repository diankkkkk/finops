"""Output-scrubbing tests — what reaches the customer's screen, and what cannot.

``customer_visible`` is the whole rendering decision: the ``<say>`` content, scrubbed, and nothing at all
for a turn that carried no tag. ``strip_thought`` is the second pass over tagged content, for reasoning
that lands inside the tag despite the instruction; these lock it on the realistic leak shapes so it cannot
silently regress. Internal machinery reaching an applicant is a privacy violation, not a cosmetic bug.
"""
from __future__ import annotations

import re

from kyc.scrub_output import DECISION_RE, customer_visible, extract_say, strip_thought


def test_an_untagged_turn_shows_the_customer_nothing():
    """A turn that marked no customer-facing text shows none. The register a model narrates in takes shapes
    nobody enumerated in advance, so filtering an untagged turn always trails the newest phrasing — this
    one reached a live applicant. Silence needs no list of what to look for."""
    leak = ("She said her income is her salary as a consultant. But then why did she provide an ownership "
            "structure? Perhaps this is actually a PERSONAL account after all. Given the ambiguity, I "
            "should make a judgment call.")
    assert customer_visible(leak) == ""


def test_a_tagged_turn_shows_exactly_what_was_tagged():
    content = ("Reasoning: she has not answered the account-type question, so I will ask again.\n"
               "<say>Thanks Elena! Just to confirm — is this a personal or a business account?</say>")
    assert customer_visible(content) == ("Thanks Elena! Just to confirm — is this a personal or a "
                                         "business account?")


def test_machine_artifacts_inside_the_tag_are_still_scrubbed():
    """The tag says what was MEANT for the customer; it does not make the content safe on its own. A leaked
    Thought: block, verdict JSON or code fence is a SHAPE no customer message contains, so removing it can
    never remove customer copy."""
    out = customer_visible("<say>One moment Elena. Thought: the wealth lane requires EDD.</say>")
    assert "Elena" in out and "wealth lane" not in out and "EDD" not in out
    out = customer_visible('<say>All set. ```{"compliant": false, "block_reasons": ["x"]}```</say>')
    assert out == "All set."


def test_ordinary_customer_copy_inside_the_tag_is_not_deleted():
    """The phrase list is a set of guesses at how reasoning is worded, so it matches ordinary English too.
    Applied to text the model marked as the customer's message it deletes the message — the first case here
    is the MANDATORY re-upload request, and an applicant who receives a blank turn has nothing to respond to
    and the conversation deadlocks. Guessing is only worth its false positives on UNTAGGED text, where the
    alternative is showing reasoning verbatim."""
    for said in ("I need to ask you to upload a clearer photo of your passport.",
                 "Sorry Elena, the scan came out blurry. I need to ask for a clearer photo.",
                 "Thanks! Now I have your details. Could you upload a recent utility bill?"):
        assert customer_visible(f"<say>{said}</say>") == said


def test_headsup_then_thought_keeps_only_headsup():
    # Rule-1 ordering: warm heads-up sentence first, then the (stripped) Thought.
    text = ("Thanks Sanne, one moment while I check a few things.\n\n"
            "Thought: the wealth lane requires EDD and I must escalate this case.")
    out = strip_thought(text)
    assert "Sanne" in out
    assert "wealth lane" not in out and "escalate" not in out and "Thought" not in out


def test_sentence_level_toolname_leak_removed():
    text = ("Your identity is confirmed. The sanctions_check came back with no matches. "
            "Could you tell me a bit about your business?")
    out = strip_thought(text)
    assert "sanctions_check" not in out
    assert "identity is confirmed" in out and "business" in out


def test_fenced_compliance_verdict_stripped():
    text = ('All set!\n```json\n{"compliant": false, "block_reasons": ["x"]}\n```\nWelcome aboard.')
    out = strip_thought(text)
    assert "compliant" not in out and "block_reasons" not in out
    assert "All set" in out and "Welcome aboard" in out


def test_lane_and_routing_language_removed():
    text = ("Because you're in the corporate lane this will be routed to a compliance analyst. "
            "I'll be in touch soon with next steps.")
    out = strip_thought(text)
    assert "corporate lane" not in out and "routed to" not in out
    assert "next steps" in out


def test_decision_block_regex_strips_tag():
    text = ('Welcome aboard! <decision>{"recommendation":"onboard","confidence_score":0.9}</decision>')
    assert DECISION_RE.sub("", text).strip() == "Welcome aboard!"


def test_inline_appended_thought_stripped():
    # the real leak seen live: a "Thought:" appended mid-message after the customer-facing sentence
    text = ("Perfect, your identity is now verified. Let me run a few quick background checks — this "
            "will only take a moment. Thought: Running all the screening tools for Jordan Walker and NL.")
    out = strip_thought(text)
    assert "Thought" not in out and "screening tools" not in out and "Jordan Walker" not in out
    assert "identity is now verified" in out and "background checks" in out


def test_third_person_self_narration_stripped():
    # the real corporate-lane leak: the agent narrates ABOUT the customer in the 3rd person +
    # what it still needs — internal reasoning that reached the customer (Rule-2/4 violation).
    text = ("Perfect, your address is confirmed. However, I still need Thomas to answer my question "
            "about the remaining 40% ownership. He hasn't provided that information yet. I asked him "
            "who holds the remaining 40% but he uploaded the utility bill instead of answering. "
            "Could you tell me who holds the remaining 40% of the shares?")
    out = strip_thought(text)
    assert "still need Thomas" not in out and "hasn't provided" not in out
    assert "I asked him" not in out and "instead of answering" not in out
    assert "address is confirmed" in out and "who holds the remaining 40%" in out


def test_instruction_quoting_and_master_data_framing_stripped():
    # quoting the prompt / out-of-character "real-world scenario" + "master data" framing leaked live.
    text = ("Thank you. In a real-world scenario, this would mean either this is a completely new "
            "prospect not yet in the customer master, since the instructions say a new customer is "
            "not in the master data yet, or there's an issue. Could you confirm the company name?")
    out = strip_thought(text)
    assert "real-world scenario" not in out and "customer master" not in out
    assert "the instructions say" not in out and "master data" not in out
    assert "confirm the company name" in out


def test_planning_checklist_stripped_keeps_the_real_question():
    # the second live corporate leak: a first-person to-do checklist embedded before the real
    # question. The checklist must go; the warm question to the customer must stay.
    text = ("Address is verified. Now I need to continue with corporate due diligence. I still need to:\n"
            "1. Ask about the company's business activities and source of funds\n"
            "2. Perfect, Thomas – your address is confirmed. Now, to complete the picture for Meridian "
            "Trade Partners, could you tell me what the company does and where its operating funds come from?")
    out = strip_thought(text)
    assert "I still need to" not in out and "continue with corporate due diligence" not in out
    assert "could you tell me what the company does" in out


def test_let_me_run_screening_self_talk_stripped():
    text = ("Thank you, Thomas — that's very clear. Let me run screening on Sofia Klein and the "
            "company name now. This will only take a moment.")
    out = strip_thought(text)
    assert "run screening on" not in out and "Sofia Klein" not in out
    assert "only take a moment" in out


def test_clean_second_person_message_untouched():
    # 2nd-person, warm copy that resembles the leaks but is legitimate — must NOT be stripped.
    text = ("Thank you, that's really helpful. You mentioned you're a director — could you confirm "
            "your date of birth so I can finish setting things up? I'll just run a couple of quick "
            "checks and it'll only take a moment.")
    assert strip_thought(text) == text


def test_say_tag_is_the_only_thing_extracted():
    # the STRUCTURAL guardrail: reasoning/checklists OUTSIDE <say> never reach the customer, by
    # construction. Only the say-content is returned — no pattern-matching needed.
    text = ("I still need to collect the ownership structure and screen the company. The firm isn't "
            "in our master data, which is normal for a new prospect.\n"
            "<say>Thank you, Thomas — could you tell me who owns the remaining 40% of the company?</say>")
    said = extract_say(text)
    assert said == "Thank you, Thomas — could you tell me who owns the remaining 40% of the company?"
    # and nothing from the reasoning survived
    assert "still need" not in said and "master data" not in said


def test_no_say_tag_returns_none_falls_back_to_scrub():
    text = "Perfect, your identity is verified. Let me just run a couple of quick checks."
    assert extract_say(text) is None            # caller then falls back to strip_thought


def test_say_content_still_scrubbed_belt_and_suspenders():
    # even if a leak sneaks INSIDE <say>, strip_thought (applied after extract_say) still nets it.
    text = "<say>Your identity is verified. The sanctions_check came back clear. Thanks!</say>"
    said = extract_say(text)
    assert strip_thought(said) == "Your identity is verified. Thanks!"


def test_decision_block_stays_outside_say_and_parses():
    # the final turn: customer text inside <say>, decision JSON outside — both extract correctly.
    text = ('<say>Wonderful news — your account is all set. Welcome aboard!</say>\n'
            '<decision>{"recommendation":"onboard","confidence_score":0.9,"risk_rating":"low"}</decision>')
    assert extract_say(text) == "Wonderful news — your account is all set. Welcome aboard!"
    import json
    m = re.search(r"<decision>(.*?)</decision>", text, re.S)
    assert json.loads(m.group(1))["recommendation"] == "onboard"


def test_clean_customer_message_untouched():
    text = ("Thank you, that's really helpful. Could you confirm your date of birth so I can "
            "finish setting things up?")
    assert strip_thought(text) == text


# ── a tag the model MENTIONS must not swallow the tag it later emits ──────────────────────────────
# Observed live (KYC-0c4c87806edc): the agent planned its close in prose that named each tag in
# backticks, then emitted the real blocks. A reader starting at the first mention captured the prose, so
# the decision was unparseable and NOTHING was recorded for a corporate applicant who had been told a
# specialist would call — and the customer-facing extraction displayed the planning checklist. One flaw,
# both halves: the record and the customer.
_PLANNING_THEN_BLOCKS = (
    "Now I need to:\n"
    "1. Provide a warm closing message to Thomas inside `<say>`\n"
    "2. Emit the `<decision>` block with recommendation: \"escalate\"\n"
    "3. Emit the `<ownership>` block with the two beneficial owners\n\n"
    "<say>Thank you for your time today, Thomas. A specialist will review your application.</say>\n\n"
    '<decision>{"recommendation": "escalate", "confidence_score": 0.75, "risk_rating": "low", '
    '"evidence_summary": "Corporate application."}</decision>\n'
    '<ownership>{"beneficial_owners": [{"full_name": "Thomas Berger", "ownership_percentage": 60, '
    '"control_type": "direct"}, {"full_name": "Sofia Klein", "ownership_percentage": 40, '
    '"control_type": "direct"}], "nominee_involved": false, "intermediate_layers": 0}</ownership>')


def test_a_mentioned_say_tag_does_not_leak_the_planning_text_to_the_customer():
    """The <say> guardrail claims leaked reasoning cannot reach the customer BY CONSTRUCTION. That holds
    only if the extraction cannot be fooled about where the tag starts: reading from the first mention
    hands the customer the very checklist the tag exists to withhold."""
    seen = customer_visible(_PLANNING_THEN_BLOCKS)
    assert seen == "Thank you for your time today, Thomas. A specialist will review your application."
    for leak in ("Emit the", "I need to", "escalate", "beneficial owners"):
        assert leak not in seen, f"the customer was shown internal planning: {leak!r} in {seen!r}"


def test_a_mentioned_decision_tag_does_not_stop_the_verdict_being_recorded():
    from kyc.agent.chat_graph import extract_decision

    d = extract_decision(_PLANNING_THEN_BLOCKS)
    assert d is not None, "the verdict was lost — nothing would be recorded for this applicant"
    assert d["recommendation"] == "escalate"


def test_a_mentioned_ownership_tag_does_not_lose_the_beneficial_owners():
    from kyc.agent.chat_graph import extract_ownership

    o = extract_ownership(_PLANNING_THEN_BLOCKS)
    assert o is not None, "the ownership block was lost — no audit trail for a corporate customer"
    assert [b["full_name"] for b in o["beneficial_owners"]] == ["Thomas Berger", "Sofia Klein"]


def test_the_rule_holds_however_the_mention_is_decorated():
    """The fix must not depend on WHY the tag was mentioned. Backticks were what happened; quotes, bold
    and a bare mention are the same defect, and a reader that strips backticks specifically would pass
    this file's first case and fail the rest."""
    from kyc.agent.chat_graph import extract_decision

    for mention in ('`<decision>`', '"<decision>"', '**<decision>**', 'the <decision> block',
                    "'<decision>'"):
        text = (f"I will now emit {mention} to close the case.\n"
                '<decision>{"recommendation": "reject", "confidence_score": 0.9}</decision>')
        d = extract_decision(text)
        assert d is not None and d["recommendation"] == "reject", f"broken for mention {mention!r}"


def test_a_corrected_block_supersedes_the_first_one():
    """A model that emits the block twice has corrected itself, and the correction stands — the same rule
    as a re-run tool result superseding its earlier attempt."""
    from kyc.agent.chat_graph import extract_decision

    text = ('<decision>{"recommendation": "onboard"}</decision>\n'
            'Actually, the lane requires a human.\n'
            '<decision>{"recommendation": "escalate"}</decision>')
    assert extract_decision(text)["recommendation"] == "escalate"


def test_a_tag_that_is_only_mentioned_yields_nothing():
    """Fail-closed: prose naming a tag is not a block. A reader that invents one from a mention would
    fabricate a verdict."""
    from kyc.agent.chat_graph import extract_decision, extract_ownership

    text = "I should emit the `<decision>` block and the `<ownership>` block next."
    assert extract_decision(text) is None
    assert extract_ownership(text) is None
    assert extract_say(text) is None

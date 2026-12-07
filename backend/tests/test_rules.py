import pytest

from app.rules import analyse_request, apply_client_reply, collect_questions, quote_is_verifiable, score_items
from app.schemas import ProjectType, Status


def by_key(items, key):
    return [item for item in items if item.key == key]


def analyse(text, kind=ProjectType.auto):
    project_type, items, quote_gate = analyse_request(text, kind)
    return project_type, items, quote_gate


def test_vague_website_example_has_confirmed_deliverable_and_unclear_terms():
    _, items, _ = analyse("Build a modern website quickly.")
    website = next(item for item in items if item.label == "Website")
    modern = next(item for item in items if item.kind == "vague" and "modern" in item.label)
    quickly = next(item for item in items if item.kind == "vague" and "quickly" in item.label)
    assert website.status == Status.confirmed
    assert modern.status == Status.unclear
    assert quickly.status == Status.unclear
    assert modern.quote == "modern"
    assert quickly.quote == "quickly"


def test_negated_payment_gateway_is_flagged_not_confirmed():
    _, items, _ = analyse("Build an online store. I do not want a payment gateway.")
    gateway = next(item for item in items if item.label == "Payment gateway")
    assert gateway.status == Status.unclear
    assert gateway.suggested_reading == "excluded"
    assert any(flag.type == "negation" for flag in gateway.flags)


def test_conflicting_dates_are_both_flagged():
    _, items, _ = analyse("We can launch on 15 December, or maybe end of January if content is late.")
    dates = by_key(items, "deadline")
    numeric_dates = [item for item in dates if item.kind == "number"]
    assert len(numeric_dates) == 2
    assert all(item.status == Status.unclear for item in numeric_dates)
    assert all(any(flag.type == "conflict" for flag in item.flags) for item in numeric_dates)


def test_hedged_feature_is_unclear():
    _, items, _ = analyse("Add a newsletter if the budget allows.")
    newsletter = next(item for item in items if item.label == "Newsletter")
    assert newsletter.status == Status.unclear
    assert any(flag.type == "condition" for flag in newsletter.flags)


def test_conflicting_page_counts_are_detected():
    _, items, _ = analyse("Make it 3 pages only. 5 pages would be better.")
    pages = [item for item in items if item.key == "pages" and item.kind == "number"]
    assert len(pages) == 2
    assert all(item.status == Status.unclear for item in pages)


def test_website_checklist_adds_missing_content_owner_and_done():
    _, items, _ = analyse("Build a website with 4 pages.", ProjectType.website)
    assert any(item.key == "content" and item.status == Status.missing for item in items)
    assert any(item.key == "done" and item.status == Status.missing for item in items)


def test_project_type_auto_detects_app():
    kind, _, _ = analyse("Build an Android mobile app.")
    assert kind == ProjectType.app


def test_design_checklist_is_selected_when_explicit():
    kind, items, _ = analyse("Create a logo.", ProjectType.design)
    assert kind == ProjectType.design
    assert any(item.key == "brand" and item.status == Status.missing for item in items)


def test_content_checklist_is_selected_when_explicit():
    _, items, _ = analyse("Write a blog article.", ProjectType.content)
    assert any(item.key == "audience" and item.status == Status.missing for item in items)


def test_mixed_hinglish_negation_is_flagged():
    _, items, _ = analyse("Mujhe ek online store banana hai. Payment gateway nahi chahiye.")
    gateway = next(item for item in items if item.label == "Payment gateway")
    assert gateway.status == Status.unclear
    assert any(flag.type == "negation" for flag in gateway.flags)


def test_quote_verification_rejects_invented_quote():
    assert quote_is_verifiable("Build a modern website.", "modern website")
    assert not quote_is_verifiable("Build a modern website.", "premium website")


def test_score_is_high_when_most_items_undecided():
    _, items, _ = analyse("Build a modern website quickly.")
    score = score_items(items)
    assert score.total > 0
    assert score.undecided > score.confirmed
    assert score.risk in {"Medium", "High"}


def test_questions_are_deduplicated_by_question_key():
    _, items, _ = analyse("Build a modern website quickly.")
    questions = collect_questions(items)
    keys = [question.key for question in questions]
    assert len(keys) == len(set(keys))


def test_store_without_gateway_adds_payment_path_question():
    _, items, _ = analyse("Build an online store. I do not want a payment gateway.")
    assert any(item.key == "paymethod" and item.status == Status.missing for item in items)


def test_store_with_payment_method_does_not_ask_how_to_pay():
    _, items, _ = analyse("Build an online store with UPI and cash on delivery.")
    assert not any(item.key == "paymethod" and item.status == Status.missing for item in items)


def test_multiple_budget_values_are_flagged():
    _, items, _ = analyse("Budget is ₹30,000 or ₹50,000 depending on features.")
    budgets = [item for item in items if item.key == "budget" and item.kind == "number"]
    assert len(budgets) == 2
    assert all(any(flag.type == "conflict" for flag in item.flags) for item in budgets)


def test_reply_loop_updates_deadline_from_verified_reply_quote():
    kind, items, _ = analyse("Build a website quickly.")
    updated, before, after, changes, matched, message = apply_client_reply(
        "Build a website quickly.", kind, items, "Launch on 20 December."
    )
    deadline = next(item for item in updated if item.key == "deadline")
    assert deadline.status == Status.confirmed
    assert deadline.source == "Client reply"
    assert deadline.quote == "20 December"
    assert matched == 1
    assert after.undecided < before.undecided


def test_hedged_reply_does_not_auto_confirm():
    kind, items, _ = analyse("Build a website quickly.")
    updated, _, _, _, matched, _ = apply_client_reply(
        "Build a website quickly.", kind, items, "Maybe launch on 20 December."
    )
    deadline = next(item for item in updated if item.key == "deadline")
    assert deadline.status == Status.unclear
    assert matched == 0


def test_reply_loop_matches_product_count():
    kind, items, _ = analyse("Build an online store.")
    updated, _, _, _, matched, _ = apply_client_reply(
        "Build an online store.", kind, items, "The store will have 40 products."
    )
    products = next(item for item in updated if item.key == "products")
    assert products.status == Status.confirmed
    assert products.quote == "40 products"
    assert matched == 1


def test_number_words_normalize_for_conflict_detection():
    _, items, _ = analyse("Make it three pages, but five pages would be better.")
    pages = [item for item in items if item.key == "pages" and item.kind == "number"]
    assert len(pages) == 2
    assert all(item.status == Status.unclear for item in pages)


def test_unrelated_previous_sentence_negation_does_not_flag_next_feature():
    _, items, _ = analyse("I do not want a logo. Build a website with a contact form.")
    contact = next(item for item in items if item.label == "Contact form")
    assert contact.status == Status.confirmed


def test_ambiguous_feature_is_not_auto_confirmed():
    _, items, _ = analyse("Maybe add a chatbot.")
    chatbot = next(item for item in items if item.label == "Chat")
    assert chatbot.status == Status.unclear
    assert chatbot.flags

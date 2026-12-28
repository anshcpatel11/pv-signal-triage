from scripts.eval_judge import binary_metrics, on_label, term_baseline, three_class


def test_on_label_and_three_class():
    assert on_label("labeled") and on_label("related_term") and on_label("related_term_labeled")
    assert not on_label("not_labeled")
    assert three_class("related_term_labeled") == "related_term"


def test_term_baseline_ignores_contraindications():
    secs = {"contraindications": "patients with hyperglycemia", "adverse_reactions": "Nausea and rash."}
    assert not term_baseline("hyperglycemia; blood glucose", secs)
    assert term_baseline("rash; hives", secs)


def test_binary_metrics_counts():
    rows = [{"owner_label": "labeled", "x": True}, {"owner_label": "not_labeled", "x": True},
            {"owner_label": "related_term", "x": False}, {"owner_label": "not_labeled", "x": False}]
    m = binary_metrics(rows, "x")
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 1)
    assert m["accuracy"] == 0.5 and m["precision"] == 0.5 and m["recall"] == 0.5

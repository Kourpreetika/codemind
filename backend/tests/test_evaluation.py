from app.evaluation.runner import run_gold_evaluation


async def test_gold_retrieval_answers_every_labeled_question() -> None:
    report = await run_gold_evaluation()
    assert report.passed
    assert report.correct == 4
    assert report.total == 4
    by_question = {item.question: item for item in report.results}
    assert by_question["load_users"].actual_symbol == "load_users"
    assert by_question["retrieve account records"].actual_symbol == "load_users"
    assert by_question["How does the payment retry work?"].actual_symbol is None

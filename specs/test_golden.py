from assertions import expect


def test_golden_answer(ask, golden, pytestconfig):
    reply = ask(golden.question)
    expect(reply).to_answer(golden.answer)
    if not pytestconfig.getoption("--answers-only"):
        expect(reply).to_have_evidence(golden.question)

from agent import rules
from agent.schemas import ActionType as A
from agent.schemas import AuthorityStatus as S
from agent.schemas import Decision as D


def base(**kw):
    d = dict(journey="J1_BEREAVEMENT", notifier_role="EXECUTOR", authority=S.VERIFIED,
             death_verified=True, sole_balance_pence=1_000_000, has_joint_with_notifier=False,
             grant_verified=False, non_uk_id=False)
    d.update(kw)
    return rules.RuleInput(**d)


def test_small_estate_released():
    r = rules.decide(base())
    assert r.decision == D.RELEASE_WITHOUT_GRANT
    assert r.release_amount_pence == 1_000_000


def test_large_estate_needs_grant():
    assert rules.decide(base(sole_balance_pence=9_000_000)).decision == D.REQUEST_GRANT


def test_mismatch_always_refers_to_fraud():
    assert rules.decide(base(authority=S.MISMATCH)).decision == D.REFER_FRAUD


def test_wrong_lpa_type_rejected():
    r = rules.decide(base(journey="J2_POWER_OF_ATTORNEY", authority=S.WRONG_TYPE))
    assert r.decision == D.REJECT_AUTHORITY


def test_joint_account_never_frozen():
    r = rules.decide(base(has_joint_with_notifier=True))
    assert r.decision == D.SURVIVOR_TRANSFER and A.HOLD_SOLE_ACCOUNTS not in r.actions


def test_essential_payment_over_cap_is_invalid():
    payee = {"name": "Ashgrove Funeral Care (fictional)"}
    req = {"payee_id": "PAY-1", "amount_pence": 900_000}
    assert not rules.essential_request_valid(req, {"INVOICE_FUNERAL"}, payee, {"PAY-1"})
    req["amount_pence"] = 500_000
    assert rules.essential_request_valid(req, {"INVOICE_FUNERAL"}, payee, {"PAY-1"})

"""`/me` and `/settings` (L0). Settings live in `account.settings` plus `account.exam_date`."""

from fastapi import APIRouter

from castudy.api.auth import me_for
from castudy.api.deps import CurrentAccount, Db, Today
from castudy.api.problems import not_found
from castudy.api.schemas import Me, StudySettings
from castudy.db.models import Account

router = APIRouter(tags=["session"])


def load_settings(account: Account) -> StudySettings:
    return StudySettings.model_validate({**account.settings, "exam_date": account.exam_date})


def _account(db: Db, principal: CurrentAccount) -> Account:
    account = db.get(Account, principal.id)
    if account is None:
        raise not_found("account", principal.id)
    return account


@router.get("/me", response_model=Me)
def get_me(db: Db, principal: CurrentAccount, today: Today) -> Me:
    return me_for(_account(db, principal), principal.csrf_token, today)


@router.get("/settings", response_model=StudySettings)
def get_study_settings(db: Db, principal: CurrentAccount) -> StudySettings:
    return load_settings(_account(db, principal))


@router.put("/settings", response_model=StudySettings)
def put_study_settings(body: StudySettings, db: Db, principal: CurrentAccount) -> StudySettings:
    account = _account(db, principal)
    account.exam_date = body.exam_date
    account.settings = body.model_dump(mode="json", exclude={"exam_date"})
    db.commit()
    return load_settings(account)

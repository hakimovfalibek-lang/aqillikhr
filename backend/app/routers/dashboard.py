from fastapi import APIRouter

from ..audit import plain
from ..deps import Ctx, require
from ..services import dashboard

router = APIRouter(tags=["Boshqaruv paneli"])


@router.get("/dashboard")
def get_dashboard(ctx: Ctx = require("dashboard.view")) -> dict:
    return plain(dashboard.build(ctx))

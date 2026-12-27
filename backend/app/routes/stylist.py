from fastapi import APIRouter

from app.schemas.stylist import OutfitRead, OutfitRequest
from app.services import stylist
from app.services.wardrobe import wardrobe
from core.dependencies import CurrentUser, DbSession

router = APIRouter(prefix="/stylist", tags=["AI Stylist"])


@router.post(
    "/outfit",
    response_model=OutfitRead,
    summary="Put together an outfit from the catalog for an occasion and budget",
)
async def suggest_outfit(payload: OutfitRequest, user: CurrentUser, db: DbSession) -> OutfitRead:
    owned = [
        await wardrobe.owned(db, user.id, item_id)
        for item_id in dict.fromkeys(payload.wardrobe_item_ids)
    ]
    return await stylist.suggest(db, payload, owned)

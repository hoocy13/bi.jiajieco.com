from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, require_permission
from app.models.user import User
from app.schemas.common import ok
from app.services import annual_match as service

router = APIRouter(prefix='/annual-match', tags=['annual-match'], dependencies=[Depends(require_permission('system.users.manage'))])
Mode = Literal['real', 'demo']


class Player(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=30)
    present: bool
    roles: list[str] = Field(max_length=5)
    fill: bool
    department: str = Field(default="", max_length=50)
    highest_rank: str = Field(default="", max_length=30)
    strength_rank: str = Field(default="", max_length=30)
    note: str = Field(default="", max_length=200)


class BanGame(BaseModel):
    game: int = Field(ge=1, le=5)
    red: list[str] = Field(default_factory=list, max_length=10)
    blue: list[str] = Field(default_factory=list, max_length=10)


class Performance(BaseModel):
    player_id: str
    hero: str = Field(min_length=1, max_length=20)
    kills: int = Field(ge=0, le=999)
    deaths: int = Field(ge=0, le=999)
    assists: int = Field(ge=0, le=999)
    rating: float = Field(ge=0, le=20)
    gold: int = Field(ge=0, le=999999)
    damage: float = Field(ge=0, le=99999)
    taken: float = Field(ge=0, le=99999)
    participation: float = Field(ge=0, le=100)
    mvp: bool = False


class GameReport(BaseModel):
    game: int = Field(ge=1, le=5)
    winner: str
    duration: str = Field(pattern=r'^\d{1,3}:[0-5]\d$')
    players: list[Performance] = Field(min_length=10, max_length=10)


class Command(BaseModel):
    reports: list[GameReport] | None = Field(default=None, max_length=5)
    revision: int = Field(ge=0)
    players: list[Player] | None = Field(default=None, max_length=200)
    id: str | None = None
    team_id: str | None = None
    captain_id: str | None = Field(default=None, min_length=1, max_length=100)
    team_ids: list[str] | None = Field(default=None, min_length=2, max_length=2)
    name: str | None = Field(default=None, min_length=1, max_length=20)
    slot: int | None = None
    reason: str = Field(default='', max_length=200)
    score_a: int | None = Field(default=None, ge=0, le=3)
    score_b: int | None = Field(default=None, ge=0, le=3)
    bans: list[BanGame] | None = Field(default=None, max_length=5)
    draw_kind: Literal['opening', 'second', 'semi', 'playin', 'qualifier', 'reset'] | None = None
    simulation: bool = False
    enabled: bool = False
    show_names: bool = False
    draw_enabled: bool = False
    second_draw_enabled: bool | None = None
    opening_draw_enabled: bool | None = None
    playin_draw_enabled: bool | None = None
    qualifier_draw_enabled: bool | None = None
    semi_draw_enabled: bool | None = None


@router.get('/{mode}')
def get_state(mode: Mode):
    return ok(service.read_state(mode))


@router.post('/{mode}/{action}')
def command(mode: Mode, action: Literal['save', 'draw', 'draw-all', 'lock', 'lock-all', 'discard', 'discard-all', 'replace', 'next-round', 'tournament-generate', 'tournament-score', 'tournament-reports', 'tournament-demo', 'tournament-challenge', 'tournament-upgrade', 'tournament-public', 'tournament-restore', 'tournament-abandon', 'tournament-rename', 'tournament-captain', 'tournament-playin', 'tournament-pair', 'tournament-bye', 'tournament-random-pairing', 'tournament-random-second', 'tournament-random-playin', 'tournament-random-qualifier', 'tournament-random-semi', 'tournament-reset-pairing', 'tournament-reset-qualifier'], body: Command, user: User = Depends(get_current_user)):
    if action == 'save' and body.players is None:
        raise HTTPException(422, '缺少人员配置')
    try:
        return ok(service.mutate(mode, body.revision, action, body.model_dump(exclude_none=True), actor=user.id))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


public_router = APIRouter(prefix='/public/annual-events', tags=['public-annual-events'])


@public_router.get('/{token}')
def get_public_event(token: str):
    from fastapi.responses import JSONResponse
    if token != 'annual-games' and (len(token) != 32 or any(c not in '0123456789abcdef' for c in token)):
        raise HTTPException(404, '赛事尚未公开或链接已失效')
    try:
        return JSONResponse(content=ok(service.public_state(token)), headers={'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow'})
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@public_router.post('/{token}/draw', dependencies=[Depends(require_permission('system.users.manage'))])
def public_draw(token: str, body: Command, user: User = Depends(get_current_user)):
    try:
        service.mutate('real', body.revision, 'tournament-public-draw', {'token': service.resolve_public_token(token)}, actor=user.id)
        return ok(service.public_state(token))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@public_router.post('/{token}/lottery', dependencies=[Depends(require_permission('system.users.manage'))])
def public_lottery(token: str, body: Command, user: User = Depends(get_current_user)):
    try:
        state=service.read_state('real')
        settings=state.get('public_view',{})
        # Visibility checks also reject invalid tokens, demo data and closed events.
        service.public_state(token)
        permission={'second':'second','opening':'opening','reset':'opening','playin':'playin','qualifier':'qualifier','semi':'semi'}.get(body.draw_kind)
        if not permission or not settings.get(permission+'_draw_enabled',settings.get('draw_enabled',False)):raise ValueError('该阶段的公开抽签功能未开启')
        actions={'second':'tournament-random-second','opening':'tournament-random-pairing','semi':'tournament-random-semi','playin':'tournament-random-playin','qualifier':'tournament-random-qualifier','reset':'tournament-reset-pairing'}
        if body.draw_kind not in actions:raise ValueError('请选择抽签阶段')
        service.mutate('real',body.revision,actions[body.draw_kind],payload={'reason':body.reason},actor=user.id)
        return ok(service.public_state(token))
    except ValueError as exc:raise HTTPException(409,str(exc)) from exc

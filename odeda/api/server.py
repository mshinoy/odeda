"""FastAPI app: JSON endpoints, the session gate, and the built React SPA.

A fresh `Store` (and therefore a fresh sqlite3 connection) is opened per request.
sqlite3 connections are not safe to share across threads, and opening one is
microseconds; a connection pool here would be complexity bought for nothing.

Read-heavy analytics (performance, reports, aggregates) are memoised behind a short
TTL keyed on the database's modification time, so a re-sync invalidates the cache
without anyone having to remember to clear it.

Everything that reads activities reads `v_activities` (or `v_activities_included`
for statistics), never the `activities` table — that is what makes user edits show
up everywhere at once.
"""

from __future__ import annotations

import html
import json
import logging
import os
import statistics
import tempfile
import zipfile
import threading
import time
import urllib.parse
from collections.abc import Sequence
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import Body, FastAPI, HTTPException, Query, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from starlette.middleware.gzip import GZipMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__, config
from .. import backup as backup_mod
from ..analytics import aggregate as agg_mod
from ..analytics import body as body_mod
from ..analytics import forecast as forecast_mod
from ..analytics import race_review as review_mod
from ..analytics import race_weather as race_weather_mod
from ..analytics import gaps as gaps_mod
from ..analytics import load as load_mod
from ..analytics import pacing as pacing_mod
from ..analytics import performance as perf
from ..analytics import plan as plan_mod
from ..analytics import catchup as catchup_mod
from ..analytics import steer as steer_mod
from ..analytics import readiness as ready_mod
from ..analytics import digest as digest_mod
from ..analytics import weather_effect as weather_effect_mod
from ..analytics import reports as reports_mod
from ..analytics import routes as routes_mod
from ..analytics import trends as trends_mod
from ..config import Settings, load_settings
from ..db import fields as fields_mod
from ..db.store import Store
from ..edits import exercises as relabels_mod
from ..edits import labs as labs_mod
from ..edits import gear as gear_mod
from ..edits import service as service_mod
from ..edits import overrides as ov_mod
from ..ingest import auto_sync as auto_mod
from ..ingest import plan_ics as plan_ics_mod
from ..analytics import detail as detail_mod
from ..analytics import devices as devices_mod
from ..analytics import garmin_view as garmin_view_mod
from ..analytics import runwalk as runwalk_mod
from ..assistant import chat as chat_mod
from ..assistant import config as assistant_cfg
from ..assistant import llm as llm_mod
from ..assistant import mcp as assistant_mcp
from ..ingest import plan_table as plan_table_mod
from ..ingest import plan_upload as plan_upload_mod
from ..ingest import backfill as backfill_mod
from ..ingest import export_zip as export_zip_mod
from ..ingest import weather as weather_mod
from ..seed import synthetic
from .. import basics as basics_mod
from .. import race_place as race_place_mod
from ..units import METRES_PER_MILE
from . import auth as auth_mod
from . import gym as gym_mod
from .cache import CacheWarmer, cached
from . import preview as preview_mod
from . import strava as strava_mod
from .schemas import (
    ActivityDetail,
    Aggregate,
    AggregateFilters,
    AggregatePeriods,
    ActivityEditPayload,
    ActivityEditResult,
    ActivityExercises,
    ActivityGaps,
    GapPathBody,
    ActivityPlan,
    ActivityWeather,
    ExerciseHistory,
    ActivityGearRequest,
    ActivityGearResult,
    ActivityList,
    ActivityPreviews,
    Recap,
    StravaCode,
    StravaConfig,
    StravaRevoke,
    StravaToken,
    ActivityRouteRequest,
    ActivityRouteResult,
    ActivityStreams,
    BodyComposition,
    FitbitAuthorizeUrl,
    FitbitConnectRequest,
    FitbitConnected,
    FitbitDisconnected,
    FitbitImportRequest,
    FitbitImportResult,
    FitbitStatus,
    FitbitSyncResult,
    CompareTracks,
    DailyList,
    ExerciseRelabelRequest,
    FieldsResponse,
    ActivityGearRemoved,
    AppConfig,
    Basics,
    BasicsRequest,
    BasicsSaved,
    RacePlace,
    RacePlaceLookup,
    RacePlaceRequest,
    UnitsRequest,
    UnitsSaved,
    PasswordChangeRequest,
    PasswordChanged,
    SetupStatus,
    GarminConnected,
    GarminDisconnected,
    GarminLoginRequest,
    GarminLoginResult,
    GarminMfaRequest,
    GarminSigninUrl,
    GarminScoresView,
    GarminStatus,
    GarminTicketRequest,
    GearItem,
    Watches,
    GearList,
    Health,
    Heatmap,
    Performance,
    Plan,
    PlanLinkRequest,
    PlanLinkResult,
    PlanSessionList,
    PlanSourceRequest,
    PlanStartRequest,
    PlanSyncResult,
    PlanAddRequest,
    PlanEditRequest,
    PlanEditResult,
    Catchup,
    PlanSteer,
    AssistantAnswer,
    AssistantChatRequest,
    AssistantConfig,
    AssistantConfigRequest,
    PlanTableCurrent,
    PlanTableRequest,
    PlanTableStopped,
    PlanTableSummary,
    PlanUploadRequest,
    PlanUploadSummary,
    PlanWeekDetail,
    RaceForecast,
    RaceWeather,
    RaceReview,
    WeatherEffect,
    RacePacing,
    RacePanel,
    ReclusterRequest,
    Digest,
    Reports,
    ReclusterResult,
    GarminExportStatus,
    ReclusterStatus,
    Readiness,
    ReadinessHistory,
    RevertAllResult,
    RevertFieldResult,
    RouteDeleteResult,
    RouteDetail,
    RouteList,
    RouteMergeRequest,
    RouteMergeResult,
    RouteRenameRequest,
    RouteRenameResult,
    RouteSegments,
    RouteSimilarList,
    RouteSplitRequest,
    RouteSplitResult,
    Summary,
    GearBulkAssignRequest,
    GearBulkAssignResult,
    GearCreateRequest,
    GearDefaultCleared,
    GearDefaultRequest,
    GearDefaultsResult,
    GearDeleted,
    GearDetail,
    GearWriteRequest,
    ServiceDeleted,
    ServiceDoneResult,
    ServiceDoneRequest,
    ServiceDue,
    ServiceItem,
    ServiceItemRequest,
    ServiceLogEntry,
    ServiceLogRequest,
    ServiceOverview,
    ServiceTemplateRequest,
    ServiceTemplateResult,
    OverridesSummary,
    SyncEstimate,
    SyncStartRequest,
    SyncStarted,
    SyncStatus,
    SyncStopResult,
    AutoSyncStatus,
    TrainingLoad,
    Trends,
    Labs,
    LabImportRequest,
    LabImportResult,
    LabResultRequest,
    LabSaved,
    LabDeleted,
    LabTargetRequest,
    LabReportSaved,
)

#: Paths reachable without a session. Everything else is gated when a password is set.
#: `/login` is an SPA route: the fallback serves index.html and React draws the form.
PUBLIC_PREFIXES = ("/assets/", "/api/health", "/api/auth/", "/login", "/favicon")

UI_NOT_BUILT = (
    "UI not built. Run `npm run build` in frontend/ (or `npm run dev` for development).\n"
)


class BackgroundJob:
    """A single long-running job (the backfill), run in a worker thread.

    Single-tenant means at most one of these matters at a time, so this is a plain
    thread and a stop flag rather than a task queue. Durable progress lives in the
    `sync_status` table, not here: if the process dies mid-backfill, the next start
    resumes from the database, not from anything held in memory.
    """

    def __init__(self) -> None:
        self.thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.last_error: str | None = None

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self, target: Callable[[Callable[[], bool]], None]) -> None:
        if self.running:
            raise RuntimeError("a sync is already running")
        self._stop.clear()
        self.last_error = None

        def runner() -> None:
            try:
                target(self._stop.is_set)
            except Exception as exc:  # recorded, not raised into a dead thread
                self.last_error = f"{type(exc).__name__}: {exc}"

        self.thread = threading.Thread(target=runner, name="ga-backfill", daemon=True)
        self.thread.start()

    def stop(self) -> bool:
        if not self.running:
            return False
        self._stop.set()
        return True


class ReclusterJob:
    """The route re-clustering, run in a worker thread so the request returns at once.

    About thirteen seconds for five hundred tracks, growing faster than linearly, which
    is long enough for a browser or a proxy to give up on a request. Like the backfill
    it is one thread: single-tenant means one of these at a time. The result is kept in
    memory only, since a lost one costs nothing: the routes themselves are in the
    database, and the next run says what it did.
    """

    def __init__(self) -> None:
        self.thread: threading.Thread | None = None
        self.state = "idle"
        self.started_at: str | None = None
        self.finished_at: str | None = None
        self.result: dict[str, Any] | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def status(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "result": self.result,
            "error": self.error,
        }

    def start(self, run: Callable[[], dict[str, Any]]) -> None:
        if self.running:
            raise RuntimeError("a re-clustering is already running")
        self.state, self.result, self.error = "running", None, None
        self.started_at, self.finished_at = datetime.now(timezone.utc).isoformat(), None

        def runner() -> None:
            try:
                self.result = run()
                self.state = "done"
            except Exception as exc:  # recorded for the poll, not raised into a dead thread
                self.error = f"{type(exc).__name__}: {exc}"
                self.state = "error"
            finally:
                self.finished_at = datetime.now(timezone.utc).isoformat()

        self.thread = threading.Thread(target=runner, name="ga-recluster", daemon=True)
        self.thread.start()


class ExportImportJob(ReclusterJob):
    """Reading an uploaded Garmin export ZIP, in a worker thread, with a progress count.

    Same shape as the re-clustering (one thread, result in memory, the data itself in the
    database), plus how far through the ZIP it is."""

    def __init__(self) -> None:
        super().__init__()
        self.filename: str | None = None
        self.done = 0
        self.total = 0

    def status(self) -> dict[str, Any]:
        return {**super().status(), "filename": self.filename, "done": self.done, "total": self.total}

    def start(self, run: Callable[[Callable[[int, int], None]], dict[str, Any]], filename: str = "") -> None:  # type: ignore[override]
        if self.running:
            raise RuntimeError("an import is already running")
        self.filename, self.done, self.total = filename, 0, 0

        def progress(done: int, total: int) -> None:
            self.done, self.total = done, total

        super().start(lambda: run(progress))


#: The biggest export ZIP the upload accepts. A multi-year export with every FIT file is a
#: few hundred MB; this leaves room without letting a stray upload fill the disk.
MAX_EXPORT_BYTES = 6 * 1024**3


def _table_args(payload: PlanTableRequest) -> dict[str, Any]:
    return {
        "text": payload.text,
        "name": payload.name,
        "race_date": payload.race_date,
        "week1_monday": payload.week1_monday,
        "effective_day": payload.effective_day,
        "layout": payload.layout,
    }


def _fitbit_page(message: str) -> str:
    """The one HTML page this API serves that is not the SPA.

    Fitbit's redirect lands a *browser* here, not the app, so it has to render on its
    own. Deliberately one sentence with no styling and no link back: it is a dead end
    the user closes, and anything more would be a second UI to keep in step with the
    real one. The message is escaped because `error` comes from a query string.
    """
    from html import escape

    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Fitbit</title></head>"
        f"<body><p>{escape(message)}</p></body></html>"
    )


def heatmap_cached(
    settings: Settings,
    activity_type: str | None = None,
    start: str | None = None,
    end: str | None = None,
    precision: int = routes_mod.HEATMAP_PRECISION,
) -> dict[str, Any]:
    """`/api/heatmap`'s body, from the cache when the data has not changed since."""
    key = f"heatmap:{activity_type}:{start}:{end}:{precision}"

    def compute() -> dict[str, Any]:
        with Store.open(settings) as st:
            grid = routes_mod.heatmap(st, activity_type, start, end, precision)
        return _columnar_heatmap(grid)

    return cached(settings, key, compute)


def warm_caches(settings: Settings) -> None:
    """What the cache warmer computes ahead of the first ask: the Map page opens on
    the unfiltered heatmap, which is the slowest thing any page waits for (~1 s)."""
    heatmap_cached(settings)


log = logging.getLogger(__name__)

#: POST routes that only read, and so stay open on a read-only demo.
#: The Strava pair writes nothing here either: they pass a sign-in through.
DEMO_ALLOWED_WRITES = frozenset({
    "/api/plan/upload/preview",
    "/api/plan/table/preview",
    "/api/strava/token",
    "/api/strava/revoke",
})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.ensure_dirs()

    job = BackgroundJob()
    assistant_limit = assistant_cfg.HourlyLimit(60)
    recluster = ReclusterJob()
    export_import = ExportImportJob()
    # Waits for a manual backfill rather than running alongside it; the manual routes
    # below return 409 while this runs, for the same reason.
    auto = auto_mod.AutoSync(
        settings, settings.auto_sync_hours, is_busy=lambda: job.running or recluster.running or export_import.running
    )
    warmer = CacheWarmer(
        settings,
        warm=lambda: warm_caches(settings),
        is_busy=lambda: job.running or auto.running,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        auto.start()
        if settings.cache_warm:
            warmer.start()
        try:
            yield
        finally:
            warmer.stop()
            auto.stop()

    app = FastAPI(
        title="Odeda",
        version=__version__,
        description="Self-hosted analytics over your own Garmin Connect history.",
        # operationId = handler name (unique within create_app), so generated client
        # types read `api_activities` rather than `api_activities_api_activities_get`.
        generate_unique_id_function=lambda route: route.name,
        lifespan=lifespan,
    )
    # StaticFiles does not compress, so without this the browser is sent the whole
    # 1.2 MB of JavaScript however politely it asked for gzip. The SPA's first load
    # is about 1.4 MB uncompressed and about 0.45 MB with this on. The minimum keeps
    # it off the small JSON replies, where the CPU costs more than the bytes save.
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    app.state.job = job
    app.state.auto_sync = auto

    def store() -> Store:
        return Store.open(settings)

    # Reconcile APP_PASSWORD with the stored hash once, at startup.
    with store() as st:
        basics_mod.apply_saved(st, settings)
        race_place_mod.adopt_legacy(st)
        app.state.password_state = auth_mod.sync_password_from_env(st, settings.app_password)
        app.state.auth_required = auth_mod.auth_required(st)
    if settings.demo:
        # A demo holds nothing private, so it has no sign-in, whatever the database
        # or the environment says.
        app.state.auth_required = False

    # -- read-only demo ------------------------------------------------------

    @app.middleware("http")
    async def refuse_writes_in_demo(request: Request, call_next):
        """On a demo instance no request may change anything.

        Checked by method, not by route, so a route added later is covered without
        anyone remembering to list it. The one POST that only reads, the plan upload
        preview, is allowed so the demo can show what an upload would do."""
        if (
            settings.demo
            and request.url.path.startswith("/api/")
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and request.url.path not in DEMO_ALLOWED_WRITES
        ):
            return JSONResponse(
                {"detail": "This is a read-only demo. Install Odeda to change anything."},
                status_code=403,
            )
        return await call_next(request)

    # -- auth gate -----------------------------------------------------------

    @app.middleware("http")
    async def require_session(request: Request, call_next):
        """Gate everything except the login screen and its assets.

        No password configured means no gate at all — running unprotected on a
        laptop is a legitimate choice, and pretending otherwise would just make
        people set APP_PASSWORD=x.
        """
        path = request.url.path
        if not app.state.auth_required or path.startswith(PUBLIC_PREFIXES):
            return await call_next(request)

        token = request.cookies.get(auth_mod.COOKIE_NAME)
        with store() as st:
            ok = auth_mod.session_valid(st, token)
        if ok:
            return await call_next(request)
        if path.startswith("/api/"):
            return JSONResponse({"detail": "authentication required"}, status_code=401)
        return RedirectResponse("/login", status_code=302)

    def _set_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            auth_mod.COOKIE_NAME,
            token,
            max_age=settings.session_ttl_days * 86400,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            path="/",
        )

    @app.get("/api/auth/status")
    def auth_status(request: Request) -> dict[str, Any]:
        with store() as st:
            token = request.cookies.get(auth_mod.COOKIE_NAME)
            authenticated = (not app.state.auth_required) or auth_mod.session_valid(st, token)
            garmin = auth_mod.garmin_status(settings)
            if not authenticated:
                # This route answers before sign-in: no folder names for a stranger.
                garmin = {"connected": garmin["connected"]}
            return {
                "auth_required": app.state.auth_required,
                "authenticated": authenticated,
                "password_state": app.state.password_state,
                "garmin": garmin,
            }

    @app.post("/api/auth/login")
    def auth_login(response: Response, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        if not app.state.auth_required:
            return {"status": "ok", "auth_required": False}
        with store() as st:
            if not auth_mod.verify_password(st, str(payload.get("password") or "")):
                # One deliberate second of delay: this endpoint is the only thing
                # between the internet and the data, and there is exactly one
                # password to guess.
                time.sleep(1.0)
                raise HTTPException(401, "wrong password")
            token = auth_mod.create_session(st, settings.session_ttl_days, "web")
        _set_cookie(response, token)
        return {"status": "ok"}

    @app.post("/api/auth/logout")
    def auth_logout(request: Request, response: Response) -> dict[str, Any]:
        with store() as st:
            auth_mod.destroy_session(st, request.cookies.get(auth_mod.COOKIE_NAME))
        response.delete_cookie(auth_mod.COOKIE_NAME, path="/")
        return {"status": "ok"}

    # -- Garmin connection (the first-run setup screen) ----------------------

    @app.get("/api/garmin/status", response_model=GarminStatus)
    def garmin_status() -> dict[str, Any]:
        return auth_mod.garmin_status(settings)

    @app.post("/api/garmin/login", response_model=GarminLoginResult)
    def garmin_login(payload: GarminLoginRequest = Body(...)) -> dict[str, Any]:
        """Exchange Garmin credentials for a token cache. Credentials are not stored."""
        try:
            return auth_mod.garmin_login(
                settings, payload.email.strip(), payload.password
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except Exception as exc:
            # Tell the user which of the two failures this is: a credential Garmin
            # looked at and rejected, or an edge that never looked. Retyping a
            # password fixes only the first.
            if "401" in str(exc):
                raise HTTPException(
                    401,
                    "Garmin rejected that email and password. If they are right, check "
                    "for an unrecognised-device email from Garmin waiting for approval.",
                ) from exc
            if "429" in str(exc):
                # All five login strategies were rate-limited or bot-challenged. That
                # is an edge decision about this host, not about the credentials, and
                # it usually clears on its own within the hour.
                raise HTTPException(
                    503,
                    "Garmin refused the login without looking at the credentials — every "
                    "sign-in route it offers answered with a rate limit. That usually "
                    "clears within the hour; if it does not, the browser sign-in avoids "
                    "the blocked routes entirely: GET /api/garmin/signin-url, then POST "
                    "the ticket to /api/garmin/ticket.",
                ) from exc
            raise HTTPException(502, f"Garmin login failed: {exc}") from exc

    @app.get("/api/garmin/signin-url", response_model=GarminSigninUrl)
    def garmin_signin_url() -> dict[str, Any]:
        """The Garmin sign-in page to open in a real browser."""
        from ..ingest import connect as connect_mod

        return {"url": connect_mod.SIGNIN_URL}

    @app.post("/api/garmin/ticket", response_model=GarminConnected)
    def garmin_ticket(payload: GarminTicketRequest = Body(...)) -> dict[str, Any]:
        """Finish a browser sign-in: exchange its CAS ticket for the token cache."""
        try:
            return auth_mod.garmin_ticket(settings, payload.ticket)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(502, f"Ticket exchange failed: {exc}") from exc

    @app.post("/api/garmin/mfa", response_model=GarminConnected)
    def garmin_mfa(payload: GarminMfaRequest = Body(...)) -> dict[str, Any]:
        try:
            return auth_mod.garmin_mfa(settings, payload.challenge_id, payload.code)
        except LookupError as exc:
            raise HTTPException(410, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(502, f"MFA verification failed: {exc}") from exc

    @app.post("/api/garmin/disconnect", response_model=GarminDisconnected)
    def garmin_disconnect() -> dict[str, Any]:
        return auth_mod.garmin_disconnect(settings)

    # -- Fitbit connection (the scale) ---------------------------------------
    #
    # Google Health is the second data source and the only one that knows what the
    # owner weighs. See docs/google-health-setup.md for what is proven and what is not.

    @app.get("/api/fitbit/status", response_model=FitbitStatus)
    def fitbit_status() -> dict[str, Any]:
        return auth_mod.fitbit_status(settings)

    @app.get("/api/fitbit/authorize-url", response_model=FitbitAuthorizeUrl)
    def fitbit_authorize_url() -> dict[str, Any]:
        """The consent URL to open. The PKCE verifier behind it never leaves the server."""
        from ..ingest import fitbit as fitbit_mod

        try:
            return auth_mod.fitbit_authorize_url(settings)
        except fitbit_mod.NotConnected as exc:
            # No client id and secret yet. That is a setup step, not a failure.
            raise HTTPException(409, str(exc)) from exc

    @app.post("/api/fitbit/connect", response_model=FitbitConnected)
    def fitbit_connect(payload: FitbitConnectRequest = Body(...)) -> dict[str, Any]:
        """Finish the flow from the address bar the browser landed on."""
        from ..ingest import fitbit as fitbit_mod

        try:
            return auth_mod.fitbit_connect(settings, payload.redirect)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(410, str(exc)) from exc
        except fitbit_mod.MissingConsent as exc:
            # The sign-in worked; the permission did not. 403 rather than 400 because
            # nothing about the request was malformed.
            raise HTTPException(403, str(exc)) from exc
        except fitbit_mod.ProfileNotReady as exc:
            # 412 straight through: the tokens are saved and good, the account just has
            # no Google Health profile yet. The message names the app to open.
            raise HTTPException(412, str(exc)) from exc
        except fitbit_mod.NeedsReauthorization as exc:
            raise HTTPException(400, str(exc)) from exc
        except fitbit_mod.FitbitError as exc:
            raise HTTPException(502, str(exc)) from exc

    @app.get("/api/fitbit/callback", response_class=HTMLResponse)
    def fitbit_callback(code: str = "", state: str = "", error: str = "") -> HTMLResponse:
        """Where Fitbit sends the browser back to.

        This exists so the common case is one click: the redirect lands here, the
        exchange happens, and the user is told to go back to Settings. It is not the
        only way in — `POST /api/fitbit/connect` takes a pasted URL — because this
        route only works if the registered redirect actually points at this app, and
        whether it does is a setting on the Google Cloud OAuth client that nothing
        here controls.
        """
        from ..ingest import fitbit as fitbit_mod

        if error:
            return HTMLResponse(_fitbit_page(f"Google returned “{error}”."), status_code=400)
        # Re-encode rather than interpolate: FastAPI hands these over already decoded,
        # and a Google code contains a `/` that has to survive the round trip.
        query = urllib.parse.urlencode({"code": code, "state": state})
        try:
            auth_mod.fitbit_connect(settings, f"?{query}")
        except fitbit_mod.ProfileNotReady as exc:
            # The tokens are saved; only the Google Health profile is missing. A 400
            # here would read as "the sign-in failed", which is the wrong instruction.
            return HTMLResponse(_fitbit_page(str(exc)), status_code=412)
        except (ValueError, LookupError, fitbit_mod.FitbitError) as exc:
            return HTMLResponse(_fitbit_page(str(exc)), status_code=400)
        return HTMLResponse(
            _fitbit_page("Google Health connected. You can close this tab.")
        )

    @app.post("/api/fitbit/disconnect", response_model=FitbitDisconnected)
    def fitbit_disconnect() -> dict[str, Any]:
        return auth_mod.fitbit_disconnect(settings)

    @app.post("/api/fitbit/sync", response_model=FitbitSyncResult)
    def fitbit_sync_now(since: str | None = None) -> dict[str, Any]:
        """Pull weigh-ins. Synchronous, and that is a considered choice.

        A full history is two cursor-paged fetches against a 300-request-a-minute
        budget, so the whole job is seconds — short enough to answer in a request, and
        not worth the machinery of a background job with its own status row. If the
        budget does run out it returns `rate_limited` with its place kept, and running
        it again resumes.
        """
        from ..ingest import fitbit as fitbit_mod
        from ..ingest import fitbit_sync as fitbit_sync_mod

        if auto.running:
            raise HTTPException(409, "an automatic sync is running")
        try:
            client = fitbit_mod.FitbitClient.resume(settings.token_dir)
            start = date.fromisoformat(since) if since else None
            with store() as st:
                return fitbit_sync_mod.sync_body(st, client, start=start)
        except ValueError as exc:
            raise HTTPException(400, f"not a date: {since}") from exc
        except fitbit_mod.NotConnected as exc:
            raise HTTPException(409, str(exc)) from exc
        except fitbit_mod.NeedsReauthorization as exc:
            raise HTTPException(401, str(exc)) from exc
        except fitbit_mod.FitbitError as exc:
            raise HTTPException(502, str(exc)) from exc

    @app.post("/api/fitbit/import", response_model=FitbitImportResult)
    def fitbit_import(payload: FitbitImportRequest = Body(...)) -> dict[str, Any]:
        """Load a Google Takeout export from a path on this machine. No credential."""
        from ..ingest import fitbit_export

        try:
            with store() as st:
                return fitbit_export.import_fitbit_export(st, payload.path)
        except FileNotFoundError as exc:
            raise HTTPException(404, f"no such file: {payload.path}") from exc
        except OSError as exc:
            raise HTTPException(400, f"could not read that archive: {exc}") from exc

    # -- meta ----------------------------------------------------------------

    @app.get("/api/health", response_model=Health)
    def health() -> dict[str, Any]:
        with store() as st:
            lo, hi = st.day_range()
            return {
                "status": "ok",
                "version": __version__,
                "day_range": {"from": lo, "to": hi},
                "synthetic": synthetic.is_synthetic(st),
                "server_time": datetime.now().isoformat(timespec="seconds"),
            }

    @app.get("/api/doctor")
    def doctor() -> dict[str, Any]:
        from ..diagnostics import run_doctor

        return run_doctor(settings)

    # exclude_unset: an empty database leaves `readiness.components` as `{}`; see
    # the note above the status models in schemas.py.
    @app.get("/api/summary", response_model=Summary, response_model_exclude_unset=True)
    def summary() -> dict[str, Any]:
        """Everything the Overview tab needs, in one round trip."""
        with store() as st:
            lo, hi = st.day_range()
            ld = cached(settings, "load", lambda: load_mod.compute_load(st))
            rd = ready_mod.compute_readiness(st)
            tr = cached(settings, "trends", lambda: trends_mod.compute_trends(st, days=180))
            rep = cached(settings, "reports", lambda: reports_mod.compute_reports(st))
            race = _race(st)
            latest = st.query("SELECT * FROM v_daily ORDER BY day DESC LIMIT 1")
            return {
                "day_range": {"from": lo, "to": hi},
                "synthetic": synthetic.is_synthetic(st),
                "latest_day": latest[0] if latest else None,
                "readiness": rd,
                "load": ld.get("current"),
                "ramp_pct": ld.get("ramp_pct"),
                "ramp_flag": ld.get("ramp_flag"),
                "warmup_note": ld.get("warmup_note"),
                "flags": tr.get("flags"),
                "totals": rep.get("totals"),
                "streaks": rep.get("streaks"),
                # Null when the calendar names no race ahead (T57), which the Status
                # strip shows as no countdown rather than one to a race already run.
                "race": None if race["race"] is None else {
                    "name": race["race"]["name"],
                    "date": race["race"]["date"],
                    # The distance behind `projection.projected_seconds`, so a pace
                    # can be worked out without a second request.
                    "distance_m": race["race"]["distance_m"],
                    "days_to_go": race["days_to_go"],
                    "projection": race["projection"],
                },
                "recent_weeks": rep.get("weekly", [])[-8:],
                "gym": gym_mod.gym_this_week(st),
            }

    # -- analytics -----------------------------------------------------------

    # exclude_unset: with no activities, compute_load returns no warm-up keys and
    # no `ramp_flag`, and they stay absent rather than becoming nulls.
    @app.get("/api/load", response_model=TrainingLoad, response_model_exclude_unset=True)
    def api_load(
        start: str | None = Query(None, description="ISO date"),
        end: str | None = Query(None, description="ISO date"),
    ) -> dict[str, Any]:
        with store() as st:
            if start or end:
                return load_mod.compute_load(st, start, end)
            return cached(settings, "load", lambda: load_mod.compute_load(st))

    # exclude_unset: an empty database has no baseline to describe, so
    # `compute_trends` returns neither `baseline_days` nor `z_threshold`.
    @app.get("/api/trends", response_model=Trends, response_model_exclude_unset=True)
    def api_trends(
        # 20000 days (~55 years) is the shared ceiling across the windowed endpoints:
        # a bound that refuses nonsense rather than one that bounds the data. Health's
        # range control offers "All", and every endpoint it calls has to accept it.
        days: int = Query(180, ge=7, le=20000),
        metrics: str | None = Query(None, description="comma-separated metric names"),
    ) -> dict[str, Any]:
        wanted = [m.strip() for m in metrics.split(",")] if metrics else None
        if wanted:
            unknown = [m for m in wanted if m not in trends_mod.TREND_METRICS]
            if unknown:
                raise HTTPException(400, f"unknown metrics: {', '.join(unknown)}")
        with store() as st:
            return trends_mod.compute_trends(st, days=days, metrics=wanted)

    @app.get("/api/body", response_model=BodyComposition)
    # 4000 sat *below* the owner's own history: his first weigh-in is August 2014,
    # 4456 days back, so Health's "All" could not have reached it.
    def api_body(days: int = Query(540, ge=28, le=20000)) -> dict[str, Any]:
        """Weight, fat and lean mass, and what they look like against the training.

        `days` bounds the charts, not the projection: that fits its own eight-week
        window, so narrowing the view cannot change where race day lands.
        """
        with store() as st:
            return body_mod.compute_body(st, days=days)

    @app.get("/api/readiness", response_model=Readiness, response_model_exclude_unset=True)
    def api_readiness(day: str | None = None) -> dict[str, Any]:
        with store() as st:
            return ready_mod.compute_readiness(st, day)

    @app.get("/api/readiness/history", response_model=ReadinessHistory)
    def api_readiness_history(days: int = Query(90, ge=7, le=20000)) -> dict[str, Any]:
        with store() as st:
            return {"days": days, "series": ready_mod.readiness_history(st, days)}

    @app.get("/api/watches", response_model=Watches)
    def api_watches() -> dict[str, Any]:
        """The watches behind the history and the days one took over from another."""
        with store() as st:
            return {"watches": devices_mod.watches(st), "switches": devices_mod.switches(st)}

    @app.get("/api/garmin-scores", response_model=GarminScoresView)
    def api_garmin_scores() -> dict[str, Any]:
        """Garmin's own scores next to Odeda's: readiness, race predictions, load balance."""
        with store() as st:
            return {**garmin_view_mod.garmin_view(st), "hr_zones": garmin_view_mod.hr_zones_view(st)}

    @app.get("/api/performance", response_model=Performance)
    def api_performance() -> dict[str, Any]:
        with store() as st:
            return cached(settings, "performance", lambda: perf.compute_performance(st))

    @app.get("/api/race", response_model=RacePanel)
    def api_race(weeks: int = Query(ready_mod.RACE_WEEKS, ge=1, le=520)) -> dict[str, Any]:
        """`weeks` is how far back `weekly_km` reaches (the Today chart scrolls through it)."""
        with store() as st:
            return _race(st, weeks)

    @app.get("/api/race/pacing", response_model=RacePacing)
    def api_race_pacing(
        target_s: float | None = Query(None, ge=1800, le=36000),
        strategy: Literal["even", "negative"] = "even",
        split: Literal["km", "mile"] = "km",
    ) -> dict[str, Any]:
        with store() as st:
            return pacing_mod.compute_pacing(
                st, settings, target_s, strategy,
                split_m=METRES_PER_MILE if split == "mile" else 1000.0,
            )

    @app.get("/api/race/forecast", response_model=RaceForecast)
    def api_race_forecast() -> dict[str, Any]:
        with store() as st:
            forecast = forecast_mod.compute_forecast(st, ride_to_run=settings.ride_to_run)
            # Keep today's range for the post-race review to judge the result against.
            # A failure to write must not cost the owner the forecast they asked for.
            try:
                review_mod.snapshot_projection(st, forecast, date.today())
            except Exception:  # noqa: BLE001
                log.exception("could not keep the race projection")
            return forecast

    @app.get("/api/race/weather", response_model=RaceWeather)
    def api_race_weather() -> dict[str, Any]:
        """Race-morning weather (typical for the date, or the forecast when in reach) and
        what the owner's heat curve says it adds. Reads the kept copy; never the network."""
        with store() as st:
            return race_weather_mod.compute_race_weather(st, demo=settings.demo)

    @app.get("/api/race/review", response_model=RaceReview)
    def api_race_review() -> dict[str, Any]:
        with store() as st:
            return review_mod.compute_review(st)

    # -- training plan -------------------------------------------------------

    @app.get("/api/plan", response_model=Plan)
    def api_plan() -> dict[str, Any]:
        with store() as st:
            return plan_mod.compute_plan(st)

    @app.get("/api/plan/steer", response_model=PlanSteer)
    def api_plan_steer() -> dict[str, Any]:
        with store() as st:
            return steer_mod.compute_steer(st)

    @app.get("/api/plan/catchup", response_model=Catchup)
    def api_plan_catchup() -> dict[str, Any]:
        with store() as st:
            return catchup_mod.compute_catchup(st)

    @app.get("/api/plan/week", response_model=PlanWeekDetail)
    def api_plan_week(start: str = Query(..., description="any day in the week")) -> dict[str, Any]:
        try:
            date.fromisoformat(start)
        except ValueError as exc:
            raise HTTPException(422, "start must be an ISO date") from exc
        with store() as st:
            return plan_mod.compute_week(st, start)

    @app.put("/api/plan/source", response_model=Plan)
    def api_plan_subscribe(payload: PlanSourceRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                plan_ics_mod.set_source(st, payload.url, payload.label)
            except plan_ics_mod.PlanFeedError as exc:
                raise HTTPException(400, str(exc)) from exc
            return plan_mod.compute_plan(st)

    @app.get("/api/plan/sessions", response_model=PlanSessionList)
    def api_plan_sessions() -> dict[str, Any]:
        with store() as st:
            return plan_mod.compute_sessions(st)

    @app.put("/api/plan/start", response_model=Plan)
    def api_plan_start(payload: PlanStartRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                plan_ics_mod.set_start_day(st, payload.start_day)
            except plan_ics_mod.PlanFeedError as exc:
                raise HTTPException(400, str(exc)) from exc
            return plan_mod.compute_plan(st)

    @app.delete("/api/plan/source", response_model=Plan)
    def api_plan_unsubscribe() -> dict[str, Any]:
        with store() as st:
            plan_ics_mod.clear_source(st)
            return plan_mod.compute_plan(st)

    @app.post("/api/plan/sync", response_model=PlanSyncResult)
    def api_plan_sync() -> dict[str, Any]:
        with store() as st:
            try:
                return plan_ics_mod.sync_plan(st)
            except plan_ics_mod.PlanFeedError as exc:
                # The message already says what to do about it, and naming the calendar
                # is the owner's problem to fix, not a server fault.
                raise HTTPException(502, str(exc)) from exc

    @app.post("/api/plan/upload/preview", response_model=PlanUploadSummary)
    def api_plan_upload_preview(payload: PlanUploadRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return plan_upload_mod.preview(st, payload.content, payload.effective_day)
            except plan_upload_mod.PlanUploadError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/plan/upload", response_model=PlanUploadSummary)
    def api_plan_upload(payload: PlanUploadRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return plan_upload_mod.apply(
                    st, payload.content, payload.effective_day, payload.label
                )
            except plan_upload_mod.PlanUploadError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/plan/table/preview", response_model=PlanTableSummary)
    def api_plan_table_preview(payload: PlanTableRequest = Body(...)) -> dict[str, Any]:
        """What following this pasted table would do. Writes nothing."""
        with store() as st:
            try:
                return plan_table_mod.preview(st, **_table_args(payload))
            except plan_table_mod.T.PlanTableError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/plan/table", response_model=PlanTableSummary)
    def api_plan_table(payload: PlanTableRequest = Body(...)) -> dict[str, Any]:
        """Follow the pasted table from the day it takes over; earlier weeks are untouched."""
        with store() as st:
            try:
                return plan_table_mod.apply(st, **_table_args(payload))
            except plan_table_mod.T.PlanTableError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

    # -- the assistant -------------------------------------------------------

    @app.get("/api/assistant/config", response_model=AssistantConfig)
    def api_assistant_config() -> dict[str, Any]:
        return assistant_cfg.public(assistant_cfg.load(settings.token_dir))

    @app.put("/api/assistant/config", response_model=AssistantConfig)
    def api_assistant_config_save(payload: AssistantConfigRequest = Body(...)) -> dict[str, Any]:
        if settings.demo:
            raise HTTPException(403, "A demo has no assistant.")
        try:
            saved = assistant_cfg.save(
                settings.token_dir, provider=payload.provider, base_url=payload.base_url,
                model=payload.model, api_key=payload.api_key,
            )
        except assistant_cfg.ConfigError as exc:
            raise HTTPException(422, str(exc)) from None
        return assistant_cfg.public(saved)

    @app.post("/api/assistant/chat", response_model=AssistantAnswer)
    def api_assistant_chat(payload: AssistantChatRequest = Body(...)) -> dict[str, Any]:
        # Someone else would pay for a public demo's questions, so it has none.
        if settings.demo:
            raise HTTPException(403, "A demo has no assistant.")
        config = assistant_cfg.load(settings.token_dir)
        if not config.configured:
            raise HTTPException(409, "Choose a model and add its key in Settings first.")
        if not assistant_limit.allow():
            raise HTTPException(429, "That is a lot of questions in an hour; try again later.")
        # A read-only connection of its own: the assistant cannot write, by the database's own rule.
        ro = assistant_mcp.open_readonly(settings)
        try:
            out = chat_mod.run(ro, llm_mod.adapter_for(config), payload.messages)
        except chat_mod.ChatError as exc:
            raise HTTPException(422, str(exc)) from None
        except llm_mod.LLMError as exc:
            raise HTTPException(502, str(exc)) from None
        finally:
            ro.close()
        return {**out, "model": config.model, "leaves_machine": assistant_cfg.leaves_machine(config.base_url)}

    @app.get("/api/plan/table", response_model=list[PlanTableCurrent])
    def api_plan_table_current() -> list[dict[str, Any]]:
        with store() as st:
            return plan_table_mod.current(st)

    @app.delete("/api/plan/table/{plan_id}", response_model=PlanTableStopped)
    def api_plan_table_stop(plan_id: int) -> dict[str, Any]:
        """Stop following a plan from today; the calendar is judged again for every sport."""
        with store() as st:
            try:
                return plan_table_mod.stop(st, plan_id)
            except plan_table_mod.T.PlanTableError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.put("/api/plan/sessions/{session_id}/edit", response_model=PlanEditResult)
    def api_plan_edit(session_id: int, payload: PlanEditRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return plan_mod.edit_session(st, session_id, payload.day, payload.distance_m)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.delete("/api/plan/sessions/{session_id}/edit", response_model=PlanEditResult)
    def api_plan_unedit(session_id: int) -> dict[str, Any]:
        with store() as st:
            return plan_mod.clear_edit(st, session_id)

    @app.post("/api/plan/sessions", response_model=PlanEditResult)
    def api_plan_add(payload: PlanAddRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return plan_mod.add_session(
                    st, payload.day, payload.sport, payload.distance_m, payload.title
                )
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.delete("/api/plan/sessions/{session_id}", response_model=PlanEditResult)
    def api_plan_remove(session_id: int) -> dict[str, Any]:
        with store() as st:
            try:
                return plan_mod.remove_session(st, session_id)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.put("/api/plan/sessions/{session_id}/link", response_model=PlanLinkResult)
    def api_plan_link(session_id: int, payload: PlanLinkRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return plan_mod.set_link(st, session_id, payload.activity_id, payload.ignore)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc

    @app.delete("/api/plan/sessions/{session_id}/link", response_model=PlanLinkResult)
    def api_plan_unlink(session_id: int) -> dict[str, Any]:
        with store() as st:
            return plan_mod.clear_link(st, session_id)

    @app.get("/api/reports", response_model=Reports)
    def api_reports() -> dict[str, Any]:
        with store() as st:
            return cached(settings, "reports", lambda: reports_mod.compute_reports(st))

    @app.get("/api/digest", response_model=Digest)
    def api_digest() -> dict[str, Any]:
        with store() as st:
            return digest_mod.compute_digest(st)

    @app.get("/api/weather/effect", response_model=WeatherEffect)
    def api_weather_effect() -> dict[str, Any]:
        """What temperature and dew point do to pace and heart rate, from the owner's runs."""
        with store() as st:
            return cached(
                settings, "weather_effect", lambda: weather_effect_mod.compute_effect(st)
            )

    @app.get("/api/daily", response_model=DailyList)
    def api_daily(days: int = Query(400, ge=1, le=20000)) -> dict[str, Any]:
        with store() as st:
            # `light_s` is joined on here rather than added to `v_daily`: the view feeds
            # the trend engine, and a sleep-stage chart is the only thing that needs it.
            rows = st.query(
                "SELECT v.*, s.light_s AS light_s"
                " FROM v_daily v LEFT JOIN sleep s ON s.day = v.day"
                " ORDER BY v.day"
            )
            return {"days": len(rows[-days:]), "rows": rows[-days:]}

    # -- aggregates ----------------------------------------------------------

    def _agg_filters(
        type: str | None, start: str | None, end: str | None, gear_id: int | None
    ) -> dict[str, Any]:
        return {
            "activity_type": type,
            "start": start,
            "end": end,
            "gear_id": gear_id,
        }

    # exclude_unset: with no activities, `totals` has no span keys and `streaks` no
    # span either, and they stay absent rather than becoming zeroes.
    @app.get("/api/aggregate", response_model=Aggregate, response_model_exclude_unset=True)
    def api_aggregate(
        type: str | None = None,
        start: str | None = None,
        end: str | None = None,
        gear_id: int | None = None,
    ) -> dict[str, Any]:
        """Lifetime and per-period stats, distributions, patterns, streaks, records."""
        f = _agg_filters(type, start, end, gear_id)
        key = "aggregate:" + json.dumps(f, sort_keys=True, default=str)
        with store() as st:
            return cached(settings, key, lambda: agg_mod.compute_aggregate(st, **f))

    @app.get("/api/aggregate/filters", response_model=AggregateFilters)
    def api_aggregate_filters() -> dict[str, Any]:
        with store() as st:
            return agg_mod.available_filters(st)

    @app.get("/api/aggregate/periods", response_model=AggregatePeriods)
    def api_aggregate_periods(
        period: str = Query("month", pattern="^(year|month|week)$"),
        type: str | None = None,
        start: str | None = None,
        end: str | None = None,
        gear_id: int | None = None,
    ) -> dict[str, Any]:
        f = _agg_filters(type, start, end, gear_id)
        with store() as st:
            return {"period": period, "rows": agg_mod.by_period(st, period, **f)}

    # -- activities ----------------------------------------------------------

    SORTABLE = {
        "day", "distance_m", "duration_s", "moving_time_s", "avg_hr", "max_hr",
        "avg_speed_mps", "elevation_gain_m", "calories", "trimp", "activity_type",
        "rpe",
    }

    @app.get("/api/activities", response_model=ActivityList)
    def api_activities(
        limit: int = Query(50, ge=1, le=1000),
        offset: int = Query(0, ge=0),
        type: str | None = None,
        start: str | None = None,
        end: str | None = None,
        q: str | None = None,
        gear_id: int | None = None,
        route_id: int | None = None,
        edited: bool | None = None,
        has_gps: bool | None = None,
        race: bool | None = None,
        sort: str = Query("day"),
        order: str = Query("desc", pattern="^(asc|desc)$"),
    ) -> dict[str, Any]:
        if sort not in SORTABLE:
            raise HTTPException(400, f"cannot sort by {sort!r}; allowed: {sorted(SORTABLE)}")
        where: list[str] = []
        params: list[Any] = []
        if type:
            where.append("activity_type = ?")
            params.append(type)
        if start:
            where.append("day >= ?")
            params.append(start)
        if end:
            where.append("day <= ?")
            params.append(end)
        if q:
            where.append("activity_name LIKE ?")
            params.append(f"%{q}%")
        if gear_id:
            where.append(
                "EXISTS (SELECT 1 FROM activity_gear ag WHERE ag.activity_id = "
                "v_activities.activity_id AND ag.gear_id = ?)"
            )
            params.append(gear_id)
        if route_id:
            where.append("route_id = ?")
            params.append(route_id)
        if edited is not None:
            where.append("override_count > 0" if edited else "override_count = 0")
        if has_gps is not None:
            clause = "EXISTS (SELECT 1 FROM activity_samples s WHERE s.activity_id = " \
                     "v_activities.activity_id AND s.lat IS NOT NULL)"
            where.append(clause if has_gps else f"NOT {clause}")
        if race is not None:
            where.append(f"{gym_mod.RACE_SQL} = {1 if race else 0}")
        clause = (" WHERE " + " AND ".join(where)) if where else ""

        with store() as st:
            total = st.scalar(f"{gym_mod.COUNT_SQL}{clause}", params)
            rows = preview_mod.with_card_extras(
                st,
                gym_mod.activity_rows(
                    st,
                    f"{clause} ORDER BY {sort} {order.upper()}, activity_id DESC "
                    "LIMIT ? OFFSET ?",
                    [*params, limit, offset],
                ),
            )
            types = [
                r["activity_type"]
                for r in st.query(
                    "SELECT activity_type, COUNT(*) n FROM v_activities "
                    "GROUP BY activity_type ORDER BY n DESC"
                )
            ]
            return {"total": total, "limit": limit, "offset": offset, "types": types,
                    "rows": rows}

    #: More than a page of cards is never asked for at once.
    MAX_PREVIEWS = 200

    # Declared before `/api/activities/{activity_id}`, which would otherwise take
    # "previews" for an id.
    @app.get("/api/activities/previews", response_model=ActivityPreviews)
    def api_activity_previews(ids: list[str] = Query(...)) -> dict[str, Any]:
        """The routes the activity list's cards draw, for one page of `ids`."""
        if len(ids) > MAX_PREVIEWS:
            raise HTTPException(400, f"at most {MAX_PREVIEWS} ids at once")
        with store() as st:
            return {"polylines": preview_mod.polylines(st, ids)}

    @app.get("/api/strava/config", response_model=StravaConfig)
    def api_strava_config() -> dict[str, Any]:
        return {"client_id": strava_mod.client_id()}

    @app.post("/api/strava/token", response_model=StravaToken)
    def api_strava_token(payload: StravaCode) -> dict[str, Any]:
        try:
            return {"access_token": strava_mod.access_token(payload.code)}
        except strava_mod.StravaError as exc:
            raise HTTPException(502, f"Strava sign-in failed: {exc}") from None

    @app.post("/api/strava/revoke", status_code=204)
    def api_strava_revoke(payload: StravaRevoke) -> Response:
        try:
            strava_mod.revoke(payload.token)
        except strava_mod.StravaError as exc:
            raise HTTPException(502, f"Strava did not take the access back: {exc}") from None
        return Response(status_code=204)

    @app.get("/api/recap", response_model=Recap)
    def api_recap(year: int | None = Query(None, ge=1990, le=2100)) -> dict[str, Any]:
        """A year's activities and route shapes, for the recap page."""
        with store() as st:
            return preview_mod.recap(st, year)

    @app.get("/api/activities/{activity_id}", response_model=ActivityDetail)
    def api_activity(
        activity_id: str, split: Literal["km", "mile"] = Query("km")
    ) -> dict[str, Any]:
        """One activity with everything derived from it. The stream is `/streams`.

        `split` chooses the length of the splits: a kilometre, or a mile for a page in
        imperial units. Everything else is metres and seconds either way."""
        with store() as st:
            act = gym_mod.activity_row(st, activity_id)
            if act is None:
                raise HTTPException(404, f"no activity {activity_id!r}")
            # A pool swim is 1.6 km at most; a mile of it is the whole session.
            swim = "swim" in str(act.get("activity_type") or "")
            split_m = METRES_PER_MILE if split == "mile" and not swim else 1000.0
            zones = st.query(
                "SELECT zone, seconds FROM activity_hr_zones WHERE activity_id = ? ORDER BY zone",
                (activity_id,),
            )
            bests = st.query(
                "SELECT distance_m, seconds FROM best_efforts WHERE activity_id = ? "
                "ORDER BY distance_m",
                (activity_id,),
            )
            # Only what the derived numbers below need; the stream itself is /streams.
            sample_rows = st.query(
                "SELECT elapsed_s, distance_m, hr, lat "
                "FROM activity_samples WHERE activity_id = ? ORDER BY elapsed_s",
                (activity_id,),
            )
            dec = None
            ef = None
            if sample_rows:
                dec = perf.aerobic_decoupling(
                    [float(r["elapsed_s"]) for r in sample_rows],
                    [float(r["distance_m"] or 0) for r in sample_rows],
                    [r["hr"] for r in sample_rows],
                )
                ef = perf.efficiency_factor(
                    float(act["distance_m"] or 0),
                    float(act["moving_time_s"] or 0),
                    float(act["avg_hr"] or 0),
                )
            laps = st.query(
                "SELECT lap_index, start_offset_s, duration_s, distance_m, intensity, "
                "wkt_step_index, avg_hr, max_hr, avg_speed_mps, avg_cadence_spm, "
                "elevation_gain_m, avg_power_w, norm_power_w, gct_ms, vert_osc_cm, stride_cm, "
                "vert_ratio FROM activity_laps WHERE activity_id = ? ORDER BY lap_index",
                (activity_id,),
            )
            plan_steps = st.query(
                "SELECT workout_index, step_index, intensity, duration_type, duration_value, "
                "target_type, target_value, target_low, target_high FROM activity_workout_steps "
                "WHERE activity_id = ? ORDER BY workout_index, step_index",
                (activity_id,),
            )
            route = st.query(
                "SELECT m.route_id, m.match_score, m.assigned, r.name FROM route_members m "
                "JOIN routes r ON r.route_id = m.route_id WHERE m.activity_id = ?",
                (activity_id,),
            )
            running_rows = st.query(
                "SELECT * FROM activity_running_summary WHERE activity_id = ?", (activity_id,)
            )
            rw_rows = st.query(
                "SELECT split_type, start_offset_s, duration_s, distance_m, avg_speed_mps, avg_hr "
                "FROM activity_run_walk WHERE activity_id = ? ORDER BY split_index", (activity_id,)
            )
            return {
                "activity": act,
                "hr_zones": zones,
                "hr_zone_setup": garmin_view_mod.setup_for_activity(
                    st, str(act.get("day") or act.get("start_time_local") or "")[:10] or None),
                "best_efforts": [
                    {**b, "label": perf.DISTANCE_LABELS.get(b["distance_m"])}
                    for b in bests
                ],
                "decoupling_pct": None if dec is None else round(dec, 2),
                "efficiency_factor": None if ef is None else round(ef, 3),
                "km_splits": detail_mod.km_splits(sample_rows, split_m, basics_mod.current_units(st)),
                "split_m": split_m,
                "laps": laps,
                "workout_steps": plan_steps,
                "gear": gear_mod.for_activity(st, activity_id),
                "overrides": ov_mod.list_overrides(st, activity_id),
                "route": route[0] if route else None,
                "running": detail_mod.running_summary(
                    running_rows[0] if running_rows else None, st, activity_id),
                "run_walk": runwalk_mod.summarize(rw_rows),
                "watch": devices_mod.watch_for(st, activity_id),
                "has_gps": any(r.get("lat") is not None for r in sample_rows),
            }

    @app.get("/api/activities/{activity_id}/streams", response_model=ActivityStreams,
             response_model_exclude_none=True)
    def api_activity_streams(activity_id: str) -> dict[str, Any]:
        """Every sample of the activity, columnar, ordered by elapsed time.

        Indoor activities are included; their `lat`/`lon` are all null.
        """
        cols = ("elapsed_s", "distance_m", "hr", "speed_mps", "cadence_spm",
                "altitude_m", "lat", "lon")
        # Running power and dynamics: sent only when the watch recorded them, so an
        # activity from one that did not carries no empty columns.
        extra = ("power_w", "gct_ms", "vert_osc_cm", "vert_ratio", "stride_cm", "impact_factor",
                 "stamina_pct", "gap_mps")
        with store() as st:
            if not ov_mod.activity_exists(st, activity_id):
                raise HTTPException(404, f"no activity {activity_id!r}")
            have = [
                c for c in extra if st.scalar(
                    f"SELECT 1 FROM activity_samples WHERE activity_id = ? AND "
                    f"{'power_w > 0' if c == 'power_w' else c + ' IS NOT NULL'} LIMIT 1",
                    (activity_id,))
            ]
            wanted = cols + tuple(have)
            rows = st.conn.execute(
                f"SELECT {', '.join(wanted)} FROM activity_samples "
                "WHERE activity_id = ? ORDER BY elapsed_s",
                (activity_id,),
            ).fetchall()
        out: dict[str, Any] = {"activity_id": activity_id, "sample_count": len(rows)}
        for i, col in enumerate(wanted):
            out[col] = [r[i] for r in rows]
        return out

    @app.get("/api/activities/{activity_id}/plan", response_model=ActivityPlan)
    def api_activity_plan(activity_id: str) -> dict[str, Any]:
        """What the plan asked of this activity and how it went, and the next of its kind."""
        with store() as st:
            if not ov_mod.activity_exists(st, activity_id):
                raise HTTPException(404, f"no activity {activity_id!r}")
            return plan_mod.session_for_activity(st, activity_id)

    @app.get("/api/activities/{activity_id}/weather", response_model=ActivityWeather)
    def api_activity_weather(activity_id: str) -> dict[str, Any]:
        """The weather the activity was done in, as looked up from Open-Meteo."""
        with store() as st:
            if not ov_mod.activity_exists(st, activity_id):
                raise HTTPException(404, f"no activity {activity_id!r}")
            return {"weather": weather_mod.weather_for(st, activity_id)}

    @app.get("/api/activities/{activity_id}/exercise-history", response_model=ExerciseHistory)
    def api_exercise_history(activity_id: str) -> dict[str, Any]:
        """What each exercise of a gym session was the last time it was done."""
        with store() as st:
            if not ov_mod.activity_exists(st, activity_id):
                raise HTTPException(404, f"no activity {activity_id!r}")
            history = gym_mod.exercise_history(st, activity_id)
            if history is None:
                raise HTTPException(404, f"no exercise data for {activity_id!r}")
            return history

    @app.get("/api/activities/{activity_id}/gaps", response_model=ActivityGaps)
    def api_activity_gaps(activity_id: str) -> dict[str, Any]:
        """Where the watch paused and resumed somewhere else, with a guess at the path in
        between from the rest of the rider's history. Empty for most activities."""
        with store() as st:
            if not ov_mod.activity_exists(st, activity_id):
                raise HTTPException(404, f"no activity {activity_id!r}")
            gaps = gaps_mod.activity_gaps(st, activity_id)
        out = []
        for gap in gaps:
            estimate = gap.get("estimate")
            if estimate is not None:
                path = preview_mod.simplify(estimate["path"])
                estimate = {
                    **{k: v for k, v in estimate.items() if k != "path"},
                    "lat": [p[0] for p in path],
                    "lon": [p[1] for p in path],
                }
            out.append({**{k: v for k, v in gap.items() if k != "estimate"}, "estimate": estimate})
        return {"activity_id": activity_id, "gaps": out}

    @app.put("/api/activities/{activity_id}/gaps/path", response_model=ActivityGaps)
    def api_set_gap_path(activity_id: str, payload: GapPathBody) -> dict[str, Any]:
        """Keep the owner's own path across a recording gap, in place of the estimate. It is a
        drawing, never counted in the activity's totals."""
        with store() as st:
            if not ov_mod.activity_exists(st, activity_id):
                raise HTTPException(404, f"no activity {activity_id!r}")
            try:
                found = gaps_mod.set_drawn_path(
                    st, activity_id, payload.before_elapsed_s, payload.points
                )
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            if not found:
                raise HTTPException(404, "that activity has no recording gap there")
        return api_activity_gaps(activity_id)

    @app.delete("/api/activities/{activity_id}/gaps/path", response_model=ActivityGaps)
    def api_clear_gap_path(
        activity_id: str, before_elapsed_s: float = Query(...)
    ) -> dict[str, Any]:
        """Remove the owner's drawn path; the estimate from other activities, if any, returns."""
        with store() as st:
            if not ov_mod.activity_exists(st, activity_id):
                raise HTTPException(404, f"no activity {activity_id!r}")
            gaps_mod.clear_drawn_path(st, activity_id, before_elapsed_s)
        return api_activity_gaps(activity_id)

    @app.get("/api/activities/{activity_id}/exercises", response_model=ActivityExercises)
    def api_activity_exercises(activity_id: str) -> dict[str, Any]:
        """The exercises Garmin summarised for a gym session, from the raw payload.

        Empty (null totals, no exercises) for an activity without exercise data.
        """
        with store() as st:
            body = gym_mod.activity_exercises(st, activity_id)
        if body is None:
            raise HTTPException(404, f"no activity {activity_id!r}")
        return body

    @app.put(
        "/api/activities/{activity_id}/exercises/{index}", response_model=ActivityExercises
    )
    def api_relabel_exercise(
        activity_id: str, index: int, payload: ExerciseRelabelRequest = Body(...)
    ) -> dict[str, Any]:
        """Say what an exercise really was, when Garmin guessed wrong or not at all.

        Stored in `overrides` under `exercise:<index>`, so a re-sync cannot undo it.
        """
        with store() as st:
            entry = _exercise_entry(st, activity_id, index)
            try:
                label = relabels_mod.clean_label(payload.category, payload.sub_category)
            except relabels_mod.BadRelabel as exc:
                raise HTTPException(400, str(exc)) from exc
            relabels_mod.set_relabel(
                st,
                activity_id,
                index,
                label,
                relabels_mod.format_label(entry["garmin_category"], entry["garmin_sub_category"]),
            )
            body = gym_mod.activity_exercises(st, activity_id)
            assert body is not None  # the activity existed a moment ago
            return body

    @app.delete(
        "/api/activities/{activity_id}/exercises/{index}", response_model=ActivityExercises
    )
    def api_revert_exercise(activity_id: str, index: int) -> dict[str, Any]:
        """Drop a relabel, so Garmin's own guess shows through again."""
        with store() as st:
            _exercise_entry(st, activity_id, index)
            relabels_mod.clear_relabel(st, activity_id, index)
            body = gym_mod.activity_exercises(st, activity_id)
            assert body is not None
            return body

    def _exercise_entry(st: Any, activity_id: str, index: int) -> dict[str, Any]:
        """The exercise at `index`, or a 404 naming which half is missing."""
        body = gym_mod.activity_exercises(st, activity_id)
        if body is None:
            raise HTTPException(404, f"no activity {activity_id!r}")
        for entry in body["exercises"]:
            if entry["index"] == index:
                return entry
        raise HTTPException(404, f"activity {activity_id!r} has no exercise {index}")

    # `GET /api/activities/{id}/track` was dropped in T05a: `/streams` carries the same
    # samples columnar, the route assignment is on the activity detail, and the map
    # computes its own bounds. `routes.activity_track` stays; the comparison view uses it.

    # -- editing -------------------------------------------------------------

    @app.get("/api/fields", response_model=FieldsResponse)
    def api_fields() -> dict[str, Any]:
        """The editable-field registry. The UI builds its editors from this."""
        return {"fields": fields_mod.fields_json(),
                "activity_types": list(fields_mod.ACTIVITY_TYPES)}

    @app.patch("/api/activities/{activity_id}", response_model=ActivityEditResult)
    def api_edit_activity(
        activity_id: str, payload: ActivityEditPayload = Body(...)
    ) -> dict[str, Any]:
        """Apply user edits. Writes only to `overrides`; a sync can never undo them."""
        with store() as st:
            try:
                applied = ov_mod.set_many(st, activity_id, payload)
            except ov_mod.UnknownField as exc:
                raise HTTPException(400, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            return {
                "activity": gym_mod.activity_row(st, activity_id),
                "applied": applied,
                "overrides": ov_mod.list_overrides(st, activity_id),
            }

    @app.delete(
        "/api/activities/{activity_id}/overrides/{field}", response_model=RevertFieldResult
    )
    def api_revert_field(activity_id: str, field: str) -> dict[str, Any]:
        """Reset one field to whatever Garmin says."""
        with store() as st:
            try:
                reverted = ov_mod.revert(st, activity_id, field)
            except ov_mod.UnknownField as exc:
                raise HTTPException(400, str(exc)) from exc
            return {
                "reverted": reverted,
                "activity": gym_mod.activity_row(st, activity_id),
                "overrides": ov_mod.list_overrides(st, activity_id),
            }

    @app.delete("/api/activities/{activity_id}/overrides", response_model=RevertAllResult)
    def api_revert_all(activity_id: str) -> dict[str, Any]:
        """Reset every edited field on the activity to whatever Garmin says."""
        with store() as st:
            n = ov_mod.revert_all(st, activity_id)
            return {"reverted": n, "activity": gym_mod.activity_row(st, activity_id)}

    @app.post("/api/overrides/bulk")
    def api_bulk_override(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        ids = payload.get("activity_ids") or []
        field = str(payload.get("field") or "")
        if not isinstance(ids, list):
            raise HTTPException(400, "activity_ids must be a list")
        if not ids:
            raise HTTPException(400, "activity_ids is required")
        with store() as st:
            try:
                return ov_mod.bulk_set(st, ids, field, payload.get("value"))
            except ov_mod.UnknownField as exc:
                raise HTTPException(400, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc

    @app.get("/api/overrides", response_model=OverridesSummary)
    def api_overrides_summary() -> dict[str, Any]:
        with store() as st:
            return ov_mod.stats(st)

    # -- gear ----------------------------------------------------------------

    @app.get("/api/gear", response_model=GearList)
    def api_gear(include_retired: bool = True, kind: str | None = None) -> dict[str, Any]:
        with store() as st:
            return {
                "gear": [
                    {**g, **service_mod.counts_for(st, int(g["gear_id"]))}
                    for g in gear_mod.list_gear(st, include_retired, kind)
                ],
                "defaults": gear_mod.list_defaults(st),
                "kinds": list(gear_mod.GEAR_KINDS),
            }

    @app.post("/api/gear", response_model=GearItem)
    def api_gear_create(payload: GearCreateRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                attrs = gear_mod.clean_attrs(
                    payload.model_dump(exclude_unset=True), gear_mod.CREATABLE
                )
                return gear_mod.create(st, **attrs)
            except gear_mod.GearError as exc:
                raise HTTPException(400, str(exc)) from exc
            except (TypeError, ValueError) as exc:
                raise HTTPException(400, f"bad gear payload: {exc}") from exc

    @app.get("/api/gear/{gear_id}", response_model=GearDetail)
    def api_gear_get(gear_id: int) -> dict[str, Any]:
        with store() as st:
            try:
                item = gear_mod.get(st, gear_id)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            activities = st.query(
                "SELECT v.activity_id, v.day, v.activity_name, v.activity_type, "
                "v.distance_m, v.moving_time_s FROM activity_gear ag "
                "JOIN v_activities v ON v.activity_id = ag.activity_id "
                "WHERE ag.gear_id = ? ORDER BY v.day DESC LIMIT 500",
                (gear_id,),
            )
            item = {**item, **service_mod.counts_for(st, gear_id)}
            return {"gear": item, "activities": activities}

    @app.patch("/api/gear/{gear_id}", response_model=GearItem)
    def api_gear_update(
        gear_id: int, payload: GearWriteRequest = Body(...)
    ) -> dict[str, Any]:
        with store() as st:
            try:
                # exclude_unset, not exclude_none: "clear the nickname" is a null the
                # caller sent on purpose, and dropping it would make the field
                # unclearable.
                attrs = gear_mod.clean_attrs(
                    payload.model_dump(exclude_unset=True), gear_mod._EDITABLE
                )
                return gear_mod.update(st, gear_id, **attrs)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except gear_mod.GearError as exc:
                raise HTTPException(400, str(exc)) from exc
            except (TypeError, ValueError) as exc:
                raise HTTPException(400, f"bad gear payload: {exc}") from exc

    @app.delete("/api/gear/{gear_id}", response_model=GearDeleted)
    def api_gear_delete(gear_id: int) -> dict[str, Any]:
        with store() as st:
            return {"deleted": gear_mod.delete(st, gear_id)}

    # -- gear service (bike maintenance) -------------------------------------

    def _service_call(fn: Any) -> Any:
        """Run a service call, mapping its errors to 404 / 400."""
        try:
            return fn()
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except (service_mod.ServiceError, TypeError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/gear/{gear_id}/service", response_model=ServiceOverview)
    def api_service(gear_id: int) -> dict[str, Any]:
        with store() as st:
            return _service_call(lambda: service_mod.service_overview(st, gear_id))

    @app.post("/api/gear/{gear_id}/service/items", response_model=ServiceItem)
    def api_service_item_create(
        gear_id: int, payload: ServiceItemRequest = Body(...)
    ) -> dict[str, Any]:
        with store() as st:
            def go() -> dict[str, Any]:
                attrs = service_mod.clean_attrs(
                    payload.model_dump(exclude_unset=True),
                    (*service_mod.CREATABLE_ITEM, "interval_km"),
                )
                return service_mod.create_item(st, gear_id, **attrs)

            return _service_call(go)

    @app.post("/api/gear/{gear_id}/service/template", response_model=ServiceTemplateResult)
    def api_service_template(
        gear_id: int, payload: ServiceTemplateRequest = Body(...)
    ) -> dict[str, Any]:
        with store() as st:
            return _service_call(
                lambda: service_mod.apply_template(st, gear_id, payload.template, payload.base_on)
            )

    @app.post("/api/gear/{gear_id}/service/log", response_model=ServiceLogEntry)
    def api_service_log(gear_id: int, payload: ServiceLogRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            def go() -> dict[str, Any]:
                if payload.kind == "measurement" and payload.part and payload.value is not None:
                    return service_mod.log_measurement(
                        st, gear_id, payload.part, payload.value,
                        done_on=payload.done_on, note=payload.note,
                    )
                return service_mod.log_entry(
                    st, gear_id, kind=payload.kind, name=payload.name, part=payload.part,
                    item_id=payload.item_id, done_on=payload.done_on,
                    odometer_m_=payload.odometer_m, value=payload.value, cost=payload.cost,
                    note=payload.note,
                )

            return _service_call(go)

    @app.patch("/api/service/items/{item_id}", response_model=ServiceItem)
    def api_service_item_update(
        item_id: int, payload: ServiceItemRequest = Body(...)
    ) -> dict[str, Any]:
        with store() as st:
            return _service_call(
                lambda: service_mod.update_item(st, item_id, **payload.model_dump(exclude_unset=True))
            )

    @app.delete("/api/service/items/{item_id}", response_model=ServiceDeleted)
    def api_service_item_delete(item_id: int) -> dict[str, Any]:
        with store() as st:
            return {"deleted": service_mod.delete_item(st, item_id)}

    @app.post("/api/service/items/{item_id}/done", response_model=ServiceDoneResult)
    def api_service_done(
        item_id: int, payload: ServiceDoneRequest = Body(default_factory=ServiceDoneRequest)
    ) -> dict[str, Any]:
        with store() as st:
            return _service_call(
                lambda: service_mod.mark_done(
                    st, item_id, done_on=payload.done_on, odometer_m_=payload.odometer_m,
                    cost=payload.cost, note=payload.note,
                )
            )

    @app.delete("/api/service/log/{log_id}", response_model=ServiceDeleted)
    def api_service_log_delete(log_id: int) -> dict[str, Any]:
        with store() as st:
            return {"deleted": service_mod.delete_log(st, log_id)}

    @app.get("/api/service/due", response_model=ServiceDue)
    def api_service_due() -> dict[str, Any]:
        with store() as st:
            items = service_mod.due_items(st)
            return {
                "items": items,
                "overdue": sum(1 for i in items if i["status"] == "overdue"),
                "soon": sum(1 for i in items if i["status"] == "soon"),
            }

    @app.put("/api/activities/{activity_id}/gear", response_model=ActivityGearResult)
    def api_set_activity_gear(
        activity_id: str, payload: ActivityGearRequest = Body(...)
    ) -> dict[str, Any]:
        """Replace an activity's gear set — the dialog's dropdown, retroactively."""
        with store() as st:
            try:
                if payload.gear_ids is not None:
                    return gear_mod.set_for_activity(st, activity_id, payload.gear_ids)
                if payload.gear_id is None:
                    raise HTTPException(400, "expected gear_id or gear_ids")
                return gear_mod.assign(st, activity_id, payload.gear_id)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc

    @app.delete(
        "/api/activities/{activity_id}/gear/{gear_id}",
        response_model=ActivityGearRemoved,
    )
    def api_unassign_gear(activity_id: str, gear_id: int) -> dict[str, Any]:
        with store() as st:
            return {"removed": gear_mod.unassign(st, activity_id, gear_id)}

    @app.post("/api/gear/{gear_id}/bulk-assign", response_model=GearBulkAssignResult)
    def api_gear_bulk(
        gear_id: int,
        payload: GearBulkAssignRequest = Body(default_factory=GearBulkAssignRequest),
    ) -> dict[str, Any]:
        """Apply gear across a filtered date range — for importing gear-less history."""
        with store() as st:
            try:
                return gear_mod.bulk_assign(
                    st,
                    gear_id,
                    start=payload.start,
                    end=payload.end,
                    activity_type=payload.activity_type,
                    only_unassigned=payload.only_unassigned,
                    dry_run=payload.dry_run,
                )
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc

    @app.post("/api/gear/defaults", response_model=GearDefaultsResult)
    def api_gear_default(payload: GearDefaultRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return gear_mod.set_default(st, payload.activity_type, payload.gear_id)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc

    @app.delete(
        "/api/gear/defaults/{activity_type}/{gear_id}",
        response_model=GearDefaultCleared,
    )
    def api_gear_default_clear(activity_type: str, gear_id: int) -> dict[str, Any]:
        with store() as st:
            return {"cleared": gear_mod.clear_default(st, activity_type, gear_id)}

    # -- routes & maps -------------------------------------------------------

    @app.get("/api/routes", response_model=RouteList)
    def api_routes(type: str | None = None) -> dict[str, Any]:
        # Lap times read every attempt's track, so the list is kept until the data
        # changes, as the route pages are.
        def compute() -> dict[str, Any]:
            with store() as st:
                rows = routes_mod.list_routes(st, type)
                medians = _route_median_times(st)
                for row in rows:
                    row["median_moving_time_s"] = medians.get(int(row["route_id"]))
                return {"routes": rows}

        return cached(settings, f"routes:{type}", compute)

    @app.get("/api/routes/{route_id}/similar", response_model=RouteSimilarList)
    def api_route_similar(route_id: int) -> dict[str, Any]:
        # Scoring reads every candidate's geometry, so it is kept until the data
        # changes, as the list and the route pages are.
        def compute() -> dict[str, Any]:
            with store() as st:
                try:
                    return {"candidates": routes_mod.similar_routes(st, route_id)}
                except LookupError as exc:
                    raise HTTPException(404, str(exc)) from exc

        return cached(settings, f"route-similar:{route_id}", compute)

    @app.get("/api/routes/{route_id}", response_model=RouteDetail)
    def api_route(route_id: int) -> dict[str, Any]:
        # Lap times read every attempt's track: ~0.5 s on a route run 80 times, so
        # the answer is kept until the data changes.
        with store() as st:
            try:
                return cached(
                    settings,
                    f"route:{route_id}",
                    lambda: _columnar_route_detail(routes_mod.route_detail(st, route_id)),
                )
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc

    @app.get("/api/routes/{route_id}/segments", response_model=RouteSegments)
    def api_route_segments(route_id: int) -> dict[str, Any]:
        """Where you speed up and slow down, across every attempt at this route."""
        with store() as st:
            try:
                return _columnar_segments(routes_mod.segment_profile(st, route_id))
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc

    @app.patch("/api/routes/{route_id}", response_model=RouteRenameResult)
    def api_route_rename(
        route_id: int, payload: RouteRenameRequest = Body(...)
    ) -> dict[str, Any]:
        with store() as st:
            try:
                return routes_mod.rename(st, route_id, payload.name)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc

    @app.post("/api/routes/{route_id}/merge", response_model=RouteMergeResult)
    def api_route_merge(route_id: int, payload: RouteMergeRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return routes_mod.merge(st, route_id, payload.route_ids)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc

    @app.post("/api/routes/{route_id}/split", response_model=RouteSplitResult)
    def api_route_split(route_id: int, payload: RouteSplitRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return routes_mod.split(st, route_id, payload.activity_ids, payload.name)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc

    @app.delete("/api/routes/{route_id}", response_model=RouteDeleteResult)
    def api_route_delete(route_id: int) -> dict[str, Any]:
        with store() as st:
            return {"deleted": routes_mod.delete_route(st, route_id)}

    @app.put("/api/activities/{activity_id}/route", response_model=ActivityRouteResult)
    def api_move_activity(
        activity_id: str, payload: ActivityRouteRequest = Body(...)
    ) -> dict[str, Any]:
        with store() as st:
            try:
                return routes_mod.move_activity(st, activity_id, payload.route_id)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc

    @app.get("/api/routes/compare/tracks", response_model=CompareTracks)
    def api_route_compare(
        ids: str = Query(..., description="comma-separated activity ids"),
    ) -> dict[str, Any]:
        """Two (or more) attempts overlaid, for the comparison view."""
        wanted = [i.strip() for i in ids.split(",") if i.strip()]
        if not 1 <= len(wanted) <= 5:
            raise HTTPException(400, "give between 1 and 5 activity ids")
        with store() as st:
            return _columnar_compare(st, routes_mod.compare(st, wanted))

    @app.get("/api/heatmap", response_model=Heatmap)
    def api_heatmap(
        type: str | None = None,
        start: str | None = None,
        end: str | None = None,
        precision: int = Query(routes_mod.HEATMAP_PRECISION, ge=2, le=6),
    ) -> dict[str, Any]:
        """Every GPS point ever recorded, snapped to a grid and counted."""
        return heatmap_cached(settings, type, start, end, precision)

    @app.post("/api/routes/recluster", response_model=ReclusterStatus, status_code=202)
    def api_recluster(
        payload: ReclusterRequest = Body(default_factory=ReclusterRequest),
    ) -> dict[str, Any]:
        """Start a re-run of the clustering in the background and answer at once.

        Routes the user has pinned are left alone. Poll `GET /api/routes/recluster/status` for
        the counts. Refused while a sync or another re-clustering is running, since both
        write the same tables."""
        if recluster.running or job.running or auto.running:
            raise HTTPException(409, "A sync or a re-clustering is already running.")
        threshold = routes_mod.MATCH_THRESHOLD if payload.threshold is None else payload.threshold

        def run() -> dict[str, Any]:
            with store() as st:
                return routes_mod.cluster_all(st, threshold=threshold, fresh=payload.fresh)

        recluster.start(run)
        return recluster.status()

    @app.get("/api/routes/recluster/status", response_model=ReclusterStatus)
    def api_recluster_status() -> dict[str, Any]:
        return recluster.status()

    # -- lab results ------------------------------------------------------------

    def _lab_call(fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except labs_mod.LabError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/labs", response_model=Labs)
    def api_labs() -> dict[str, Any]:
        with store() as st:
            return {"tests": labs_mod.tests(st), "reports": labs_mod.reports(st)}

    @app.post("/api/labs/import", response_model=LabImportResult)
    def api_labs_import(payload: LabImportRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            return _lab_call(lambda: labs_mod.import_csv(st, payload.content))

    @app.post("/api/labs/results", response_model=LabSaved)
    def api_lab_result_save(payload: LabResultRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            return {"saved": _lab_call(lambda: labs_mod.add_result(st, payload.model_dump()))}

    @app.delete("/api/labs/results/{result_id}", response_model=LabDeleted)
    def api_lab_result_delete(result_id: int) -> dict[str, Any]:
        with store() as st:
            _lab_call(lambda: labs_mod.delete_result(st, result_id))
            return {"deleted": True}

    @app.put("/api/labs/targets", response_model=LabSaved)
    def api_lab_target_set(payload: LabTargetRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            _lab_call(lambda: labs_mod.set_target(st, payload.test, payload.kind, payload.value))
            return {"saved": "updated"}

    @app.delete("/api/labs/targets", response_model=LabDeleted)
    def api_lab_target_clear(test: str = Query(..., max_length=120)) -> dict[str, Any]:
        with store() as st:
            labs_mod.clear_target(st, test)
            return {"deleted": True}

    @app.put("/api/labs/reports", response_model=LabReportSaved)
    async def api_lab_report_add(
        request: Request,
        day: str = Query(..., max_length=10),
        filename: str = Query("report", max_length=200),
    ) -> dict[str, Any]:
        """Take one report file (PDF or picture) as the raw request body and keep it beside
        its date. Nothing is read out of it."""
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > labs_mod.MAX_REPORT_BYTES:
                raise HTTPException(413, "that file is larger than 15 MB")
        with store() as st:
            return {"id": _lab_call(lambda: labs_mod.add_report(st, day, filename, bytes(data)))}

    @app.get("/api/labs/reports/{report_id}", response_class=Response)
    def api_lab_report_file(report_id: int) -> Response:
        with store() as st:
            name, content_type, data = _lab_call(lambda: labs_mod.report_file(st, report_id))
        return Response(data, media_type=content_type, headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{urllib.parse.quote(name)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        })

    @app.delete("/api/labs/reports/{report_id}", response_model=LabDeleted)
    def api_lab_report_delete(report_id: int) -> dict[str, Any]:
        with store() as st:
            _lab_call(lambda: labs_mod.delete_report(st, report_id))
            return {"deleted": True}

    # -- import a Garmin export ZIP -------------------------------------------

    @app.put("/api/import/garmin-export", response_model=GarminExportStatus, status_code=202)
    async def api_import_garmin_export(
        request: Request, filename: str = Query("garmin-export.zip", max_length=200)
    ) -> dict[str, Any]:
        """Take Garmin's "Export Your Data" ZIP as the raw request body and read it in the
        background. No sign-in to Garmin is involved.

        The body is streamed to a file in the data folder (not held in memory, and not
        multipart, so a few hundred MB is fine), checked to be a ZIP, then read by
        `ingest/export_zip.py`. Poll `GET /api/import/garmin-export/status`. Reading the same
        export twice is safe. Refused while a sync or another import is running."""
        if job.running or auto.running or recluster.running or export_import.running:
            raise HTTPException(409, "A sync or an import is already running.")
        folder = settings.data_dir / "imports"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"upload-{int(time.time())}.zip"
        size = 0
        try:
            with open(target, "wb") as fh:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_EXPORT_BYTES:
                        raise HTTPException(413, "That file is larger than 6 GB, so it is not a Garmin export.")
                    fh.write(chunk)
            if size < 22 or not zipfile.is_zipfile(target):
                raise HTTPException(400, "That is not a ZIP file. Upload the ZIP Garmin emailed you, as it is.")
        except BaseException:
            target.unlink(missing_ok=True)
            raise

        def run(progress: Callable[[int, int], None]) -> dict[str, Any]:
            try:
                with Store.open(settings) as st:
                    return export_zip_mod.import_zip(st, target, progress=progress)
            finally:
                target.unlink(missing_ok=True)  # the data is in the database; do not keep a second copy

        export_import.start(run, filename=os.path.basename(filename))
        return export_import.status()

    @app.get("/api/import/garmin-export/status", response_model=GarminExportStatus)
    def api_import_garmin_export_status() -> dict[str, Any]:
        return export_import.status()

    # -- sync ----------------------------------------------------------------

    # exclude_unset: the resume cursor only ever holds the keys its phase wrote.
    @app.get("/api/sync/status", response_model=SyncStatus,
             response_model_exclude_unset=True)
    def api_sync_status() -> dict[str, Any]:
        with store() as st:
            out = backfill_mod.status(st)
            out["thread_running"] = job.running
            out["last_error"] = job.last_error
            out["watermarks"] = st.watermarks()
            return out

    @app.get("/api/sync/estimate", response_model=SyncEstimate)
    def api_sync_estimate() -> dict[str, Any]:
        with store() as st:
            return backfill_mod.estimate(st)

    @app.post("/api/sync/start", response_model=SyncStarted)
    def api_sync_start(
        payload: SyncStartRequest = Body(default_factory=SyncStartRequest),
    ) -> dict[str, Any]:
        """Kick off a full backfill in the background. Safe to call after a crash."""
        if not auth_mod.garmin_status(settings)["connected"]:
            raise HTTPException(
                409, "no Garmin account connected; run `odeda login` first"
            )
        if job.running or export_import.running:
            raise HTTPException(409, "a sync or an import is already running")
        if auto.running:
            raise HTTPException(409, "an automatic sync is running")

        phases = payload.phases or list(backfill_mod.PHASES)
        limit = payload.detail_limit

        def target(should_stop: Callable[[], bool]) -> None:
            with Store.open(settings) as st:
                backfill_mod.run(
                    st,
                    settings,
                    phases=phases,
                    detail_limit=int(limit) if limit else None,
                    echo=None,
                    should_stop=should_stop,
                )

        job.start(target)
        return {"status": "started", "phases": phases}

    @app.get("/api/sync/auto", response_model=AutoSyncStatus)
    def api_sync_auto() -> dict[str, Any]:
        """Whether the app syncs on its own, how often, and how the last run went."""
        with store() as st:
            return auto_mod.status(st, auto)

    @app.get("/api/backup")
    def api_backup() -> FileResponse:
        """One zip with the database (and so the raw archive) and the course files.

        Sign-in tokens are left out on purpose; see `odeda/backup.py`. A demo has nothing
        of its own to keep, and the file is large, so it is refused there."""
        if settings.demo:
            raise HTTPException(403, "A demo has nothing to back up.")
        fd, name = tempfile.mkstemp(prefix="odeda-backup-", suffix=".zip")
        os.close(fd)
        tmp = Path(name)
        try:
            backup_mod.make_backup(settings, tmp)
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            raise HTTPException(500, f"Could not make the backup: {exc}") from exc
        return FileResponse(
            tmp,
            media_type="application/zip",
            filename=backup_mod.backup_filename(),
            # Already compressed; this keeps the gzip middleware from doing it twice.
            headers={"Content-Encoding": "identity"},
            background=BackgroundTask(tmp.unlink, missing_ok=True),
        )

    @app.post("/api/sync/stop", response_model=SyncStopResult)
    def api_sync_stop() -> dict[str, Any]:
        return {"stopping": job.stop()}

    @app.get("/api/basics", response_model=Basics)
    def api_basics() -> dict[str, Any]:
        with store() as st:
            return basics_mod.read(st, settings)

    @app.put("/api/basics", response_model=BasicsSaved)
    def api_basics_save(payload: BasicsRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                return basics_mod.save(
                    st, settings, payload.timezone, payload.hr_rest, payload.hr_max
                )
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc

    def _race_place_view(st) -> dict[str, Any]:
        race = plan_mod.goal_race(st)
        got = race_place_mod.resolve(st, race)
        part = lambda key: {"value": got[key], "source": got[f"{key}_from"]}  # noqa: E731
        return {
            "saved": race_place_mod.saved(st),
            "name": part("name"), "timezone": part("timezone"),
            "lat": part("lat"), "lon": part("lon"),
            "complete": got["complete"],
            "race": None if race is None else race["name"],
        }

    @app.get("/api/race/place", response_model=RacePlace)
    def api_race_place() -> dict[str, Any]:
        with store() as st:
            return _race_place_view(st)

    @app.put("/api/race/place", response_model=RacePlace)
    def api_race_place_save(payload: RacePlaceRequest = Body(...)) -> dict[str, Any]:
        with store() as st:
            try:
                race_place_mod.save(st, payload.name, payload.timezone, payload.lat, payload.lon)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            return _race_place_view(st)

    @app.get("/api/race/place/lookup", response_model=RacePlaceLookup)
    def api_race_place_lookup(q: str) -> dict[str, Any]:
        """Places matching a name, for filling the fields. Only the name leaves the machine."""
        try:
            return {"matches": race_place_mod.lookup(q)}
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except Exception as exc:  # the service being down is not a crash
            raise HTTPException(502, f"the place search failed: {exc}") from exc

    @app.put("/api/units", response_model=UnitsSaved)
    def api_units_save(payload: UnitsRequest = Body(...)) -> dict[str, Any]:
        """A Metric or Imperial preset and/or a unit per measure. Only the display changes,
        so nothing is recomputed."""
        with store() as st:
            try:
                return basics_mod.save_units(st, payload.units, payload.measures)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc

    @app.post("/api/auth/password", response_model=PasswordChanged)
    def api_password_change(
        request: Request, response: Response, payload: PasswordChangeRequest = Body(...)
    ) -> dict[str, Any]:
        """Choose or change the password from Settings. Needs the current one."""
        was_required = app.state.auth_required
        token = request.cookies.get(auth_mod.COOKIE_NAME)
        with store() as st:
            try:
                auth_mod.change_password(st, payload.current, payload.new, keep_token=token)
            except PermissionError as exc:
                time.sleep(1.0)  # the same one-second cost as a wrong login
                raise HTTPException(403, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            app.state.auth_required = auth_mod.auth_required(st)
            if not was_required:
                # The page was open without a gate; keep this browser signed in.
                _set_cookie(response, auth_mod.create_session(st, settings.session_ttl_days, "web"))
        return {"status": "ok", "auth_required": app.state.auth_required}

    @app.get("/api/setup", response_model=SetupStatus)
    def api_setup() -> dict[str, Any]:
        with store() as st:
            n = st.query("SELECT COUNT(*) AS n FROM activities")[0]["n"]
            return {
                "activities": int(n),
                "garmin_connected": bool(auth_mod.garmin_status(settings).get("connected")),
                "basics_saved": basics_mod.read(st, settings)["saved"],
                "password_set": auth_mod.password_is_set(st),
            }

    @app.get("/api/config", response_model=AppConfig)
    def api_config() -> dict[str, Any]:
        """Non-secret configuration, so the dashboard can label its own assumptions."""
        with store() as st:
            race = plan_mod.goal_race(st)
        return {
            # The race is the calendar's, not the deployment's (T57) — the same move
            # D12 made for the targets. Null when no race is named ahead.
            "race": race,
            "athlete": {"hr_rest": settings.hr_rest, "hr_max": settings.hr_max,
                        "sex": settings.sex},
            # No targets block: they belong to the plan, not to the deployment, and
            # are on /api/plan and /api/race (D12).
            "auth_required": app.state.auth_required,
            "demo": settings.demo,
            "version": __version__,
        }

    @app.get("/api/raw/{endpoint}/{ref_key}")
    def api_raw(endpoint: str, ref_key: str) -> JSONResponse:
        """The verbatim archived payload. Proves raw-first ingestion actually kept it."""
        with store() as st:
            rows = st.query(
                "SELECT source, endpoint, ref_key, fetched_at, payload FROM raw_documents "
                "WHERE endpoint = ? AND ref_key = ? ORDER BY id DESC LIMIT 1",
                (endpoint, ref_key),
            )
            if not rows:
                raise HTTPException(404, f"no raw document for {endpoint}/{ref_key}")
            row = rows[0]
            return JSONResponse(
                {
                    "source": row["source"],
                    "endpoint": row["endpoint"],
                    "ref_key": row["ref_key"],
                    "fetched_at": row["fetched_at"],
                    "payload": json.loads(row["payload"]),
                }
            )

    # -- the SPA -------------------------------------------------------------
    # Last, and only for what no route matched: /api, /openapi.json and /docs win.
    _mount_ui(app, settings)

    return app


def _wrapped_page(request: Request, index: Path) -> HTMLResponse:
    """index.html with the public recap page's link preview. Instagram, WhatsApp and the
    rest read these tags from the HTML as sent, without running the page."""
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("host", request.url.netloc)
    site = html.escape(f"{proto}://{host}", quote=True)
    title = "Your year, drawn in lines"
    about = "Turn a year of runs, rides and walks into a 15 second video. Free, in your browser."
    tags = "".join(
        f'<meta {kind}="{name}" content="{value}" />'
        for kind, name, value in (
            ("name", "description", about),
            ("property", "og:type", "website"),
            ("property", "og:title", title),
            ("property", "og:description", about),
            ("property", "og:url", f"{site}/wrapped"),
            ("property", "og:image", f"{site}/wrapped-og.png"),
            ("property", "og:image:width", "1200"),
            ("property", "og:image:height", "630"),
            ("name", "twitter:card", "summary_large_image"),
        )
    )
    page = index.read_text(encoding="utf-8")
    page = page.replace("<title>Odeda</title>", f"<title>{title}</title>")
    return HTMLResponse(
        page.replace("</head>", f"{tags}</head>", 1), headers={"Cache-Control": "no-cache"}
    )


def _mount_ui(app: FastAPI, settings: Settings) -> None:
    """Serve the React build: hashed bundles under /assets, index.html for the rest.

    Client-side routing means `/activities/123` is a page the server has never heard
    of, so a GET that matched no route, is not under /api/ or /assets/, and is not a
    real top-level file of the build gets index.html and the router takes it from
    there. It is a 404 handler rather than a catch-all route on purpose: a route
    would match every path, turning a POST to a mistyped endpoint into a 405 and a
    GET on a POST-only endpoint into a 404. As a handler, the API's own status codes
    are untouched, and a mistyped `/api/...` stays a JSON 404 rather than a 200 of
    HTML. A missing `/assets/...` chunk stays a 404 too, not HTML under a .js name.
    """
    ui = settings.ui_dir.resolve()
    index = ui / "index.html"
    built = index.is_file()
    if built and (ui / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(ui / "assets")), name="assets")

    @app.exception_handler(StarletteHTTPException)
    async def spa_fallback(request: Request, exc: StarletteHTTPException) -> Response:
        path = request.url.path
        if (
            exc.status_code != 404
            or request.method not in ("GET", "HEAD")
            or path == "/api"
            or path.startswith(("/api/", "/assets/"))
        ):
            return await http_exception_handler(request, exc)
        if not built:
            return PlainTextResponse(UI_NOT_BUILT, status_code=503)
        # The front page: at /welcome on any instance, and at / on the public demo only,
        # so a self-hosted install still opens straight into the app.
        welcome = ui / "welcome.html"
        if (path == "/welcome" or (settings.demo and path == "/")) and welcome.is_file():
            return FileResponse(str(welcome), headers={"Cache-Control": "no-cache"})
        name = path.lstrip("/")
        if name and "/" not in name:
            candidate = (ui / name).resolve()
            # resolve() folds away any `..` or symlink; the parent check is what
            # actually keeps a crafted path inside the build directory.
            if candidate.parent == ui and candidate.is_file():
                return FileResponse(str(candidate))
        if path == "/wrapped":
            return _wrapped_page(request, index)
        # index.html names the hashed bundles, so it must be revalidated after a
        # rebuild; the bundles themselves are immutable by name.
        return FileResponse(str(index), headers={"Cache-Control": "no-cache"})


def _race(st: Store, weeks: int = ready_mod.RACE_WEEKS) -> dict[str, Any]:
    """`compute_race`, plus `projection.from_seconds`: the time of the best effort the
    projection starts from, which the analytics only return as a string.

    The source is found the way `compute_race` found it: among the recent bests, or
    all-time bests when there are no recent ones, the entry at `from_distance_m`
    (there is one best per standard distance).
    """
    race = ready_mod.compute_race(st, weeks_back=weeks)
    proj = race["projection"]
    if proj is not None:
        bests = race["recent_bests"] or perf.personal_bests(st)
        source = next(b for b in bests if b["distance_m"] == proj["from_distance_m"])
        race["projection"] = {**proj, "from_seconds": source["seconds"]}
    return race


def _columnar_compare(store: Store, result: dict[str, Any]) -> dict[str, Any]:
    """Compare tracks reshaped into `/streams`' columns, with each activity's type.

    A compared activity then arrives in the browser in exactly the shape one on its
    own page does, so the same adapter derives its smoothed pace and its GeoJSON line.
    The type is not in `routes.compare`'s own select and the view needs it to know
    whether a pace reads in /km or km/h, so it is looked up here.
    """
    ids = [a["activity"]["activity_id"] for a in result["attempts"]]
    types = _activity_types(store, ids)
    return {
        "count": result["count"],
        "attempts": [
            {
                "activity": {
                    **attempt["activity"],
                    "activity_type": types.get(attempt["activity"]["activity_id"], "other"),
                },
                "streams": _track_streams(attempt["track"]),
            }
            for attempt in result["attempts"]
        ],
    }


def _activity_types(store: Store, ids: Sequence[str]) -> dict[str, str]:
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    rows = store.query(
        f"SELECT activity_id, activity_type FROM v_activities "
        f"WHERE activity_id IN ({placeholders})",
        list(ids),
    )
    return {r["activity_id"]: r["activity_type"] for r in rows}


def _track_streams(track: dict[str, Any]) -> dict[str, Any]:
    """One `activity_track` turned columnar. `fields` names the tuple's positions."""
    points: list[Sequence[Any]] = track["points"]
    columns = {name: [p[i] for p in points] for i, name in enumerate(track["fields"])}
    return {"activity_id": track["activity_id"], "sample_count": len(points), **columns}


def _polyline(points: Sequence[Sequence[Any]]) -> dict[str, list[Any]]:
    """`[lat, lon, ...]` points become columns, for the reason `_columnar_heatmap` does."""
    return {"lat": [p[0] for p in points], "lon": [p[1] for p in points]}


def _columnar_route_detail(detail: dict[str, Any]) -> dict[str, Any]:
    """A route's `[lat, lon, altitude_m, cumulative_m]` polyline, columnar."""
    route = detail["route"]
    points = route["points"]
    return {
        **detail,
        "route": {
            **route,
            "points": {
                **_polyline(points),
                "altitude_m": [p[2] for p in points],
                "distance_m": [p[3] for p in points],
            },
        },
    }


def _columnar_segments(profile: dict[str, Any]) -> dict[str, Any]:
    """Each segment's slice of the polyline, columnar.

    `fastest_segments` and `slowest_segments` hold the same dicts as `segments`, so
    each list is rebuilt rather than edited: converting twice would be a bug.
    """
    def columnar(segment: dict[str, Any]) -> dict[str, Any]:
        return {**segment, "path": _polyline(segment["path"])}

    return {
        **profile,
        "segments": [columnar(s) for s in profile["segments"]],
        "fastest_segments": [columnar(s) for s in profile.get("fastest_segments", [])],
        "slowest_segments": [columnar(s) for s in profile.get("slowest_segments", [])],
    }


def _route_median_times(store: Store) -> dict[int, float]:
    """Each route's median moving time, over the attempts that count.

    SQLite has no median aggregate, so the times come back in one grouped read and
    the median is taken here. Same source as `list_routes`' best and average, so the
    three numbers in a row always describe the same set of attempts.
    """
    times: dict[int, list[float]] = {}
    for row in store.query(
        "SELECT m.route_id, v.moving_time_s FROM route_members m "
        "JOIN v_activities_included v ON v.activity_id = m.activity_id "
        "WHERE v.moving_time_s IS NOT NULL AND v.moving_time_s > 0"
    ):
        times.setdefault(int(row["route_id"]), []).append(float(row["moving_time_s"]))
    return {rid: round(statistics.median(values), 1) for rid, values in times.items()}


def _columnar_heatmap(grid: dict[str, Any]) -> dict[str, Any]:
    """`[lat, lon, n]` triples become three equal-length columns, as `/streams` does.

    Tens of thousands of two-element arrays cost far more JSON than three arrays of
    numbers, and the browser reads a column straight into a typed loop.
    """
    lat, lon, count = zip(*grid["points"]) if grid["points"] else ((), (), ())
    return {
        "precision": grid["precision"],
        "cells": grid["cells"],
        "max_count": grid["max_count"],
        "lat": list(lat),
        "lon": list(lon),
        "count": list(count),
    }

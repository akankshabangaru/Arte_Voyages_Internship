"""Small local API for the travel enquiry extractor, the hotel rate model and the occasion planner.

Run from the project root:
    python app/uc2_api.py                 (then open http://127.0.0.1:8001/docs)
    python app/uc2_api.py --port 8002 --no-model

Endpoints:
    POST /extract         {"text": "...", "mode": "rules" | "rules_model" | "rules_tagger" | ...}
    POST /extract/batch   {"texts": ["...", "..."], "mode": ...}   at most 50 texts
    POST /rates/predict   one hotel booking -> reference nightly rate (EUR) and a 10-90% range
    GET  /rates/options   allowed values and defaults for /rates/predict
    POST /occasion/plan   {"text": "..."} -> draft special-occasion suggestions (common use case),
                          with a rough UC 2.1 price for suggestions linked to a hotel stay
    GET  /health          whether the model files, the trained taggers and the rate model are loaded

Privacy: the API never logs or echoes enquiry text. Error messages describe
the problem without repeating the input, and access logging is switched off.
The server listens on 127.0.0.1 only.
"""

import argparse
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Callable, Literal, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from pydantic import BaseModel, ConfigDict, Field, field_validator  # noqa: E402

from src.common_occasion.planner import OccasionPlan, plan as occasion_plan  # noqa: E402
from src.uc21_rates import predict as rates  # noqa: E402
from src.uc2_extractor import semantic, tagger  # noqa: E402
from src.uc2_extractor.extract import extract_profile  # noqa: E402
from src.uc2_extractor.schema import ClientProfile  # noqa: E402

MAX_CHARS = 20_000
MAX_BODY_BYTES = 200_000
MAX_BATCH = 50
MAX_BATCH_BODY_BYTES = MAX_BATCH * MAX_CHARS * 4 + 10_000
Mode = Literal["rules", "rules_model", "rules_tagger", "rules_tagger_v2", "rules_tagger_v2_selective", "rules_xlmr"]
MODE_HELP = ("'rules' (default), 'rules_model' to add the optional model layer, 'rules_tagger' to let the first "
             "trained tagger fill what the rules left empty, 'rules_tagger_v2' for the second tagger, also "
             "trained on synthetic enquiries, 'rules_tagger_v2_selective' for the second tagger limited to the "
             "fields where it beat the rules on the gold set, or 'rules_xlmr' for the fine-tuned transformer "
             "tagger (rules only until it is trained). Tagger values are marked source 'crf' in schema 1.0.")


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(description="The enquiry, in English, French or German.", max_length=MAX_CHARS)
    mode: Mode = Field(default="rules", description=MODE_HELP)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text is empty")
        return v


class OccasionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(description="The enquiry, in English, French or German.", max_length=MAX_CHARS)
    occasions: Optional[list[str]] = Field(default=None, max_length=10,
                                           description="Set the occasion by hand, e.g. ['anniversary']. "
                                                       "Leave empty to use the occasions found in the enquiry.")
    destinations: Optional[list[str]] = Field(default=None, max_length=20,
                                              description="Set the destinations by hand, e.g. ['Udaipur'].")

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text is empty")
        return v


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texts: list[Annotated[str, Field(max_length=MAX_CHARS)]] = Field(
        min_length=1, max_length=MAX_BATCH, description=f"1 to {MAX_BATCH} enquiries, each at most {MAX_CHARS} characters."
    )
    mode: Mode = Field(default="rules", description=MODE_HELP)

    @field_validator("texts")
    @classmethod
    def _none_blank(cls, v: list[str]) -> list[str]:
        blank = [str(i) for i, t in enumerate(v) if not t.strip()]
        if blank:
            raise ValueError(f"text number {', '.join(blank)} is empty (counting from 0)")
        return v


class BatchResponse(BaseModel):
    mode_requested: Mode
    mode_used: Mode
    note: Optional[str] = None
    count: int
    profiles: list[ClientProfile]


class RateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hotel: str = Field(description="'Resort Hotel' or 'City Hotel'")
    arrival_date: str = Field(description="YYYY-MM-DD")
    nights: int
    adults: int
    children: int = 0
    room_type: str = Field(description="reserved room type letter, see /rates/options")
    meal: str = Field(description="BB, HB, FB, SC or Undefined, see /rates/options")
    channel: str = Field(description="distribution channel, see /rates/options")
    lead_time: int = Field(description="days between booking and arrival")
    market_segment: Optional[str] = None
    customer_type: Optional[str] = None
    is_repeated_guest: Optional[int] = None
    parking: Optional[int] = None
    special_requests: Optional[int] = None
    babies: Optional[int] = None
    include_seasonality: bool = Field(default=False, description="also return the rate for each month of 2017")


class MonthRate(BaseModel):
    month: int
    rate: float
    low: float
    high: float


class RateResponse(BaseModel):
    rate: float = Field(description="predicted average nightly rate, EUR")
    low: float = Field(description="10th percentile model")
    high: float = Field(description="90th percentile model")
    currency: Literal["EUR"]
    range_method: str = Field(default="raw", description="'calibrated' (conformal) or 'raw' quantile models")
    note: str
    seasonality: Optional[list[MonthRate]] = None


RATE_NOTE = ("Reference rate from two Portuguese hotels, 2015-2016 price levels. Not a quote, and not South Asian "
             "luxury hotels. The 10-90% range is calibrated to hold about 80% of 2016 bookings; on 2017 bookings it "
             "held less, so it is not a guarantee.")


class ExtractResponse(BaseModel):
    mode_requested: Mode
    mode_used: Mode
    note: Optional[str] = Field(default=None, description="Set when the model or tagger was requested but not available.")
    profile: ClientProfile = Field(
        description="Validated client profile: values, evidence (source text with its position), "
                    "flags, and provenance (rule, model or crf, with the confidence of model and crf values)."
    )


class Health(BaseModel):
    status: Literal["ok"]
    model_loaded: bool
    model_message: str
    threshold: Optional[float]
    tagger_loaded: bool
    tagger_message: str
    tagger_v2_loaded: bool
    tagger_v2_message: str
    tagger_v2_selective_loaded: bool
    xlmr_loaded: bool
    xlmr_message: str
    rate_model_loaded: bool


def _short_errors(exc: RequestValidationError) -> list[str]:
    """Describe validation errors without repeating the submitted input."""
    out = []
    for err in exc.errors():
        where = ".".join(str(p) for p in err.get("loc", ()) if p != "body") or "body"
        kind = err.get("type", "")
        if kind == "string_too_long":
            msg = f"must be at most {MAX_CHARS} characters"
        elif kind == "too_long":
            msg = f"must have at most {MAX_BATCH} texts"
        elif kind == "too_short":
            msg = "must have at least one text"
        elif kind == "list_type":
            msg = "must be a list of texts"
        elif kind == "missing":
            msg = "is required"
        elif kind == "literal_error":
            msg = ("must be 'rules', 'rules_model', 'rules_tagger', 'rules_tagger_v2', 'rules_tagger_v2_selective' "
                   "or 'rules_xlmr'")
        elif kind == "extra_forbidden":
            msg = "is not an accepted field"
        elif kind in ("json_invalid", "model_attributes_type", "dict_type"):
            where, msg = "body", "must be a JSON object such as {\"text\": \"...\", \"mode\": \"rules\"}"
        elif kind == "value_error":
            msg = str(err.get("ctx", {}).get("error", "is not valid"))
        else:
            msg = "is not valid"
        out.append(f"{where} {msg}")
    return out


def create_app(load_model: bool = True, embedder: Optional[Callable] = None, load_tagger: bool = True,
               crf_tagger=None, crf_tagger_v2=None, load_rates: bool = True, crf_tagger_v2_selective=None,
               xlmr_tagger=None) -> FastAPI:
    """Build the API. `embedder` and the `crf_tagger` arguments replace the real ones (used in tests)."""
    state = {"embed": None, "message": "model not loaded", "tagger": None, "tagger_message": "tagger not loaded",
             "tagger_v2": None, "tagger_v2_message": "new tagger not loaded", "tagger_v2s": None,
             "xlmr": None, "xlmr_message": "transformer tagger not loaded", "rates": False}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if embedder is not None:
            state["embed"], state["message"] = embedder, "test embedder in use"
        elif not load_model:
            state["message"] = "model switched off (--no-model); rules only"
        else:
            try:
                embed = semantic.default_embedder()
                embed(["warm-up"])
                state["embed"] = embed
                state["message"] = f"model loaded (threshold {semantic.DEFAULT_THRESHOLD})"
            except Exception as exc:  # missing files or packages
                state["message"] = f"model not available ({type(exc).__name__}); rules only"
        if crf_tagger is not None:
            state["tagger"], state["tagger_message"] = crf_tagger, "test tagger in use"
        elif not load_tagger:
            state["tagger_message"] = "tagger switched off; rules only"
        else:
            available, state["tagger_message"] = tagger.check_tagger()
            state["tagger"] = tagger.default_tagger() if available else None
        if crf_tagger_v2 is not None:
            state["tagger_v2"], state["tagger_v2_message"] = crf_tagger_v2, "test tagger in use"
        elif load_tagger and crf_tagger is None:
            available, state["tagger_v2_message"] = tagger.check_tagger("v2")
            state["tagger_v2"] = tagger.default_tagger_v2() if available else None
        if crf_tagger_v2_selective is not None:
            state["tagger_v2s"] = crf_tagger_v2_selective
        elif load_tagger and crf_tagger is None:
            available, _ = tagger.check_tagger("v2_selective")
            state["tagger_v2s"] = tagger.default_tagger_v2_selective() if available else None
        if xlmr_tagger is not None:
            state["xlmr"], state["xlmr_message"] = xlmr_tagger, "test tagger in use"
        elif load_tagger and crf_tagger is None:
            available, state["xlmr_message"] = tagger.check_tagger("xlmr")
            if available:
                from src.uc2_extractor.transformer.onnx_tagger import default_xlmr_tagger
                state["xlmr"] = default_xlmr_tagger()
        if load_rates:
            try:
                rates.load_models()
                state["rates"] = True
            except Exception:  # model files missing
                state["rates"] = False
        yield

    app = FastAPI(
        title="Kenexoft AI/ML API: Inquiry Extractor, Hotel Rate Prediction, Special Occasion Journey Planner",
        version="1.0",
        description="Inquiry Extractor (/extract, /extract/batch): turns a travel enquiry in English, "
                    "French or German into a validated client profile; rules only by default, a trained tagger "
                    "can fill fields the rules leave empty. Hotel Rate Prediction (/rates/predict, "
                    "/rates/options): a reference nightly rate in EUR with a likely price range, not a live "
                    "quote. Special Occasion Journey Planner (/occasion/plan): finds the occasion in an enquiry "
                    "and drafts experiences for a travel manager to review. Budget bands are example values.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        size = request.headers.get("content-length")
        limit = MAX_BATCH_BODY_BYTES if request.url.path == "/extract/batch" else MAX_BODY_BYTES
        if size is not None and size.isdigit() and int(size) > limit:
            return JSONResponse(status_code=413, content={"errors": ["request body is too large"]})
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"errors": _short_errors(exc)})

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(
            status="ok",
            model_loaded=state["embed"] is not None,
            model_message=state["message"],
            threshold=semantic.DEFAULT_THRESHOLD if state["embed"] is not None else None,
            tagger_loaded=state["tagger"] is not None,
            tagger_message=state["tagger_message"],
            tagger_v2_loaded=state["tagger_v2"] is not None,
            tagger_v2_message=state["tagger_v2_message"],
            tagger_v2_selective_loaded=state["tagger_v2s"] is not None,
            xlmr_loaded=state["xlmr"] is not None,
            xlmr_message=state["xlmr_message"],
            rate_model_loaded=state["rates"],
        )

    def choose(mode: str) -> tuple[str, Optional[str], dict]:
        """The mode that can really be used, a note if it differs, and the arguments for the extractor."""
        needs = {"rules_model": ("embed", "The model is not available, so only the rules were used."),
                 "rules_tagger": ("tagger", "The trained tagger is not available, so only the rules were used."),
                 "rules_tagger_v2": ("tagger_v2", "The new tagger is not available, so only the rules were used."),
                 "rules_tagger_v2_selective": ("tagger_v2s", "The field-selective tagger is not available, so only the "
                                                             "rules were used."),
                 "rules_xlmr": ("xlmr", "The transformer tagger is not available (it waits for training), so only "
                                        "the rules were used.")}
        if mode in needs and state[needs[mode][0]] is None:
            return "rules", needs[mode][1], {}
        if mode == "rules_model":
            return mode, None, {"model": state["embed"]}
        if mode in ("rules_tagger", "rules_tagger_v2", "rules_tagger_v2_selective", "rules_xlmr"):
            return mode, None, {"tagger": state[needs[mode][0]]}
        return mode, None, {}

    @app.post("/extract", response_model=ExtractResponse)
    def extract(req: ExtractRequest) -> ExtractResponse:
        mode_used, note, options = choose(req.mode)
        profile = extract_profile(req.text, **options)
        return ExtractResponse(mode_requested=req.mode, mode_used=mode_used, note=note, profile=profile)

    @app.post("/rates/predict", response_model=RateResponse)
    def predict_rate(req: RateRequest):
        """Reference nightly rate for one booking (Hotel Booking Demand data, gradient boosting)."""
        if not state["rates"]:
            return JSONResponse(status_code=503, content={"errors": ["the rate model is not available"]})
        booking = req.model_dump(exclude={"include_seasonality"}, exclude_none=True)
        try:
            result = rates.predict_rate(booking)
            months = rates.seasonality(booking) if req.include_seasonality else None
        except ValueError as exc:
            return JSONResponse(status_code=422, content={"errors": [str(exc)]})
        return RateResponse(**result, note=RATE_NOTE, seasonality=months)

    @app.get("/rates/options")
    def rate_options():
        """Allowed values, defaults and number ranges for /rates/predict (from the training data)."""
        if not state["rates"]:
            return JSONResponse(status_code=503, content={"errors": ["the rate model is not available"]})
        return {"allowed": rates.allowed_values(), "defaults": rates.defaults(), "limits": rates.numeric_limits()}

    @app.post("/occasion/plan", response_model=OccasionPlan)
    def plan_occasion(req: OccasionRequest):
        """Common use case (Special Occasion Journey Planner): draft experiences for the occasion in an
        enquiry, with reasons and flags. Always a draft for a travel manager. Suggestions linked to a hotel
        stay carry a "price": a rough nightly rate and range in EUR from UC 2.1 Hotel Rate Prediction, with
        the defaults used for inputs missing from the enquiry. The model learned from two Portuguese hotels,
        so it is a rough guide, not a quote; without the model files the price says "price not available".
        No text is logged or echoed in errors."""
        try:
            return occasion_plan(req.text, occasions=req.occasions, destinations=req.destinations)
        except ValueError:
            return JSONResponse(status_code=422, content={"errors": ["unknown occasion or destination"]})

    @app.post("/extract/batch", response_model=BatchResponse)
    def extract_batch(req: BatchRequest) -> BatchResponse:
        """Several enquiries in one call, in the same order. No text is logged or echoed in errors."""
        mode_used, note, options = choose(req.mode)
        profiles = [extract_profile(text, **options) for text in req.texts]
        return BatchResponse(mode_requested=req.mode, mode_used=mode_used, note=note, count=len(profiles),
                             profiles=profiles)

    return app


app = create_app()


def main(argv=None) -> int:
    import uvicorn

    parser = argparse.ArgumentParser(description="Local API for the travel enquiry extractor.")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--host", default="127.0.0.1",
                        help="address to listen on; keep 127.0.0.1 (this computer only) except inside a container")
    parser.add_argument("--no-model", action="store_true", help="do not load the model (rules only)")
    parser.add_argument("--no-tagger", action="store_true", help="do not load the trained tagger")
    args = parser.parse_args(argv)
    print(f"Travel Enquiry Extractor API at http://{args.host}:{args.port}  (docs: /docs)")
    uvicorn.run(create_app(load_model=not args.no_model, load_tagger=not args.no_tagger), host=args.host,
                port=args.port, access_log=False, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

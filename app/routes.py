from flask import Blueprint, current_app, render_template, request, url_for

from app.integrations.cache import JsonCache
from app.integrations.scryfall_client import ScryfallClient
from app.analysis.land_recommender import apply_recommendations, land_plan_error
from app.analysis.deck_comparator import compare_reports
from app.integrations.deck_importer import DeckImportError, ThirdPartyDeckImporter
from app.sharing import ShareTokenError, create_share_token, read_share_token
from app.services import analyze_deck, build_land_preview

bp = Blueprint("main", __name__)


def make_client() -> ScryfallClient:
    factory = current_app.config.get("SCRYFALL_CLIENT_FACTORY")
    if factory:
        return factory()
    cache = JsonCache(current_app.config["SCRYFALL_CACHE_DIR"])
    return ScryfallClient(cache, current_app.config["SCRYFALL_USER_AGENT"])


@bp.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template("index.html", commanders_input="", decklist_input="")
    commander_text = request.form.get("commanders", "")
    deck_text = request.form.get("decklist", "")
    custom_config = request.form.get("custom_config", "")
    report = analyze_deck(commander_text, deck_text, make_client(), custom_config_text=custom_config)
    return render_template("report.html", report=report, commanders_input=commander_text,
                           decklist_input=deck_text, custom_config=custom_config)


def make_importer():
    factory = current_app.config.get("DECK_IMPORTER_FACTORY")
    return factory() if factory else ThirdPartyDeckImporter(user_agent=current_app.config["SCRYFALL_USER_AGENT"])


@bp.post("/import")
def import_deck():
    source_url = request.form.get("deck_url", "")
    custom_config = request.form.get("custom_config", "")
    try:
        imported = make_importer().import_url(source_url)
    except DeckImportError as exc:
        return render_template("index.html", import_error=str(exc), deck_url=source_url,
                               commanders_input=request.form.get("commanders", ""),
                               decklist_input=request.form.get("decklist", ""), custom_config=custom_config), 400
    return render_template("index.html", imported=imported, deck_url=source_url,
                           commanders_input=imported.commander_text, decklist_input=imported.deck_text,
                           custom_config=custom_config)


@bp.route("/compare", methods=["GET", "POST"])
def compare():
    if request.method == "GET":
        return render_template("compare.html")
    form = {key: request.form.get(key, "") for key in ("left_name", "left_commanders", "left_decklist",
                                                        "right_name", "right_commanders", "right_decklist")}
    left = analyze_deck(form["left_commanders"], form["left_decklist"], make_client())
    right = analyze_deck(form["right_commanders"], form["right_decklist"], make_client())
    comparison = compare_reports(left, right, form["left_name"] or "牌组 A", form["right_name"] or "牌组 B")
    return render_template("compare.html", comparison=comparison, form=form)


@bp.post("/share")
def share():
    commander_text = request.form.get("commanders", "")
    deck_text = request.form.get("decklist", "")
    token = create_share_token(current_app.secret_key, commander_text, deck_text)
    report = analyze_deck(commander_text, deck_text, make_client())
    return render_template("report.html", report=report, commanders_input=commander_text, decklist_input=deck_text,
                           share_url=url_for("main.shared_report", token=token, _external=True))


@bp.get("/shared/<token>")
def shared_report(token):
    try:
        commander_text, deck_text = read_share_token(current_app.secret_key, token,
                                                     current_app.config["SHARE_TOKEN_MAX_AGE"])
    except ShareTokenError as exc:
        return render_template("share_error.html", message=str(exc)), 400
    report = analyze_deck(commander_text, deck_text, make_client())
    return render_template("report.html", report=report, commanders_input=commander_text,
                           decklist_input=deck_text, shared=True)


def configured_candidates():
    factory = current_app.config.get("LAND_CANDIDATE_FACTORY")
    return factory() if factory else None


@bp.post("/lands/preview")
def preview_lands():
    commander_text = request.form.get("commanders", "")
    deck_text = request.form.get("decklist", "")
    custom_config = request.form.get("custom_config", "")
    report, plan = build_land_preview(commander_text, deck_text, make_client(), configured_candidates(), custom_config)
    return render_template("report.html", report=report, land_plan=plan,
                           commanders_input=commander_text, decklist_input=deck_text, custom_config=custom_config)


@bp.post("/lands/apply")
def apply_lands():
    commander_text = request.form.get("commanders", "")
    deck_text = request.form.get("decklist", "")
    custom_config = request.form.get("custom_config", "")
    report, plan = build_land_preview(commander_text, deck_text, make_client(), configured_candidates(), custom_config)
    if not plan.success:
        return render_template("report.html", report=report, land_plan=plan,
                               commanders_input=commander_text, decklist_input=deck_text, custom_config=custom_config)
    updated_deck = apply_recommendations(deck_text, plan.recommendations)
    updated_report = analyze_deck(commander_text, updated_deck, make_client(), custom_config_text=custom_config)
    if not updated_report["is_complete"] or updated_report["statistics"]["total_cards"] != plan.final_total:
        failure = land_plan_error(report["deck"], report["commanders"], "补地后未能核实全部 100 张，已保留原牌表，请核对或重试。")
        return render_template("report.html", report=report, land_plan=failure,
                               commanders_input=commander_text, decklist_input=deck_text, custom_config=custom_config)
    return render_template("report.html", report=updated_report, land_applied=True,
                           commanders_input=commander_text, decklist_input=updated_deck, custom_config=custom_config)

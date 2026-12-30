"""Seiten und Formulare. Jede Änderung ist ein POST, danach folgt ein Redirect."""
from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for

from .leds import ORDERS
from .store import MAX_ID, InputError, NotFound

bp = Blueprint("web", __name__)


def store():
    return current_app.store


@bp.before_request
def only_own_pages():
    """Fremde Webseiten dürfen keine Formulare an die App schicken."""
    if request.method == "POST":
        origin = request.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc != request.host:
            abort(403)
    if any(value > MAX_ID for value in (request.view_args or {}).values() if isinstance(value, int)):
        abort(404)


@bp.after_request
def show_changes(response):
    if request.method == "POST":
        current_app.renderer.notify()
    return response


@bp.app_context_processor
def common():
    return {"settings": store().settings(), "renderer": current_app.renderer}


@bp.errorhandler(InputError)
def bad_input(e):
    return render_template("error.html", message=str(e)), 400


@bp.app_errorhandler(404)
@bp.errorhandler(NotFound)
def not_found(_):
    return render_template("error.html", message="Das gibt es nicht (mehr)."), 404


# --- Übersicht ---

@bp.get("/")
def index():
    return render_template("index.html", groups=store().groups(), strip=store().strip())


@bp.post("/power")
def all_power():
    store().set_all_power(request.form.get("power") == "1")
    return redirect(url_for(".index"))


@bp.post("/brightness")
def brightness():
    store().set_brightness(request.form.get("brightness"))
    return redirect(url_for(".index"))


@bp.post("/groups")
def create_group():
    group_id = store().create_group(request.form.get("name"), request.form.get("color"))
    return redirect(url_for(".group", group_id=group_id))


# --- Gruppenansicht ---

def to_group(group_id):
    return redirect(url_for(".group", group_id=group_id))


@bp.get("/groups/<int:group_id>")
def group(group_id):
    return render_template("group.html", group=store().group(group_id), strip=store().strip())


@bp.post("/groups/<int:group_id>/name")
def rename_group(group_id):
    store().rename_group(group_id, request.form.get("name"))
    return to_group(group_id)


@bp.post("/groups/<int:group_id>/color")
def group_color(group_id):
    store().set_group_color(group_id, request.form.get("color"))
    return redirect(url_for(".index")) if request.form.get("back") == "index" else to_group(group_id)


@bp.post("/groups/<int:group_id>/power")
def group_power(group_id):
    store().set_group_power(group_id, request.form.get("power") == "1")
    return redirect(url_for(".index")) if request.form.get("back") == "index" else to_group(group_id)


@bp.post("/groups/<int:group_id>/members")
def members(group_id):
    store().set_members(group_id, request.form.getlist("led"))
    return to_group(group_id)


@bp.post("/groups/<int:group_id>/range")
def add_range(group_id):
    store().add_range(group_id, request.form.get("first"), request.form.get("last"))
    return to_group(group_id)


@bp.post("/groups/<int:group_id>/delete")
def delete_group(group_id):
    store().delete_group(group_id)
    return redirect(url_for(".index"))


@bp.post("/groups/<int:group_id>/leds/<int:number>/color")
def led_color(group_id, number):
    store().set_led_color(group_id, number, request.form.get("color") or "")
    return to_group(group_id)


@bp.post("/groups/<int:group_id>/leds/<int:number>/reset")
def reset_led(group_id, number):
    store().set_led_color(group_id, number, None)
    return to_group(group_id)


@bp.post("/groups/<int:group_id>/reset")
def reset_leds(group_id):
    store().reset_led_colors(group_id)
    return to_group(group_id)


# --- Einstellungen ---

@bp.get("/settings")
def settings():
    return render_template("settings.html", orders=ORDERS)


@bp.post("/settings")
def save_settings():
    f = request.form
    store().configure(f.get("led_count"), f.get("rgbw") == "1", f.get("led_order"), f.get("max_ma"))
    return redirect(url_for(".settings"))

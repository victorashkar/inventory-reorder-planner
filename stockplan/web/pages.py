"""One function per page."""

from flask import Blueprint, Response, abort, redirect, render_template, request, url_for

from .. import database as dbm
from .. import settings as st
from ..classify import abc_classes, demand_pattern, xyz_class
from ..planner import POLICIES, POLICY_WORDS
from ..portfolio import situations
from .store import database, has_data, load_sample, load_uploads

blueprint = Blueprint("pages", __name__)


@blueprint.app_context_processor
def every_page():
    loaded = has_data()
    return {"loaded": loaded, "source": st.load_source(database()) if loaded else None}


@blueprint.get("/")
def overview():
    if not has_data():
        return render_template("welcome.html")
    db, settings = database(), st.load(database())
    classes = {sku: (label, revenue) for sku, revenue, label in abc_classes(db)}
    rows = []
    for now in situations(db, settings):
        label, revenue = classes[now.item.sku]
        rows.append({"now": now, "plan": POLICIES[settings.policy](now), "abc": label,
                     "revenue": revenue, "xyz": xyz_class(now.demand),
                     "pattern": demand_pattern(now.demand).name})
    stock_value = sum(row["plan"].safety_stock * row["now"].item.unit_cost for row in rows)
    return render_template("overview.html", rows=rows, settings=settings,
                           stock_value=stock_value)


def settings_from(form) -> st.Settings:
    """Settings typed as percent; a wrong entry raises ValueError with its name."""
    def share(name):
        text = form.get(name, "").strip().rstrip("%")
        try:
            return float(text) / 100
        except ValueError:
            raise ValueError(f"{name.replace('_', ' ')}: {text!r} is not a number") from None

    return st.Settings(form.get("policy", ""),
                       *(share(name) for name in ("service_a", "service_b", "service_c",
                                                  "holding_rate")))


@blueprint.get("/settings")
def settings():
    return render_template("settings.html", settings=st.load(database()), words=POLICY_WORDS)


@blueprint.post("/settings")
def change_settings():
    try:
        chosen = settings_from(request.form)
    except ValueError as error:
        return render_template("settings.html", settings=st.load(database()),
                               words=POLICY_WORDS, problem=str(error)), 400
    st.save(database(), chosen)
    return redirect(url_for("pages.overview"))


@blueprint.get("/data")
def data():
    return render_template("data.html", tables=dbm.COLUMNS)


@blueprint.post("/data")
def upload():
    try:
        counts = load_uploads(request.files)
    except ValueError as error:
        return render_template("data.html", tables=dbm.COLUMNS, problem=str(error)), 400
    return render_template("data.html", tables=dbm.COLUMNS, counts=counts)


@blueprint.get("/template/<table>.csv")
def template(table):
    if table not in dbm.COLUMNS:
        abort(404)
    header = ",".join(dbm.COLUMNS[table]) + "\n"
    return csv_file(header, f"{table}.csv")


def csv_file(text: str, name: str) -> Response:
    return Response(text, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@blueprint.post("/sample")
def sample():
    load_sample()
    return redirect(url_for("pages.overview"))

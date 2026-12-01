"""One function per page."""

from flask import Blueprint, redirect, render_template, url_for

from .. import settings as st
from ..classify import abc_classes, demand_pattern, xyz_class
from ..planner import POLICIES
from ..portfolio import situations
from .store import database, has_data, load_sample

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


@blueprint.post("/sample")
def sample():
    load_sample()
    return redirect(url_for("pages.overview"))

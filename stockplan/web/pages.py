"""One function per page."""

import io
from datetime import timedelta
from typing import Optional

from flask import Blueprint, Response, abort, redirect, render_template, request, url_for

from .. import database as dbm
from .. import loading
from .. import settings as st
from ..accuracy import compare_methods
from ..budget import within_budget
from ..compare import biggest_changes, summarize
from ..classify import demand_pattern
from ..evaluate import WARMUP, replay, replay_all
from ..explain import METHOD_WORDS, explain
from ..forecast import METHODS, moving_average
from ..online_retail import product_names
from ..orders import STATUS, write_csv
from ..plan_table import SORTS, plan_rows, select
from ..plan_table import write_csv as write_plan_csv
from ..planner import POLICIES, POLICY_WORDS, protection_days
from ..portfolio import (ItemNotFound, find, proposals, situations, split_for_replay,
                         stock_health)
from ..slow_stock import DEAD_DAYS, SLOW_DAYS
from ..slow_stock import write_csv as write_stock_csv
from ..tradeoff import cheapest, exchange_curve
from . import jobs
from .charts import Series, line_chart
from .store import database, has_data, load_real_sample, load_sample, load_uploads

blueprint = Blueprint("pages", __name__)


@blueprint.app_context_processor
def every_page():
    loaded = has_data()
    return {"loaded": loaded, "source": st.load_source(database()) if loaded else None}


TABLE_FILTERS = ("sort", "abc", "pattern", "supplier")


def chosen_rows():
    """The plan rows the filters in the address ask for, and every row."""
    rows = plan_rows(database(), st.load(database()))
    wanted = {name: request.args.get(name, "") for name in TABLE_FILTERS}
    wanted["sort"] = wanted["sort"] or "item"
    return select(rows, **wanted), rows, wanted


@blueprint.get("/")
def overview():
    if not has_data():
        return render_template("welcome.html")
    shown, rows, wanted = chosen_rows()
    choices = {"abc": sorted({row.abc for row in rows}),
               "pattern": sorted({row.pattern for row in rows}),
               "supplier": sorted({row.now.item.supplier for row in rows})}
    return render_template("overview.html", rows=shown, total=len(rows),
                           settings=st.load(database()), wanted=wanted, sorts=SORTS,
                           choices=choices, stock_value=sum(row.safety_value for row in shown))


@blueprint.get("/plan.csv")
def plan_csv():
    if not has_data():
        return redirect(url_for("pages.overview"))
    out = io.StringIO()
    write_plan_csv(chosen_rows()[0], out)
    return csv_file(out.getvalue(), "plan.csv")


SHOWN_DAYS = 120  # history on the item page


@blueprint.get("/item/<sku>")
def item(sku):
    if not has_data():
        return redirect(url_for("pages.overview"))
    db, settings = database(), st.load(database())
    try:
        now = find(situations(db, settings), sku)
    except ItemNotFound:
        abort(404, f"There is no item {sku!r}.")
    plan = POLICIES[settings.policy](now)
    period = protection_days(now, review_days=1)
    scores = compare_methods(METHODS, now.demand, period)
    ranked = sorted(scores.items(), key=lambda pair: pair[1].rmse)
    return render_template("item.html", now=now, plan=plan, settings=settings, period=period,
                           pattern=demand_pattern(now.demand), scores=ranked,
                           words=METHOD_WORDS, steps=explain(now, plan, settings.policy),
                           chart=demand_chart(db, now, plan.method), name=product_name(db, sku))


def product_name(db, sku) -> str:
    """The description of a product of the real sales sample, else nothing."""
    if st.load_source(db) != st.REAL_SALES:
        return ""
    return product_names().get(sku, "")


def demand_chart(db, now, method):
    """Recorded sales, estimated demand and the forecast, on one calendar."""
    days = max(1, round(now.lead.mean + 7))
    forecast = METHODS.get(method, moving_average)(now.demand, days)
    known = now.demand[-SHOWN_DAYS:]
    sold = dbm.daily_sales(db, now.item.sku)[0][-SHOWN_DAYS:]
    first = dbm.last_day(db) - timedelta(days=len(known) - 1)
    labels = [(first + timedelta(days=k)).isoformat() for k in range(len(known) + days)]
    ahead, past = [None] * days, [None] * len(known)
    return line_chart(f"Units a day, and the forecast for the next {days} days", labels, [
        Series("demand with stockout days filled in", known + ahead, "quiet"),
        Series("units sold", [float(units) for units in sold] + ahead),
        Series("forecast", past + forecast, "series2")])


def budget_from(args) -> Optional[float]:
    """The budget typed on the orders page, or None when the box is empty."""
    text = args.get("budget", "").replace(",", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"budget: {text!r} is not a number") from None


@blueprint.get("/orders")
def orders():
    if not has_data():
        return redirect(url_for("pages.overview"))
    found = proposals(database(), st.load(database()))
    budget = budget_from(request.args)
    funded = within_budget(found, budget) if budget is not None else None
    to_order = [p for p in found if p.quantity]
    by_supplier = {}
    for p in to_order:
        by_supplier[p.item.supplier] = by_supplier.get(p.item.supplier, 0) + p.value
    return render_template("orders.html", proposals=found, status=STATUS, to_order=to_order,
                           by_supplier=sorted(by_supplier.items()), budget=budget,
                           funded=funded, today=dbm.last_day(database()) + timedelta(days=1))


@blueprint.get("/orders.csv")
def orders_csv():
    if not has_data():
        return redirect(url_for("pages.overview"))
    found = proposals(database(), st.load(database()))
    budget = budget_from(request.args)
    out = io.StringIO()
    write_csv(found, out, None if budget is None else
              [f.quantity for f in within_budget(found, budget)])
    return csv_file(out.getvalue(), "orders.csv")


@blueprint.get("/stock")
def stock():
    if not has_data():
        return redirect(url_for("pages.overview"))
    settings = st.load(database())
    found = stock_health(database(), settings)
    return render_template("stock.html", found=found, settings=settings,
                           dead_days=DEAD_DAYS, slow_days=SLOW_DAYS)


@blueprint.get("/stock.csv")
def stock_csv():
    if not has_data():
        return redirect(url_for("pages.overview"))
    out = io.StringIO()
    write_stock_csv(stock_health(database(), st.load(database())), out)
    return csv_file(out.getvalue(), "stock_health.csv")


@blueprint.get("/tradeoff")
def tradeoff():
    if not has_data():
        return redirect(url_for("pages.overview"))
    points = exchange_curve(situations(database(), st.load(database())))
    labels = [f"{point.service:.1%}" for point in points]
    chart = line_chart("Cost a year at each service level, all items", labels, [
        Series("holding safety stock", [point.holding_cost for point in points]),
        Series("expected cost of lost sales", [point.lost_sales for point in points], "series2"),
        Series("sum", [point.cost for point in points], "quiet")])
    return render_template("tradeoff.html", points=points, best=cheapest(points), chart=chart)


REPLAY_DRAWS = range(3)  # random delivery draws; the chart shows the first


@blueprint.get("/replay")
def replay_page():
    if not has_data():
        return redirect(url_for("pages.overview"))
    settings = st.load(database())
    cases = situations(database(), settings)
    sku = request.args.get("sku", cases[0].item.sku)
    policy = request.args.get("policy", settings.policy)
    days = whole_number(request.args.get("days", "240"), "days")
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}")
    (now, future), = split_for_replay([find(cases, sku)], days)
    results, trace = {}, []
    for name in POLICIES:
        results[name] = replay(now, future, name, REPLAY_DRAWS,
                               trace=trace if name == policy else None)
    return render_template("replay.html", cases=cases, sku=sku, policy=policy, days=days,
                           policies=POLICIES, results=results, draws=len(REPLAY_DRAWS),
                           counted=days - WARMUP, warmup=WARMUP,
                           cheapest=min(results, key=lambda name: results[name].total_cost),
                           chart=stock_chart(dbm.last_day(database()), trace[:days], policy))


@blueprint.post("/replay/all")
def start_replay_all():
    """Check the input here, so that a mistake is a message at once, then run."""
    if not has_data():
        return redirect(url_for("pages.overview"))
    days = whole_number(request.form.get("days", "240"), "days")
    pairs = split_for_replay(situations(database(), st.load(database())), days)
    key = jobs.start(lambda job: replay_all(pairs, step=job.step), len(pairs) * len(POLICIES))
    return redirect(url_for("pages.replay_all_page", key=key, days=days, items=len(pairs)))


@blueprint.get("/replay/all/<key>")
def replay_all_page(key):
    job = jobs.JOBS.get(key)
    if job is None:
        abort(404, "This replay is no longer kept; start it again from the Replay page.")
    if job.error:
        raise ValueError(job.error)
    results = job.result
    return render_template("replay_all.html", job=job, results=results, warmup=WARMUP,
                           days=request.args.get("days", type=int),
                           items=request.args.get("items", type=int),
                           cheapest=min(results, key=lambda name: results[name].total_cost)
                           if results else None)


def stock_chart(last, trace, policy):
    first = last - timedelta(days=len(trace) - 1)
    labels = [(first + timedelta(days=k)).isoformat() for k in range(len(trace))]
    return line_chart(f"Units on hand each evening under {policy}, one draw of delivery times",
                      labels, [Series("on hand", [day.on_hand for day in trace]),
                               Series("units short", [day.short or None for day in trace],
                                      "short")])


def whole_number(text: str, name: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise ValueError(f"{name}: {text!r} is not a whole number") from None


def settings_from(form) -> st.Settings:
    """Settings from the form, shares typed as percent; a wrong entry raises
    ValueError with its name."""
    def number(name, scale=1.0):
        text = form.get(name, "").strip().rstrip("%")
        try:
            return float(text) * scale
        except ValueError:
            raise ValueError(f"{name.replace('_', ' ')}: {text!r} is not a number") from None

    return st.Settings(form.get("policy", ""),
                       *(number(name, 0.01) for name in ("service_a", "service_b", "service_c",
                                                         "holding_rate")),
                       number("lost_sale_multiple"))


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


@blueprint.post("/settings/compare")
def compare_settings():
    """The settings typed in, against the saved ones, without saving."""
    saved = st.load(database())
    try:
        chosen = settings_from(request.form)
    except ValueError as error:
        return render_template("settings.html", settings=saved, words=POLICY_WORDS,
                               problem=str(error)), 400
    if not has_data():
        raise ValueError("load data first; there is nothing to compare yet")
    before, after = plan_rows(database(), saved), plan_rows(database(), chosen)
    return render_template("settings.html", settings=chosen, words=POLICY_WORDS, saved=saved,
                           summaries=(summarize(before, saved.holding_rate),
                                      summarize(after, chosen.holding_rate)),
                           changes=biggest_changes(before, after))


@blueprint.get("/data")
def data():
    return render_template("data.html", tables=loading.COLUMNS, optional=loading.OPTIONAL)


@blueprint.post("/data")
def upload():
    try:
        counts = load_uploads(request.files)
    except ValueError as error:
        return render_template("data.html", tables=loading.COLUMNS, optional=loading.OPTIONAL, problem=str(error)), 400
    return render_template("data.html", tables=loading.COLUMNS, optional=loading.OPTIONAL, counts=counts)


@blueprint.get("/template/<table>.csv")
def template(table):
    if table not in loading.COLUMNS:
        abort(404)
    header = ",".join(loading.COLUMNS[table]) + "\n"
    return csv_file(header, f"{table}.csv")


def csv_file(text: str, name: str) -> Response:
    return Response(text, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@blueprint.post("/sample")
def sample():
    load_sample()
    return redirect(url_for("pages.overview"))


@blueprint.post("/sample/real")
def real_sample():
    load_real_sample()
    return redirect(url_for("pages.overview"))

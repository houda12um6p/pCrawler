from flask import Flask, Response, redirect, render_template


app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/journey")
def journey():
    return render_template("journey.html")


@app.route("/branching")
def branching():
    return render_template("branching.html")


@app.route("/research-store")
def research_store():
    return render_template("research_store.html")


@app.route("/attribution")
def attribution():
    return render_template("attribution.html")


@app.route("/feedback-benchmark")
def feedback_benchmark():
    return render_template("feedback_benchmark.html")


@app.route("/multi-page")
def multi_page():
    return render_template("multi_page.html")


@app.route("/multi-page/products")
def multi_page_products():
    return render_template("multi_page_products.html")


@app.route("/multi-page/details")
def multi_page_details():
    return render_template("multi_page_details.html")


@app.route("/interaction-surface")
def interaction_surface():
    return render_template("interaction_surface.html", page="home")


@app.route("/interaction-surface/products")
def interaction_surface_products():
    return render_template("interaction_surface.html", page="products")


@app.route("/interaction-surface/allowed-info")
def interaction_surface_allowed_info():
    return render_template("interaction_surface.html", page="allowed")


@app.route("/dynamic-panels")
def dynamic_panels():
    return render_template("dynamic_panels.html")


@app.route("/dialog-flow")
def dialog_flow():
    return render_template("dialog_flow.html")


@app.route("/network-scope")
def network_scope():
    return render_template("network_scope.html")


@app.route("/network-scope/allowed")
def network_scope_allowed():
    return render_template("network_scope.html", page="allowed")


@app.route("/network-scope/operator-info")
def network_scope_operator_info():
    return render_template("network_scope.html", page="operator")


@app.route("/network-scope/asset.svg")
def network_scope_asset():
    return Response('<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>', mimetype="image/svg+xml")


@app.route("/network-scope/asset.js")
def network_scope_script():
    return Response("window.networkScopeAssetLoaded = true;", mimetype="application/javascript")


@app.route("/network-scope/redirect")
def network_scope_redirect():
    return redirect("http://127.0.0.1:9001/blocked")


@app.route("/readiness-flow")
def readiness_flow():
    return render_template("readiness_flow.html")


@app.route("/readiness-empty")
def readiness_empty():
    return render_template("readiness_empty.html")


@app.route("/overlay-flow")
def overlay_flow():
    return render_template("overlay_flow.html")


@app.route("/menu-flow")
def menu_flow():
    return render_template("menu_flow.html", page="home")


@app.route("/menu-flow/info")
def menu_flow_info():
    return render_template("menu_flow.html", page="info")


@app.route("/validator-portability")
def validator_portability():
    return render_template("validator_portability.html")


@app.route("/validator-portability-probe.svg")
def validator_portability_probe():
    return Response('<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>', mimetype="image/svg+xml")


@app.route("/validator-navigation")
def validator_navigation():
    return render_template("validator_navigation.html", page="home")


@app.route("/validator-navigation/observed")
def validator_navigation_observed():
    return render_template("validator_navigation.html", page="observed")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)

from flask import Flask, render_template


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


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)

"""Original and previously registered supplementary routes, with an identity endpoint."""
from support import fixture_hashes
from supplementary_fixtures import app
from flask import jsonify


@app.get('/__additional_reduced_health')
def identity():
    return jsonify({'profile': 'local_reduced_m3_v1', 'fixture_hashes': fixture_hashes()})


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=8000, use_reloader=False)

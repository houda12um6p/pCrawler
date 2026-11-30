"""Independent constructed timing scenarios; original Flask routes stay unchanged."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fixtures.app import app
from flask import Response, abort


@app.route('/supplementary/<kind>')
def timing_fixture(kind):
    scripts = {
        'delayed': "trigger.onclick=()=>setTimeout(read,100);",
        'periodic': "setInterval(read,75);",
        'intermittent': "trigger.onclick=()=>{if(Math.random()<0.5)read();};"
    }
    if kind not in scripts:
        abort(404)
    return Response('''<!doctype html><html><body><h1>Supplementary constructed timing scenario</h1>
    <button type="button" id="trigger">Trigger</button><button type="button" id="noop">No operation</button>
    <script>const canvas=document.createElement('canvas');
    function read(){canvas.toDataURL();}
    const trigger=document.getElementById('trigger');''' + scripts[kind] + '</script></body></html>', mimetype='text/html')


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=8000, use_reloader=False)

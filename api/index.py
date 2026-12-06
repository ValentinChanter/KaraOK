from flask import Flask
from flask_cors import CORS

from api.separate import separate
from api.transcribe import transcribe
from api.render import render
from api.jobs import jobs as jobs_blueprint

app = Flask(__name__)
CORS(app)
app.register_blueprint(separate)
app.register_blueprint(transcribe)
app.register_blueprint(render)
app.register_blueprint(jobs_blueprint)
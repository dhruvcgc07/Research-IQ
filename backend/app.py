from flask import Flask
from flask_cors import CORS
from config import PORT
import os
from database import init_db, close_connection
from routes_enhanced import api_bp  # Use enhanced routes
from deployment_guard import install_demo_guard

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
CORS(app, resources={r"/api/*": {"origins": [
    origin.strip() for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if origin.strip()
]}})
install_demo_guard(app)

# Register Blueprint
app.register_blueprint(api_bp, url_prefix="/api")

# Register Teardown
app.teardown_appcontext(close_connection)

init_db(app)

if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=PORT, debug=os.getenv("FLASK_DEBUG", "0") == "1")

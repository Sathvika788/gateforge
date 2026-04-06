import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from flask import Flask
from flask_cors import CORS
from config import get_config
from app.models.dynamo import init_dynamo

def create_app():
    app = Flask(
        __name__,
        template_folder=os.path.join(os.path.dirname(__file__), "../../frontend/templates"),
        static_folder=os.path.join(os.path.dirname(__file__), "../../frontend/static"),
        static_url_path="/static",
    )
    app.config.from_object(get_config())
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    init_dynamo(app)

    from app.routes.auth     import auth_bp
    from app.routes.content  import content_bp
    from app.routes.tests    import tests_bp
    from app.routes.admin    import admin_bp
    from app.routes.payment  import payment_bp
    from app.routes.pages    import pages_bp
    from app.routes.features import features_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp,     url_prefix="/api/auth")
    app.register_blueprint(content_bp,  url_prefix="/api/content")
    app.register_blueprint(tests_bp,    url_prefix="/api/tests")
    app.register_blueprint(admin_bp,    url_prefix="/api/admin")
    app.register_blueprint(payment_bp,  url_prefix="/api/payment")
    app.register_blueprint(features_bp, url_prefix="/api/features")
    return app